import io
import base64
import json
import time
import uuid
import zipfile
from pathlib import Path

import numpy as np
import pytest
import tifffile
import httpx
from fastapi.testclient import TestClient as BaseTestClient
from PIL import Image, ImageCms, ImageDraw, ImageOps, ImageFilter
from pydantic import ValidationError

from iswissq.app import app
from iswissq.exporting import make_package
from iswissq.imaging import SRGB, ai_art, cloud_draft_size, height_strip, inspect_tiff, normalize_source, quality_check, relief_fields, write_masters
from iswissq.models import Settings


class TestClient(BaseTestClient):
    __test__ = False
    def __enter__(self):
        client = super().__enter__()
        assert client.post('/api/login', json={'password':'local-test-password'}).status_code == 200
        return client


def test_browser_revalidates_app_and_changes_asset_urls_after_an_update(tmp_path, monkeypatch):
    import importlib
    import re
    module = importlib.import_module('iswissq.app')
    with TestClient(app) as client:
        assert client.get('/app.css').headers['cache-control'] == 'no-cache'
        assert client.get('/api/meta').headers['cache-control'] == 'no-store'
        web = tmp_path/'web';web.mkdir()
        (web/'index.html').write_text('<link href="app.css"><script src="app.js"></script>')
        (web/'app.css').write_text('body{color:black}')
        (web/'app.js').write_text('/* unchanged script */')
        monkeypatch.setattr(module,'ROOT',tmp_path)
        first = client.get('/')
        assert first.headers['cache-control'] == 'no-cache'
        first_urls = re.findall(r'"(app\.(?:css|js)\?v=[a-f0-9]+)"', first.text)
        assert len(first_urls) == 2
        (web/'app.css').write_text('body{color:white}')
        second_urls = re.findall(r'"(app\.(?:css|js)\?v=[a-f0-9]+)"', client.get('/index.html').text)
        assert first_urls[0] != second_urls[0]
        assert first_urls[1] == second_urls[1]


def test_final_geometry_units_and_memory_limit():
    assert Settings(width=60.96, height=45.72, unit="cm", ppi=300).pixels() == (7200, 5400)
    with pytest.raises(ValidationError):
        Settings(width=300, height=300, ppi=600)
    with pytest.raises(ValidationError):
        Settings(width=float("nan"))


@pytest.mark.parametrize('unit,scale', [('in',1),('cm',2.54),('mm',25.4)])
def test_print_dimensions_have_the_same_physical_limits_and_pixels_in_every_unit(unit, scale):
    settings = Settings(width=12*scale,height=16*scale,unit=unit,ppi=200)
    assert settings.inches() == pytest.approx((12,16))
    assert settings.pixels() == (2400,3200)
    assert Settings(width=300*scale,height=.25*scale,unit=unit,ppi=72).pixels() == (21600,18)
    for size in [.2,301]:
        with pytest.raises(ValidationError, match='Print dimensions'):
            Settings(width=size*scale,height=scale,unit=unit,ppi=72)


def test_converting_locked_portrait_size_to_mm_does_not_shrink_the_print():
    with TestClient(app) as client:
        project = client.post('/api/examples/portrait').json()
        settings = {**project['settings'],'width':304.8,'height':406.4,'unit':'mm'}
        response = client.put('/api/projects/'+project['id'],json={'name':project['name'],'settings':settings})
        assert response.status_code == 200
        updated = response.json()
        assert (updated['settings']['width'],updated['settings']['height']) == (304.8,406.4)
        assert updated['quality']['target_pixels'] == project['quality']['target_pixels']
        settings = {**updated['settings'],'height':203.2}
        updated = client.put('/api/projects/'+project['id'],json={'name':project['name'],'settings':settings}).json()
        assert (updated['settings']['width'],updated['settings']['height']) == (152.4,203.2)


