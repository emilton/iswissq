import io
import time
import uuid
import zipfile

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageOps

from iswissq import auth, db
from iswissq.app import app
from iswissq.cleanup import RETENTION_SECONDS, cleanup_expired
from iswissq.config import DATA, EXPORTS
from iswissq.imaging import SRGB, normalize_source


def sign_in(client):
    response = client.post('/api/login', json={'password': 'local-test-password'})
    assert response.status_code == 200
    return response


def packaged_project(client):
    p = client.post('/api/examples/landscape').json()
    ident = uuid.uuid4().hex
    folder = EXPORTS / ('security-fixture-' + ident[:8])
    folder.mkdir()
    with zipfile.ZipFile(folder / 'print-package.zip', 'w') as archive:
        archive.writestr('README.txt', 'Download, extract, and copy these files to a USB drive.')
    job = db.insert('jobs', {'id': ident, 'project_id': p['id'], 'kind': 'export', 'status': 'completed',
        'settings': p['settings'], 'result': {'folder': folder.name, 'files': ['print-package.zip']}})
    return p, job, folder


def test_password_protects_pages_artwork_api_and_downloads_and_logout_revokes_session():
    with TestClient(app) as client:
        for path in ['/', '/workflow.html', '/app.js', '/surface-preview.js', '/d/a-short-link']:
            result = client.get(path, follow_redirects=False)
            assert result.status_code == 303
            assert result.headers['location'].startswith('/login?next=')
        for path in ['/api/meta', '/api/projects', '/api/projects/unknown/image', '/api/jobs/unknown/files/print-package.zip']:
            assert client.get(path).status_code == 401
        assert client.get('/api/health').status_code == 200
        assert client.post('/api/login', json={'password': 'wrong'}).status_code == 401
        response = sign_in(client)
        cookie = response.headers['set-cookie']
        assert 'HttpOnly' in cookie and 'SameSite=strict' in cookie
        token = client.cookies.get(auth.COOKIE)
        assert db.get('sessions', auth.token_id(token)) is not None
        assert db.get('sessions', token) is None
        assert client.get('/api/meta').status_code == 200
        headers = client.get('/').headers
        assert headers['x-frame-options'] == 'DENY'
        assert headers['x-content-type-options'] == 'nosniff'
        assert "object-src 'none'" in headers['content-security-policy']
        assert client.get('/openapi.json').status_code == 404
        assert client.post('/api/logout').status_code == 200
        assert db.get('sessions', auth.token_id(token)) is None
        assert client.get('/api/projects').status_code == 401


def test_cross_site_mutations_bad_hosts_and_external_return_urls_are_rejected():
    with TestClient(app) as client:
        assert client.get('/login', headers={'host': 'evil.example'}).status_code == 400
        client.get('/login?next=https://evil.example/')
        assert sign_in(client).json()['next'] == '/'
        for value in ['//evil.example', '/\\evil.example', '/\r\nheader']:
            assert auth.return_path(value) == '/'
        assert client.post('/api/examples/landscape', headers={'origin': 'https://evil.example'}).status_code == 403
        assert client.post('/api/examples/landscape', headers={'sec-fetch-site': 'cross-site'}).status_code == 403


def test_sessions_expire_and_password_changes_invalidate_existing_sessions(monkeypatch):
    with TestClient(app) as client:
        sign_in(client)
        token = client.cookies.get(auth.COOKIE)
        db.patch('sessions', auth.token_id(token), {'expires': time.time() - 1})
        assert client.get('/api/projects').status_code == 401
        sign_in(client)
        monkeypatch.setenv('ISWISSQ_PASSWORD_HASH', auth.password_hash('a-new-test-password'))
        assert client.get('/api/projects').status_code == 401


def test_missing_password_configuration_fails_closed(monkeypatch):
    monkeypatch.delenv('ISWISSQ_PASSWORD_HASH', raising=False)
    with TestClient(app) as client:
        assert client.get('/api/meta').status_code == 401
        assert client.post('/api/login', json={'password': 'anything'}).status_code == 503


def test_repeated_password_failures_are_throttled():
    with TestClient(app, client=('rate-test', 1234)) as client:
        for _ in range(10):
            assert client.post('/api/login', json={'password': 'wrong'}).status_code == 401
        response = client.post('/api/login', json={'password': 'local-test-password'})
        assert response.status_code == 429 and response.headers['retry-after'] == '900'


