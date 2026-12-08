import base64
import io
import json
import uuid
from pathlib import Path

import httpx
import pytest
import tifffile
from fastapi.testclient import TestClient
from PIL import Image

from iswissq import db
from iswissq.app import app
from iswissq.config import DATA, EXPORTS
from iswissq.imaging import SRGB, ai_art, artwork_instruction, fingerprint
from iswissq.models import Settings
from iswissq.prompts import interpret_prompt
from iswissq.worker import run


PROMPT = 'remove for sale sign in front of house'
INTERPRETATION = "I'll remove the for sale sign in front of the house."


def fixture(client):
    assert client.post('/api/login', json={'password': 'local-test-password'}).status_code == 200
    return client.post('/api/examples/landscape').json()


def update(client, project, **changes):
    return client.put('/api/projects/' + project['id'], json={
        'name': project['name'], 'settings': {**project['settings'], **changes}})


def test_review_is_cached_invalidated_and_does_not_render(monkeypatch):
    calls = []
    def interpret(prompt):
        calls.append(prompt)
        return {'prompt': prompt, 'interpretation': INTERPRETATION, 'model': 'fixture'}
    monkeypatch.setattr('iswissq.app.interpret_prompt', interpret)
    with TestClient(app) as client:
        p = fixture(client)
        p = update(client, p, artwork_prompt='  ' + PROMPT + '  ').json()
        assert p['settings']['artwork_prompt'] == PROMPT
        assert calls == [] and p['prompt_review'] is None
        body = {'name': p['name'], 'settings': p['settings'], 'interpret_prompt': True}
        reviewed = client.put('/api/projects/' + p['id'], json=body).json()
        assert reviewed['prompt_review']['interpretation'] == INTERPRETATION
        assert reviewed['jobs'] == p['jobs']
        assert client.put('/api/projects/' + p['id'], json=body).json()['prompt_review'] == reviewed['prompt_review']
        assert calls == [PROMPT]
        changed = update(client, reviewed, artwork_prompt='Keep the sign and remove the car').json()
        assert changed['prompt_review'] is None
        assert client.put('/api/projects/' + p['id'], json=body).status_code == 409
        blank = update(client, changed, artwork_prompt='  ').json()
        assert blank['settings']['artwork_prompt'] == '' and blank['prompt_review'] is None
        assert client.post('/api/examples/landscape').json()['settings']['artwork_prompt'] == ''


def test_failed_interpretation_and_unreviewed_or_offline_edits_cannot_render(monkeypatch):
    with TestClient(app) as client:
        p = fixture(client)
        p = update(client, p, artwork_prompt=PROMPT).json()
        request = {'kind': 'prepare', 'setup_confirmed': True, 'cloud_consent': True, 'request_id': uuid.uuid4().hex}
        url = '/api/projects/' + p['id']
        assert client.post(url + '/jobs', json=request).status_code == 422
        def fail(prompt):
            raise ValueError('Prompt service unavailable')
        monkeypatch.setattr('iswissq.app.interpret_prompt', fail)
        response = client.put(url, json={'name': p['name'], 'settings': p['settings'], 'interpret_prompt': True})
        assert response.status_code == 422 and 'unavailable' in response.text
        assert client.get(url).json()['prompt_review'] is None
        db.patch('projects', p['id'], {'prompt_review': {'prompt': PROMPT, 'interpretation': INTERPRETATION}})
        response = client.post(url + '/jobs', json=request)
        assert response.status_code == 422 and 'Cloud AI' in response.text
        p = update(client, p, engine='cloud').json()
        monkeypatch.setenv('OPENAI_API_KEY', 'fixture-not-a-real-key')
        response = client.post(url + '/jobs', json={**request, 'cloud_consent': False})
        assert response.status_code == 422 and 'charge' in response.text


def test_prompt_review_race_never_overwrites_newer_settings(monkeypatch):
    with TestClient(app) as client:
        p = fixture(client)
        p = update(client, p, artwork_prompt=PROMPT).json()
        def interpret(prompt):
            db.patch('projects', p['id'], {'settings': {**p['settings'], 'artwork_prompt': 'Keep the sign', 'width': 8, 'height': 6}})
            return {'prompt': prompt, 'interpretation': INTERPRETATION}
        monkeypatch.setattr('iswissq.app.interpret_prompt', interpret)
        response = client.put('/api/projects/' + p['id'], json={'name': p['name'], 'settings': p['settings'], 'interpret_prompt': True}).json()
        assert response['settings']['artwork_prompt'] == 'Keep the sign'
        assert response['settings']['width'] == 8
        assert response['prompt_review'] is None


def test_response_adapter_uses_real_text_output_and_never_fabricates(monkeypatch):
    requests = []
    def respond(request):
        requests.append(json.loads(request.content))
        return httpx.Response(200, json={'status': 'completed', 'output': [{'type': 'message', 'content': [{'type': 'output_text', 'text': INTERPRETATION}]}], 'usage': {'input_tokens': 10, 'output_tokens': 12}})
    real_client = httpx.Client
    monkeypatch.setenv('OPENAI_API_KEY', 'fixture-not-a-real-key')
    monkeypatch.setattr('iswissq.prompts.httpx.Client', lambda **kw: real_client(transport=httpx.MockTransport(respond), **kw))
    result = interpret_prompt(PROMPT)
    assert result['interpretation'] == INTERPRETATION
    assert result['usage']['output_tokens'] == 12
    assert requests[0]['input'] == PROMPT and requests[0]['store'] is False