def test_source_color_alpha_and_exif(tmp_path):
    rgba = Image.new("RGBA", (30, 20), (255, 0, 0, 0))
    rgba.save(tmp_path / "source.png")
    info = normalize_source(tmp_path / "source.png", tmp_path / "normalized.png")
    image = Image.open(tmp_path / "normalized.png")
    assert image.getpixel((2, 2)) == (255, 255, 255)
    assert image.info["icc_profile"] == SRGB
    assert "does not define white ink" in info["color_note"]
    assert "Untagged RGB" in info["color_note"]
    exif = Image.Exif()
    exif[274] = 6
    Image.new("RGB", (30, 20)).save(tmp_path / "rotated.jpg", exif=exif, icc_profile=SRGB)
    rotated = normalize_source(tmp_path / "rotated.jpg", tmp_path / "upright.png")
    assert (rotated["width"], rotated["height"]) == (20, 30)
    Image.new("CMYK", (20, 20)).save(tmp_path / "untagged.tif")
    with pytest.raises(ValueError, match="embedded source ICC"):
        normalize_source(tmp_path / "untagged.tif", tmp_path / "bad.png")


def test_source_quality_uses_printed_geometry():
    source = {"width": 7200, "height": 5400, "color_note": "tagged"}
    q = quality_check(source, Settings(width=24, height=18, ppi=300))
    assert q["effective_ppi"] == 300
    assert q["level"] == "good"
    cropped = quality_check(source, Settings(width=24, height=24, ppi=300, fit="crop"))
    assert cropped["effective_ppi"] == 225
    assert "25%" in cropped["fit_note"]
    assert cropped["level"] == "enlargement"


def test_relief_is_flat_without_visible_marks_and_has_no_strip_seams():
    settings = Settings(width=2, height=2, ppi=100)
    for color in ['white','black','#898989']:
        fields = relief_fields(Image.new('RGB',(100,100),color))
        assert not height_strip(fields,(200,200),0,200,settings).any()
    source = Image.new('RGB',(200,200),'#888888')
    ImageDraw.Draw(source).line((20,90,180,110),fill='white',width=9)
    fields = relief_fields(source)
    whole = height_strip(fields,(200,200),0,200,settings)
    strips = np.concatenate([height_strip(fields,(200,200),0,128,settings),height_strip(fields,(200,200),128,72,settings)])
    assert np.array_equal(whole,strips)
    assert 0 < whole.max() <= settings.relief
    assert not height_strip(fields,(200,200),0,200,Settings(relief=0)).any()


def test_masters_preserve_original_detail_and_profiles(tmp_path):
    yy, xx = np.indices((1500, 2100))
    pixels = np.stack([(xx % 2) * 255, (yy % 2) * 255, ((xx + yy) % 2) * 255], axis=2).astype("uint8")
    Image.fromarray(pixels).save(tmp_path / "source.png", icc_profile=SRGB)
    out = tmp_path / "masters"
    out.mkdir()
    result = write_masters(tmp_path / "source.png", out, Settings(width=21, height=15, ppi=100), lambda *args: None)
    assert np.array_equal(tifffile.imread(out / "color.tif"), pixels)
    assert inspect_tiff(out / "color.tif")["icc"]
    relief = inspect_tiff(out / "relief.tif")
    assert relief["bits"] == 16 and relief["ppi"] == 100
    assert result["pixels"] == [2100, 1500]


def test_letterbox_has_no_relief(tmp_path):
    source = Image.new("RGB",(200,100),"#888888")
    ImageDraw.Draw(source).line((20,50,180,50),fill="white",width=9)
    source.save(tmp_path / "source.png")
    write_masters(tmp_path / "source.png", tmp_path, Settings(width=2, height=2, ppi=100), lambda *args: None)
    relief = tifffile.imread(tmp_path / "relief.tif")
    assert not relief[:50].any() and not relief[150:].any()
    assert relief[50:150].any()


def wait_job(client, job, timeout=25):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = client.get("/api/jobs/" + job["id"]).json()
        if value["status"] not in {"queued", "running"}:
            assert value["status"] == "completed", {k:value.get(k) for k in ["status","error","message"]}
            return value
        time.sleep(.15)
    raise AssertionError("Job did not finish")


