import io
import time
import zipfile

from fastapi.testclient import TestClient

from iswissq import db
from iswissq.app import app as studio
from iswissq.public_app import app as public
from test_access_and_retention import packaged_project, sign_in


def test_public_listener_has_picture_download_and_private_project_return():
    with TestClient(studio) as phone, TestClient(public) as visitor:
        sign_in(phone)
        project, job, _ = packaged_project(phone)
        link = phone.post('/api/jobs/' + job['id'] + '/download-link').json()
        page = visitor.get(link['path'])
        assert page.status_code == 200
        assert page.text.count('<img ') == 1 and page.text.count('<a ') == 2
        assert '<script' not in page.text and '<form' not in page.text
        assert 'noindex' in page.headers['x-robots-tag']
        assert page.headers['cache-control'] == 'no-store'
        assert page.headers['referrer-policy'] == 'no-referrer'
        assert visitor.get('/share.css').status_code == 200
        assert visitor.get(link['path'] + '/preview').status_code == 200
        data = visitor.get(link['path'] + '/download')
        assert data.status_code == 200 and 'attachment' in data.headers['content-disposition']
        with zipfile.ZipFile(io.BytesIO(data.content)) as archive:
            assert archive.testzip() is None
        assert visitor.get(link['path'] + '/download', headers={'Range': 'bytes=0-9'}).status_code == 206
        for path in ['/', '/login', '/app.js', '/index.html', '/api/meta', '/api/health', '/api/projects', '/api/projects/' + project['id'], '/api/jobs/' + job['id'] + '/files/print-package.zip', '/openapi.json']:
            assert visitor.get(path).status_code == 404, path
        assert visitor.post('/api/login', json={'password': 'local-test-password'}).status_code == 404
        assert visitor.delete('/api/projects/' + project['id']).status_code == 404
        assert visitor.get(link['path'], headers={'host': 'evil.example'}).status_code == 400
        phone.delete('/api/projects/' + project['id'])


def test_expiry_and_private_legacy_tokens_cannot_be_used_on_public_listener():
    with TestClient(studio) as phone, TestClient(public) as visitor:
        sign_in(phone)
        project, job, _ = packaged_project(phone)
        link = phone.post('/api/jobs/' + job['id'] + '/download-link').json()
        token = link['path'].split('/')[-1]
        db.patch('shares', token, {'expires': time.time() - 1})
        for suffix in ['', '/preview', '/download']:
            assert visitor.get(link['path'] + suffix).status_code == 410
        legacy = 'private12345'
        db.insert('shares', {'id': legacy, 'project_id': project['id'], 'job_id': job['id'], 'expires': time.time() + 100})
        assert visitor.get('/d/' + legacy).status_code == 410
        assert phone.get('/d/' + legacy).status_code == 200  # Old private links retain their authenticated behavior.
        assert visitor.get('/d/' + 'x' * 22).status_code == 410
        phone.delete('/api/projects/' + project['id'])


def test_missing_public_origin_fails_clearly_and_studio_omits_sign_out(monkeypatch):
    with TestClient(studio) as phone:
        sign_in(phone)
        assert 'data-action="logout"' not in phone.get('/').text
        project, job, _ = packaged_project(phone)
        monkeypatch.delenv('ISWISSQ_PUBLIC_URL')
        assert phone.post('/api/jobs/' + job['id'] + '/download-link').status_code == 503
        phone.delete('/api/projects/' + project['id'])


def test_iswissq_branding_and_return_link_do_not_grant_studio_access():
    from html import unescape
    import re
    from urllib.parse import urlsplit, parse_qs
    with TestClient(studio) as phone, TestClient(public) as visitor:
        sign_in(phone)
        project, job, _ = packaged_project(phone)
        link = phone.post('/api/jobs/' + job['id'] + '/download-link').json()
        page = visitor.get(link['path'])
        assert 'property="og:site_name" content="iSwissQ"' in page.text
        assert 'property="og:title"' in page.text and '· iSwissQ' in page.text
        back = unescape(re.search(r'class="back-to-project" href="([^"]+)"', page.text)[1])
        parsed = urlsplit(back)
        assert parsed.netloc == 'iswissq.example.test'
        assert parse_qs(parsed.query) == {'project': [project['id']], 'step': ['artwork']}
        # Returning to the first stage does not transfer the public download token or a session.
        assert 'iswissq_session' not in page.headers.get('set-cookie', '')
        with TestClient(studio) as signed_out:
            response = signed_out.get('/?' + parsed.query, follow_redirects=False)
            assert response.status_code == 303
            assert 'step%3Dartwork' in response.headers['location']
            assert signed_out.get('/api/projects/' + project['id']).status_code == 401
        phone.delete('/api/projects/' + project['id'])


def test_old_infrastructure_links_redirect_to_iswissq_and_expired_ones_stay_expired():
    from fastapi import Request
    from iswissq.sharing import share_page
    with TestClient(studio) as phone:
        sign_in(phone)
        project, job, _ = packaged_project(phone)
        path = phone.post('/api/jobs/' + job['id'] + '/download-link').json()['path']
        token = path.split('/')[-1]
        request = Request({'type':'http', 'scheme':'https', 'server':('old.example.ts.net',8443), 'path':path, 'headers':[], 'query_string':b''})
        response = share_page(token, request)
        assert response.status_code == 307
        assert response.headers['location'] == 'https://iswissq.example.test' + path
        phone.delete('/api/projects/' + project['id'])
        assert share_page(token, request).status_code == 410


def test_retired_job_actions_and_equipment_endpoints_cannot_start_work():
    import uuid
    with TestClient(studio) as phone:
        sign_in(phone)
        project = phone.post('/api/examples/landscape').json()
        for kind in ['test','render']:
            response = phone.post('/api/projects/' + project['id'] + '/jobs', json={'kind':kind, 'setup_confirmed':True, 'request_id':uuid.uuid4().hex})
            assert response.status_code == 422
        assert phone.post('/api/example').status_code in {404,405}
        html = phone.get('/').text
        for removed in ['inspect-dialog','example-dialog','printer-dialog','material-dialog']:
            assert removed not in html
        assert phone.get('/api/projects/' + project['id']).json()['jobs'] == []
        phone.delete('/api/projects/' + project['id'])


def test_missing_edited_preview_cannot_show_the_unedited_original():
    with TestClient(studio) as phone:
        sign_in(phone)
        project, job, _ = packaged_project(phone)
        db.patch('jobs', job['id'], {'settings': {**job['settings'], 'artwork_prompt': 'Remove the cars'}})
        response = phone.post('/api/jobs/' + job['id'] + '/download-link')
        assert response.status_code == 404
        phone.delete('/api/projects/' + project['id'])