@pytest.mark.parametrize('style', ['original', 'monet'])
def test_full_image_request_combines_style_raw_prompt_and_review_but_draft_does_not(tmp_path, monkeypatch, style):
    sent = []
    Image.new('RGB', (80, 60), '#ccddee').save(tmp_path / 'source.png')
    encoded = base64.b64encode((tmp_path / 'source.png').read_bytes()).decode()
    def respond(request):
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={'data': [{'b64_json': encoded}]})
    real_client = httpx.Client
    monkeypatch.setenv('OPENAI_API_KEY', 'fixture-not-a-real-key')
    monkeypatch.setattr('iswissq.imaging.httpx.Client', lambda **kw: real_client(transport=httpx.MockTransport(respond), **kw))
    settings = Settings(style=style, engine='cloud', artwork_prompt=PROMPT)
    ai_art(tmp_path / 'source.png', settings, lambda *args: None, interpretation=INTERPRETATION)
    assert PROMPT in sent[0]['prompt'] and INTERPRETATION in sent[0]['prompt']
    assert 'priority' in sent[0]['prompt'] and sent[0]['quality'] == 'high'
    assert ('Claude Monet' if style == 'monet' else 'original visual style') in sent[0]['prompt']
    ai_art(tmp_path / 'source.png', settings, lambda *args: None, draft=True, interpretation=INTERPRETATION)
    assert PROMPT not in sent[1]['prompt'] and INTERPRETATION not in sent[1]['prompt']
    assert sent[1]['quality'] == 'low'


def test_prompt_changes_invalidate_masters_and_keep_unedited_drafts_reusable():
    a = Settings(style='monet', engine='cloud').model_dump()
    b = {**a, 'artwork_prompt': PROMPT}
    c = {**b, 'width': 8, 'height': 6, 'relief': .2}
    for kind in ['preview', 'surface']:
        assert fingerprint(a, kind) == fingerprint(b, kind)
    for kind in ['artwork', 'render']:
        assert fingerprint(a, kind) != fingerprint(b, kind)
    assert fingerprint(b, 'artwork') == fingerprint(c, 'artwork')
    assert fingerprint(b, 'render') != fingerprint(c, 'render')


def test_keep_original_with_prompt_edits_and_exports_generated_pixels(monkeypatch):
    from iswissq.app import create_project
    # No queue thread: run the real worker and package pipeline against an isolated job.
    db.initialize()
    p = create_project(Path('web/fixtures/landscape.jpg'), 'prompt-pipeline.jpg')
    settings = Settings(**{**p['settings'], 'style': 'original', 'engine': 'cloud', 'artwork_prompt': PROMPT, 'width': 1, 'height': .75, 'ppi': 100})
    review = {'prompt': PROMPT, 'interpretation': INTERPRETATION}
    p = db.patch('projects', p['id'], {'settings': settings.model_dump(), 'prompt_review': review})
    calls = []
    def image_edit(source, chosen, progress, **kwargs):
        calls.append((chosen, kwargs))
        return Image.new('RGB', (100, 75), (240, 20, 30))
    monkeypatch.setattr('iswissq.worker.ai_art', image_edit)
    ident = uuid.uuid4().hex
    db.insert('jobs', {'id': ident, 'project_id': p['id'], 'kind': 'prepare', 'settings': settings.model_dump(), 'prompt_review': review, 'status': 'running', 'printer_snapshot': {'recipe': 'spot-pdf', 'layer_count': 6}})
    # Editing the project while rendering must not rewrite the job's prompt in its ticket.
    db.patch('projects', p['id'], {'prompt_review': None, 'settings': {**settings.model_dump(), 'artwork_prompt': 'different next render'}})
    run(ident)
    job = db.get('jobs', ident)
    assert job['status'] == 'completed'
    assert len(calls) == 1 and calls[0][1]['interpretation'] == INTERPRETATION
    color = tifffile.imread(DATA / 'jobs' / ident / 'color.tif')
    assert tuple(color[20, 20]) == (240, 20, 30)
    package = EXPORTS / job['result']['export']['folder']
    ticket = json.loads((package / 'job-ticket.json').read_text())
    assert ticket['artwork_prompt'] == PROMPT and ticket['prompt_review'] == review
    assert 'printer_snapshot' not in ticket and ticket['color']['source_space'] == 'sRGB'
    assert not list(package.glob('build-*'))


def test_equipment_ui_and_endpoints_are_retired_legacy_project_still_opens():
    with TestClient(app) as client:
        p = fixture(client)
        db.patch('projects', p['id'], {'settings': {**p['settings'], 'printer_id': 'deleted-legacy-printer', 'material_preset_id': 'old'}})
        p = client.get('/api/projects/' + p['id']).json()
        assert 'printer_id' not in p['settings']
        assert update(client, p).status_code == 200
        for path in ['/api/printers', '/api/studio/defaults']:
            assert client.get(path).status_code == 404
        html = client.get('/').text.lower()
        assert 'printer' not in html and 'material-dialog' not in html
        assert 'models' not in client.get('/api/meta').json()