def upload_small_fixture(client):
    file = Path(__file__).resolve().parents[1] / 'web/fixtures/landscape.jpg'
    response = client.post('/api/projects', files={'file':('landscape.jpg',file.read_bytes(),'image/jpeg')})
    assert response.status_code == 201
    return response.json()


def test_browser_to_print_folder_and_persistent_settings():
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        p = upload_small_fixture(client)
        settings = {**p["settings"], "width":2, "height":1.5, "ppi":100, "relief":.2}
        response = client.put("/api/projects/" + p["id"], json={"name":"Pipeline proof", "settings":settings})
        assert response.status_code == 200, response.text
        request = {"kind":"prepare", "setup_confirmed":True, "request_id":uuid.uuid4().hex}
        first = client.post(f"/api/projects/{p['id']}/jobs", json=request)
        assert first.status_code == 202, first.text
        assert client.post(f"/api/projects/{p['id']}/jobs", json=request).json()["id"] == first.json()["id"]
        job = wait_job(client, first.json())
        assert job["result"]["export"]["status"] == "file preflighted"
        zipped = client.get(f"/api/jobs/{job['id']}/files/print-package.zip")
        assert zipped.status_code == 200
        with zipfile.ZipFile(io.BytesIO(zipped.content)) as archive:
            assert {"color.tif","relief.tif","job-ticket.json","READ-ME.txt"}.issubset(archive.namelist())
            color = tifffile.imread(io.BytesIO(archive.read("color.tif")))
            assert color.shape == (150, 200, 3)
        assert client.get(f"/api/jobs/{job['id']}/files/worker.log").status_code == 404
        newer = upload_small_fixture(client)
        assert newer["settings"] == {**settings, "width":12, "height":9, "unit":"in"}
        wrong_origin = client.post("/api/examples/landscape", headers={"origin":"https://other.example"})
        assert wrong_origin.status_code == 403
        bad = client.post("/api/projects", files={"file":("bad.png",b"not an image","image/png")})
        assert bad.status_code == 422
        changed = {**settings, "width":2.5}
        client.put(f"/api/projects/{p['id']}", json={"name":"Pipeline proof", "settings":changed})
        stale = client.post(f"/api/projects/{p['id']}/jobs", json={"kind":"export", "request_id":uuid.uuid4().hex})
        assert stale.status_code == 409
    with TestClient(app) as client:
        assert client.get(f"/api/projects/{p['id']}").json()["settings"]["width"] == 2.5


def test_unconfigured_cloud_never_falls_back_silently():
    with TestClient(app) as client:
        project = client.post("/api/examples/landscape").json()
        settings = {**project["settings"], "style":"monet", "engine":"cloud"}
        client.put('/api/projects/'+project['id'], json={"name":project['name'],"settings":settings})
        response = client.post('/api/projects/'+project['id']+'/jobs', json={"kind":"prepare", "setup_confirmed":True,"request_id":uuid.uuid4().hex,"cloud_consent":True})
        assert response.status_code == 409


@pytest.mark.parametrize('code,expected', [('insufficient_quota','credit or spending limit'), ('rate_limit_exceeded','Wait a minute'), ('unknown_limit','HTTP 429')])
def test_rejected_cloud_requests_classify_safely_without_retry(tmp_path, monkeypatch, code, expected):
    from iswissq.imaging import RendererError
    Image.new('RGB',(40,30),'green').save(tmp_path/'source.png')
    requests = []
    def reject(request):
        requests.append(request)
        return httpx.Response(429, headers={'x-request-id':'req_test-123'}, json={'error':{'code':code,'type':'limit_error','message':'Never store raw provider text or test-only-dummy-credential','other':'private'}})
    real_client = httpx.Client
    monkeypatch.setattr('iswissq.imaging.httpx.Client', lambda **kw: real_client(transport=httpx.MockTransport(reject), **kw))
    monkeypatch.setenv('OPENAI_API_KEY','test-only-dummy-credential')
    with pytest.raises(RendererError) as failure:
        ai_art(tmp_path/'source.png',Settings(style='monet',engine='cloud'),lambda *args:None,draft=True)
    assert expected in str(failure.value)
    assert len(requests) == 1
    assert failure.value.details == {'http_status':429,'code':code,'type':'limit_error','request_id':'req_test-123'}
    assert 'test-only-dummy-credential' not in str(failure.value) + repr(failure.value.details)