def test_public_preview_download_needs_no_login_and_is_revoked_by_deletion():
    with TestClient(app) as phone:
        sign_in(phone)
        p, job, folder = packaged_project(phone)
        link = phone.post(f"/api/jobs/{job['id']}/download-link").json()
        assert len(link['path'].split('/')[-1]) == 22
        assert link['url'] == 'https://downloads.example.test' + link['path']
        assert link['expires'] == p['created'] + RETENTION_SECONDS
        assert phone.post(f"/api/jobs/{job['id']}/download-link").json() == link
        with TestClient(app) as computer:
            result = computer.get(link['path'], follow_redirects=False)
            assert result.status_code == 200
            assert result.headers['content-type'].startswith('text/html')
            assert result.text.count('<img ') == 1 and result.text.count('<a ') == 2
            assert 'Sign out' not in result.text and 'Open studio' not in result.text
            assert computer.get(link['path'] + '/preview').headers['content-type'] == 'image/jpeg'
            assert computer.get('/api/projects').status_code == 401
            result = computer.get(link['path'] + '/download')
            assert result.headers['cache-control'] == 'no-store'
            assert 'attachment' in result.headers['content-disposition']
            with zipfile.ZipFile(io.BytesIO(result.content)) as archive:
                assert archive.testzip() is None
        assert phone.delete('/api/projects/' + p['id']).status_code == 200
        assert not folder.exists()
        assert not (DATA / 'projects' / p['id']).exists()
        assert db.get('jobs', job['id']) is None
        assert phone.get(link['path']).status_code == 410
        assert phone.get(link['path'] + '/preview').status_code == 410
        assert phone.get(link['path'] + '/download').status_code == 410
        assert phone.get('/api/projects/' + p['id']).status_code == 404


def test_cleanup_uses_creation_age_removes_all_owned_files_and_preserves_active_and_new_projects():
    db.initialize()
    now = time.time()
    items = []
    for label, created in [('expired', now - RETENTION_SECONDS - 1), ('active', now - RETENTION_SECONDS - 1), ('new', now - RETENTION_SECONDS + 60)]:
        ident = uuid.uuid4().hex
        path = DATA / 'projects' / ident
        path.mkdir()
        (path / 'original-upload').write_bytes(b'private original')
        project = db.insert('projects', {'id': ident, 'name': label, 'created': created, 'updated': now})
        job_id = uuid.uuid4().hex
        job_dir = DATA / 'jobs' / job_id
        job_dir.mkdir()
        (job_dir / 'worker.log').write_text('private log')
        folder = EXPORTS / ('previous-title-' + job_id[:8] if label == 'expired' else label + '-' + job_id[:8])
        folder.mkdir()
        (folder / 'print-package.zip').write_bytes(b'package')
        db.insert('jobs', {'id': job_id, 'project_id': ident, 'kind': 'prepare', 'status': 'queued' if label == 'active' else 'completed', 'export_folder':folder.name, 'result': None if label == 'expired' else {'export': {'folder': folder.name}}})
        db.insert('shares', {'id': uuid.uuid4().hex, 'project_id': ident, 'job_id': job_id, 'expires': created + RETENTION_SECONDS})
        items.append((project, job_id, folder, job_dir))
    try:
        result = cleanup_expired(now)
        assert result['deleted'] >= 1 and result['active_deferred'] >= 1
        expired, active, new = items
        assert db.get('projects', expired[0]['id']) is None
        assert not expired[2].exists() and not expired[3].exists()
        for item in [active, new]:
            assert db.get('projects', item[0]['id']) and item[2].is_dir() and item[3].is_dir()
    finally:
        for p, j, folder, _ in items:
            if db.get('jobs', j):
                db.patch('jobs', j, {'status': 'canceled'})
            if db.get('projects', p['id']):
                db.patch('projects', p['id'], {'created': 0})
        cleanup_expired(now)


def test_heic_upload_uses_primary_photo_at_full_size_with_profile_and_orientation(tmp_path):
    primary = Image.new('RGB', (80, 60), (20, 150, 230))
    exif = Image.Exif(); exif[274] = 6
    encoded = tmp_path / 'iphone.heic'
    Image.new('RGB', (32, 32), 'red').save(encoded, format='HEIF', save_all=True,
        append_images=[primary], primary_index=1, quality=-1, icc_profile=SRGB, exif=exif)
    with Image.open(encoded) as raw:
        assert raw.tell() == 1 and raw.info['primary']
        expected = ImageOps.exif_transpose(raw).convert('RGB')
    with TestClient(app) as client:
        sign_in(client)
        result = client.post('/api/projects', files={'file': ('IMG_1234.HEIC', encoded.read_bytes(), 'image/heic')})
        assert result.status_code == 201, result.text
        p = result.json()
        assert (p['source']['width'], p['source']['height']) == expected.size
        native = Image.open(DATA / 'projects' / p['id'] / 'source-native.tif')
        assert native.info['icc_profile'] == SRGB
        assert native.getpixel((5, 5)) == expected.getpixel((5, 5))
        assert (DATA / 'projects' / p['id'] / 'original-upload').read_bytes() == encoded.read_bytes()
        assert client.delete('/api/projects/' + p['id']).status_code == 200