def test_cloud_drafts_use_low_quality_and_print_uses_high_quality(tmp_path, monkeypatch):
    """Check the actual outgoing API request without using credits or real credentials."""
    Image.new("RGB", (1600, 1200), "green").save(tmp_path / "source.png")
    payloads = []
    def respond(request):
        assert str(request.url) == "https://api.openai.com/v1/images/edits"
        payloads.append(json.loads(request.content))
        result = io.BytesIO()
        size = tuple(map(int, payloads[-1]["size"].split("x")))
        Image.new("RGB", size, "blue").save(result, "PNG")
        return httpx.Response(200, json={"data":[{"b64_json":base64.b64encode(result.getvalue()).decode()}],"usage":{"input_tokens":100,"input_tokens_details":{"text_tokens":20,"image_tokens":80},"output_tokens":50}})
    real_client = httpx.Client
    monkeypatch.setattr("iswissq.imaging.httpx.Client", lambda **kw: real_client(transport=httpx.MockTransport(respond), **kw))
    monkeypatch.setenv("OPENAI_API_KEY", "test-only-dummy-credential")
    settings = Settings(style="monet", engine="cloud")
    recorded = []
    draft = ai_art(tmp_path / "source.png", settings, lambda *args: None, draft=True, usage_callback=lambda model,usage:recorded.append((model,usage)))
    ai_art(tmp_path / "source.png", settings, lambda *args: None, usage_callback=lambda model,usage:recorded.append((model,usage)))
    from iswissq.costs import image_api_cost
    assert [image_api_cost(model,usage)['usd'] for model,usage in recorded] == [.00224,.00224]
    assert [p["quality"] for p in payloads] == ["low", "high"]
    assert [p["output_format"] for p in payloads] == ["jpeg", "png"]
    assert "output_compression" not in payloads[1]
    assert [p["size"] for p in payloads] == ["944x704", "2880x2160"]
    assert draft.size == (944, 704)
    supplied = Image.open(io.BytesIO(base64.b64decode(payloads[0]["images"][0]["image_url"].split(",", 1)[1])))
    assert supplied.size == (939, 704)
    assert [p["model"] for p in payloads] == ["gpt-image-2.6-flare", "gpt-image-2"]
    assert payloads[0]["complexity"] == "low"
    assert "complexity" not in payloads[1]
    assert all(p["n"] == 1 for p in payloads)


def test_small_cloud_drafts_meet_api_size_limits_for_portrait_and_panorama():
    for source in [(400,400), (400,300), (300,400), (100,400), (400,100)]:
        w,h = cloud_draft_size(source)
        assert w % 16 == h % 16 == 0
        assert 655360 <= w*h < 700000
        assert max(w,h)/min(w,h) <= 3


def test_cloud_is_the_new_project_default_when_connected(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-only-dummy-credential")
    with TestClient(app) as client:
        p = upload_small_fixture(client)
        assert p["settings"]["engine"] == "cloud"
        assert p["draft"]["mode"] == "minimum"
        assert p["draft"]["request_pixels"] == [944, 704]
        saved = {**p["settings"], "style":"oil", "engine":"offline", "width":12, "height":9}
        client.put('/api/projects/'+p['id'], json={"name":p["name"],"settings":saved})
        newer = upload_small_fixture(client)
        assert newer["settings"]["engine"] == "cloud"
        assert newer["settings"]["style"] == "original"
        assert newer['jobs'] == []
        assert newer["settings"]["width"] == 12
        assert newer["settings"]["height"] == 9
        assert client.get('/api/projects/'+p['id']).json()["settings"]["engine"] == "offline"
        example = client.post('/api/examples/styled').json()
        assert example['settings']['engine'] == 'cloud'
        assert example['settings']['style'] == 'original'
        # The cached sample stays instant and does not enqueue an AI request.
        assert len(example['jobs']) == 1 and example['jobs'][0]['status'] == 'completed'
        assert example['jobs'][0]['settings']['style'] == 'monet'
        # Only an explicit style selection makes the preloaded sample eligible.
        selected = {**example['settings'],'style':'monet'}
        client.put('/api/projects/'+example['id'],json={'name':example['name'],'settings':selected})
        cached = client.post('/api/projects/'+example['id']+'/jobs',json={'kind':'preview','cloud_consent':True,'request_id':uuid.uuid4().hex}).json()
        assert cached['id'] == example['jobs'][0]['id']


def test_drafts_never_become_print_master_and_full_art_is_reused():
    with TestClient(app) as client:
        p = client.post("/api/examples/landscape").json()
        settings = {**p["settings"], "style":"monet", "engine":"offline", "width":2, "height":1.5, "ppi":100}
        def save():
            assert client.put('/api/projects/'+p['id'], json={"name":"Draft quality proof", "settings":settings}).status_code == 200
        def enqueue(kind):
            response = client.post('/api/projects/'+p['id']+'/jobs', json={"kind":kind,"setup_confirmed":True,"request_id":uuid.uuid4().hex})
            assert response.status_code == 202, response.text
            return response.json()
        save()
        draft = wait_job(client, enqueue("preview"))
        assert draft["result"]["artwork_quality"] == "draft"
        assert enqueue("preview")["id"] == draft["id"]
        full = wait_job(client, enqueue("prepare"))
        assert full["result"]["artwork_quality"] == "high"
        assert not full["result"]["reused_artwork"]
        assert full["result"]["artwork_pixels"][0] > 400
        settings["width"] = 2.5
        save()
        changed = wait_job(client, enqueue("prepare"))
        assert changed["artwork_source_job_id"] == full["id"]
        assert changed["result"]["reused_artwork"]
        assert changed["result"]["pixels"] == [250, 188]


def test_numeric_camera_filenames_get_a_readable_editable_title():
    with TestClient(app) as client:
        image = io.BytesIO()
        Image.new("RGB", (40, 30)).save(image, "PNG")
        p = client.post('/api/projects', files={"file":("1782043398371.png", image.getvalue(), "image/png")}).json()
        assert p["name"] == "Untitled artwork"
        renamed = client.put('/api/projects/'+p['id'], json={"name":"1782043398371", "settings":p["settings"]}).json()
        assert renamed["name"] == "1782043398371"


def test_queue_survives_cleanup_of_a_finished_verification_job():
    from iswissq import db
    from iswissq.queue import JobQueue
    class FinishedProcess:
        def poll(self):
            return 0
    db.initialize()
    queue = JobQueue()
    queue.start()
    try:
        queue.active = uuid.uuid4().hex  # Its completed record has already been removed.
        queue.process = FinishedProcess()
        deadline = time.monotonic() + 2
        while queue.active and time.monotonic() < deadline and queue.thread.is_alive():
            time.sleep(.05)
        assert queue.thread.is_alive()
        assert queue.active is None
    finally:
        queue.stop()


def test_surface_setup_is_small_local_cached_and_requires_no_full_render(monkeypatch):
    from iswissq import db
    from iswissq.config import DATA
    def forbidden(*args, **kwargs):
        raise AssertionError("Surface setup must never call an art renderer")
    monkeypatch.setattr('iswissq.imaging.ai_art', forbidden)
    monkeypatch.setattr('iswissq.imaging.offline_art', forbidden)
    with TestClient(app) as client:
        p = client.post('/api/examples/styled').json()
        assert len(p['jobs']) == 1 and p['jobs'][0]['kind'] == 'preview'
        assert (p['settings']['width'],p['settings']['height']) == (12,9)
        settings = {**p['settings'], 'width':20, 'height':20, 'ppi':300, 'fit':'contain', 'aspect_locked':False}
        client.put('/api/projects/'+p['id'], json={'name':p['name'],'settings':settings})
        missing_review = client.post('/api/projects/'+p['id']+'/jobs', json={'kind':'prepare','request_id':uuid.uuid4().hex})
        assert missing_review.status_code == 422
        # A slow full render elsewhere cannot put this bounded preview in its queue.
        busy = db.insert('jobs', {'id':uuid.uuid4().hex,'project_id':p['id'],'kind':'prepare','status':'running','settings':settings,'fingerprint':'unrelated','request_id':uuid.uuid4().hex,'progress':.04,'message':'Waiting for external AI','result':None})
        try:
            request = {'kind':'surface','request_id':uuid.uuid4().hex}
            response = client.post('/api/projects/'+p['id']+'/jobs',json=request)
            assert response.status_code == 202, response.text
            surface = response.json()
            assert surface['status'] == 'completed'
            assert surface['result']['pixels'] == [480,480]
            assert surface['result']['approximate']
            assert client.post('/api/projects/'+p['id']+'/jobs',json=request).json()['id'] == surface['id']
            assert not (DATA/'jobs'/surface['id']/'color.tif').exists()
            for name in ['surface.jpg','height.png','color-preview.jpg']:
                response = client.get(f"/api/jobs/{surface['id']}/files/{name}")
                assert response.headers['cache-control'] == 'private, max-age=86400, immutable'
                image = Image.open(io.BytesIO(response.content))
                assert image.size == (480,480)
            assert client.get('/api/projects/'+p['id']).headers['cache-control'] == 'no-store'
            settings['relief'] = 0
            client.put('/api/projects/'+p['id'],json={'name':p['name'],'settings':settings})
            flat = client.post('/api/projects/'+p['id']+'/jobs',json={'kind':'surface','request_id':uuid.uuid4().hex}).json()
            assert flat['id'] != surface['id']
            height = Image.open(io.BytesIO(client.get(f"/api/jobs/{flat['id']}/files/height.png").content))
            assert not np.asarray(height).any()
        finally:
            db.patch('jobs', busy['id'], {'status':'canceled'})


def test_surface_needs_the_selected_style_draft_and_cannot_start_ai():
    with TestClient(app) as client:
        p = client.post('/api/examples/portrait').json()
        settings = {**p['settings'],'style':'watercolor','engine':'cloud'}
        client.put('/api/projects/'+p['id'],json={'name':p['name'],'settings':settings})
        response = client.post('/api/projects/'+p['id']+'/jobs',json={'kind':'surface','request_id':uuid.uuid4().hex})
        assert response.status_code == 409
        assert 'style preview' in response.json()['detail']
        assert client.get('/api/projects/'+p['id']).json()['jobs'] == []


def test_examples_do_not_overwrite_the_saved_production_preferences():
    from iswissq import db
    with TestClient(app) as client:
        before = db.get('preferences','defaults')
        p = client.post('/api/examples/styled').json()
        settings = {**p['settings'],'width':1,'height':1,'ppi':100}
        client.put('/api/projects/'+p['id'],json={'name':p['name'],'settings':settings})
        assert db.get('preferences','defaults') == before


def test_relief_stays_on_visible_curved_marks_and_moves_with_the_artwork():
    source = Image.new('RGB',(360,280),'#888888')
    mask = Image.new('L',source.size,0)
    for target in (source,mask):
        draw = ImageDraw.Draw(target)
        color = 'white' if target.mode == 'RGB' else 255
        draw.line((35,45,305,65),fill=color,width=9)
        draw.line((55,100,95,235),fill=color,width=11)
        draw.arc((130,90,300,245),180,350,fill=color,width=9)
    height = np.asarray(relief_fields(source)['height'])
    nearby = np.asarray(mask.filter(ImageFilter.MaxFilter(7))) > 0
    raised = height > .08
    assert nearby[raised].mean() > .98
    assert (height[np.asarray(mask)>0] > .08).mean() > .9
    shifted = Image.new('RGB',source.size,'#888888')
    shifted.paste(source,(13,11))
    moved = np.asarray(relief_fields(shifted)['height'])
    assert np.array_equal(moved[11:,13:],height[:-11,:-13])
    rotated = np.asarray(relief_fields(source.transpose(Image.Transpose.ROTATE_90))['height'])
    assert np.corrcoef(rotated.ravel(),np.rot90(height).ravel())[0,1] > .97


def test_simple_scene_edges_do_not_become_invented_paint_ridges():
    step = Image.new('RGB',(200,100),'black')
    ImageDraw.Draw(step).rectangle((100,0,200,100),fill='white')
    assert not np.asarray(relief_fields(step)['height']).any()


@pytest.mark.parametrize('fit',['contain','crop'])
def test_exported_relief_and_color_keep_the_same_mark_geometry(tmp_path,fit):
    source = Image.new('RGB',(300,200),'#aaaaaa')
    draw = ImageDraw.Draw(source)
    draw.line((45,50,255,80),fill='black',width=9)
    draw.arc((85,85,225,185),170,355,fill='black',width=11)
    source.save(tmp_path/'final-converted.png',icc_profile=SRGB)
    settings = Settings(width=1.9,height=2.3,ppi=100,fit=fit)
    result = write_masters(tmp_path/'final-converted.png',tmp_path,settings,lambda *args:None)
    color = tifffile.imread(tmp_path/'color.tif')
    height = tifffile.imread(tmp_path/'relief.tif')
    assert height.shape == color.shape[:2] == (230,190)
    marks = Image.fromarray((color.min(axis=2)<120).astype('uint8')*255).filter(ImageFilter.MaxFilter(7))
    assert (np.asarray(marks)[height>3000] > 0).mean() > .98
    assert result['relief_method'] == 'visible-mark-ridges-v1'


def test_print_size_defaults_to_twelve_wide_and_links_both_dimensions():
    with TestClient(app) as client:
        landscape = client.post('/api/examples/landscape').json()
        portrait = client.post('/api/examples/portrait').json()
        assert (landscape['settings']['width'],landscape['settings']['height']) == (12,9)
        assert (portrait['settings']['width'],portrait['settings']['height']) == (12,16)
        settings = {**landscape['settings'],'width':8}
        p = client.put('/api/projects/'+landscape['id'],json={'name':landscape['name'],'settings':settings}).json()
        assert (p['settings']['width'],p['settings']['height']) == (8,6)
        settings = {**p['settings'],'height':3}
        p = client.put('/api/projects/'+p['id'],json={'name':p['name'],'settings':settings}).json()
        assert (p['settings']['width'],p['settings']['height']) == (4,3)


def test_standard_package_saves_without_a_named_printer():
    with TestClient(app) as client:
        p = client.post('/api/examples/landscape').json()
        settings = {**p['settings'],'width':1,'height':.75,'ppi':100,'style':'original','engine':'offline'}
        client.put('/api/projects/'+p['id'],json={'name':'Standard package check','settings':settings})
        job = wait_job(client,client.post('/api/projects/'+p['id']+'/jobs',json={'kind':'prepare','setup_confirmed':True,'request_id':uuid.uuid4().hex}).json())
        assert job['result']['export']['status'] == 'file preflighted'
        package = client.get(f"/api/jobs/{job['id']}/files/print-package.zip")
        assert package.status_code == 200
        with zipfile.ZipFile(io.BytesIO(package.content)) as archive:
            ticket = json.loads(archive.read('job-ticket.json'))
            assert 'printer_snapshot' not in ticket
            assert ticket['schema'] == 2
            assert not ticket['rip_verified'] and not ticket['physically_proofed']
            assert tifffile.imread(io.BytesIO(archive.read('relief.tif'))).shape == (75,100)
            assert not any(name.startswith('build-') for name in archive.namelist())
        exported = wait_job(client,client.post('/api/projects/'+p['id']+'/jobs',json={'kind':'export','request_id':uuid.uuid4().hex}).json())
        assert exported['result']['status'] == 'file preflighted'


def test_api_cost_handles_missing_usage_and_never_invents_a_zero():
    from iswissq.costs import image_api_cost,job_api_cost
    usage = {'input_tokens':100,'input_tokens_details':{'text_tokens':100,'image_tokens':0},'output_tokens':80}
    assert image_api_cost('gpt-image-2.6-flare',usage)['usd'] == .0029
    assert image_api_cost('unknown-model',{**usage,'ignore_me':'not numeric'})['usage'] == usage
    assert image_api_cost('gpt-image-2',usage)['usd'] == .0029
    for model,data in [('unknown-model',usage),('gpt-image-2',None),('gpt-image-2',{'input_tokens':100,'output_tokens':80}),('gpt-image-2',{**usage,'output_tokens':-1})]:
        assert image_api_cost(model,data)['usd'] is None
    old = {'kind':'prepare','settings':{'style':'monet','engine':'cloud'},'result':{}}
    assert job_api_cost(old)['usd'] is None
    assert job_api_cost({**old,'result':{'reused_artwork':True}})['usd'] == 0
    assert job_api_cost({**old,'settings':{'style':'original','engine':'cloud'}})['usd'] == 0


def test_api_usage_survives_a_later_artwork_failure(monkeypatch):
    from iswissq import db
    from iswissq.worker import run
    def returned_usage_then_failed(source,settings,progress,*,draft,usage_callback,interpretation=None):
        usage_callback('gpt-image-2',{'input_tokens':100,'input_tokens_details':{'text_tokens':100,'image_tokens':0},'output_tokens':80})
        raise ValueError('Image decoding failed after the paid API response')
    monkeypatch.setattr('iswissq.worker.ai_art',returned_usage_then_failed)
    with TestClient(app) as client:
        p=client.post('/api/examples/styled').json()
        job=db.insert('jobs',{'id':uuid.uuid4().hex,'project_id':p['id'],'kind':'prepare','status':'running','settings':{**p['settings'],'engine':'cloud','style':'monet'},'request_id':uuid.uuid4().hex,'progress':0,'result':None})
        try:
            with pytest.raises(ValueError,match='Image decoding failed'):
                run(job['id'])
            assert client.get('/api/jobs/'+job['id']).json()['api_cost']['usd'] == .0029
        finally:
            db.patch('jobs',job['id'],{'status':'failed','finished':time.time()})


@pytest.mark.parametrize('damage',['y-resolution','polarity','truncated','wrong-size','invalid-icc'])
def test_print_preflight_rejects_damaged_or_mismatched_masters(tmp_path,damage):
    source=tmp_path/'artwork.png'
    Image.new('RGB',(100,75),'#5577aa').save(source,icc_profile=SRGB)
    settings=Settings(width=1,height=.75,ppi=100)
    masters=tmp_path/'masters';masters.mkdir()
    write_masters(source,masters,settings,lambda *args:None)
    if damage=='y-resolution':
        with tifffile.TiffFile(masters/'color.tif',mode='r+') as file:
            file.pages[0].tags['YResolution'].overwrite((72,1))
    elif damage=='polarity':
        with tifffile.TiffFile(masters/'relief.tif',mode='r+') as file:
            file.pages[0].tags['PhotometricInterpretation'].overwrite(0)
    elif damage=='invalid-icc':
        with tifffile.TiffFile(masters/'color.tif',mode='r+') as file:
            tag=file.pages[0].tags[34675]
            tag.overwrite(bytes(len(tag.value)))
    elif damage=='truncated':
        file=masters/'relief.tif';file.write_bytes(file.read_bytes()[:-20])
    else:
        settings=Settings(width=2,height=1.5,ppi=100)
    with pytest.raises(ValueError,match='preflight failed'):
        make_package(masters,tmp_path/'package',{'id':'check','name':'Damaged fixture','source':{}},settings,lambda *args:None)