def test_corrupt_heic_is_rejected_without_leaving_a_project():
    with TestClient(app) as client:
        sign_in(client)
        before = {p['id'] for p in client.get('/api/projects').json()}
        result = client.post('/api/projects', files={'file': ('bad.heic', b'not a photo', 'image/heic')})
        assert result.status_code == 422
        assert {p['id'] for p in client.get('/api/projects').json()} == before


def test_iphone_multi_picture_jpeg_upload_uses_primary_photo_not_auxiliary_image(tmp_path):
    from PIL import ImageCms
    import hashlib
    encoded=tmp_path/'IMG_HDR.JPG'
    primary=Image.new('RGB',(80,60),'#a35c42')
    auxiliary=Image.new('RGB',(20,15),'white')
    exif=Image.Exif();exif[274]=6
    primary.save(encoded,format='MPO',save_all=True,append_images=[auxiliary],quality=95,icc_profile=SRGB,exif=exif)
    with Image.open(encoded) as raw:
        assert raw.format=='MPO' and raw.n_frames==2 and raw.tell()==0
        expected=ImageOps.exif_transpose(raw).convert('RGB')
    with TestClient(app) as client:
        sign_in(client)
        response=client.post('/api/projects',files={'file':('IMG_HDR.JPG',encoded.read_bytes(),'image/jpeg')})
        assert response.status_code==201,response.text
        project=response.json()
        try:
            info=project['source']
            assert info['source_format']=='MPO' and info['frame_count']==2
            assert (info['width'],info['height'])==expected.size
            assert info['source_sha256']==hashlib.sha256(encoded.read_bytes()).hexdigest()
            assert 'primary still photo' in info['color_note'] and 'HDR gain map' in info['color_note']
            with Image.open(DATA/'projects'/project['id']/'source-native.tif') as native:
                assert native.info['icc_profile']==SRGB
                assert native.size==expected.size
                assert native.getpixel((5,5))==expected.getpixel((5,5))
                assert native.getexif().get(274,1)==1
            assert (DATA/'projects'/project['id']/'original-upload').read_bytes()==encoded.read_bytes()
        finally:
            client.delete('/api/projects/'+project['id'])


def test_multi_page_tiff_still_requires_a_single_image(tmp_path):
    path=tmp_path/'pages.tif'
    Image.new('RGB',(20,20),'red').save(path,save_all=True,append_images=[Image.new('RGB',(20,20),'blue')])
    with pytest.raises(ValueError,match='single image'):
        normalize_source(path,tmp_path/'source.png')


def test_upload_handoff_diagnostics_require_authentication_and_exclude_private_content(caplog):
    import logging
    body={'request_id':uuid.uuid4().hex,'stage':'read_complete','mime':'image/heic','size':12345}
    with TestClient(app) as client:
        assert client.post('/api/upload-events',json=body).status_code == 401
        sign_in(client)
        with caplog.at_level(logging.INFO,logger='uvicorn.error'):
            assert client.post('/api/upload-events',json=body).status_code == 200
            assert client.post('/api/upload-events',json={**body,'filename':'private-photo.heic'}).status_code == 422
            assert client.post('/api/upload-events',json={**body,'stage':'private EXIF text'}).status_code == 422
        assert 'Photo upload handoff' in caplog.text and 'read_complete' in caplog.text
        assert 'private-photo' not in caplog.text and 'private EXIF' not in caplog.text
        assert client.post('/api/upload-events',json=body,headers={'origin':'https://other.example'}).status_code == 403


def test_deleting_active_project_stops_worker_before_removing_its_files():
    from iswissq.app import queue
    class Worker:
        stopped = False
        def poll(self):
            return 0 if self.stopped else None
        def terminate(self):
            self.stopped = True
        def wait(self, timeout):
            assert self.stopped
            return 0
    with TestClient(app) as client:
        sign_in(client)
        queue.stop()
        p = client.post('/api/examples/landscape').json()
        ident = uuid.uuid4().hex
        job = db.insert('jobs', {'id': ident, 'project_id': p['id'], 'kind': 'prepare', 'status': 'running', 'settings': p['settings'], 'result': None})
        folder = DATA / 'jobs' / ident
        folder.mkdir()
        worker = Worker()
        queue.active, queue.process = job['id'], worker
        assert client.delete('/api/projects/' + p['id']).status_code == 200
        assert worker.stopped and queue.active is None and queue.process is None
        assert not folder.exists() and db.get('jobs', ident) is None
