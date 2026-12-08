#!/usr/bin/env python3
"""Check the private phone-to-computer handoff using disposable local artwork; no AI."""
import argparse
import getpass
import io
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import http.cookiejar
import uuid
import zipfile

from PIL import Image, ImageCms
from pillow_heif import register_heif_opener

parser = argparse.ArgumentParser()
parser.add_argument('--url', default='http://127.0.0.1:8793')
parser.add_argument('--ppi', type=int, default=100)
parser.add_argument('--width', type=float, default=1)
parser.add_argument('--height', type=float, default=.75)
args = parser.parse_args()
base = args.url.rstrip('/')
password = getpass.getpass('Site password: ')
phone = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
computer = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def request(opener, path, body=None, method=None, content_type='application/json'):
    data = json.dumps(body).encode() if body is not None and content_type == 'application/json' else body
    req = urllib.request.Request(base + path, data=data, headers={'Content-Type':content_type}, method=method)
    try:
        return opener.open(req, timeout=30)
    except urllib.error.HTTPError as error:
        return error


def api(path, body=None, method=None, opener=phone):
    with request(opener, path, body, method) as response:
        if response.status >= 400:
            raise RuntimeError(f'{path}: HTTP {response.status}')
        return json.load(response)


project = uploaded = None
try:
    assert request(phone, '/api/projects').status == 401
    api('/api/login', {'password':password}, 'POST')
    with request(phone, '/') as response:
        assert response.headers['X-Frame-Options'] == 'DENY'
        assert response.headers['X-Content-Type-Options'] == 'nosniff'
        assert "object-src 'none'" in response.headers['Content-Security-Policy']
    register_heif_opener(thumbnails=False, depth_images=False, aux_images=False)
    image = io.BytesIO()
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes()
    Image.new('RGB', (80,60), '#5391ad').save(image, format='HEIF', quality=-1, icc_profile=profile)
    boundary = 'iswissq-' + uuid.uuid4().hex
    payload = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="QA-iPhone.HEIC"\r\nContent-Type: image/heic\r\n\r\n').encode() + image.getvalue() + f'\r\n--{boundary}--\r\n'.encode()
    with request(phone, '/api/projects', payload, 'POST', 'multipart/form-data; boundary='+boundary) as response:
        assert response.status == 201
        uploaded = json.load(response)
    assert (uploaded['source']['width'],uploaded['source']['height']) == (80,60)
    assert api('/api/projects/'+uploaded['id'], method='DELETE')['deleted']
    uploaded = None
    project = api('/api/examples/landscape', {}, 'POST')
    settings = {**project['settings'], 'style':'original', 'engine':'offline', 'width':args.width, 'height':args.height, 'unit':'in', 'ppi':args.ppi}
    project = api('/api/projects/'+project['id'], {'name':'DISPOSABLE phone-to-USB check','settings':settings}, 'PUT')
    start = time.monotonic()
    job = api('/api/projects/'+project['id']+'/jobs', {'kind':'prepare','setup_confirmed':True,'request_id':uuid.uuid4().hex}, 'POST')
    while job['status'] in {'queued','running'} and time.monotonic()-start < 120:
        time.sleep(.3)
        job = api('/api/jobs/'+job['id'])
    assert job['status'] == 'completed', job.get('error',job['status'])
    assert job['api_cost']['usd'] == 0
    link = api('/api/jobs/'+job['id']+'/download-link', {}, 'POST')
    # A separate cookie jar represents the receiving computer.
    with request(computer, link['path']) as response:
        page = response.read().decode()
        assert response.status == 200 and page.count('<img ') == 1 and page.count('<a ') == 2
    assert request(computer, link['path'] + '/preview').status == 200
    password = None
    with request(computer, link['path'] + '/download') as response:
        assert response.status == 200 and response.headers['Cache-Control'] == 'no-store'
        assert '-print-files.zip' in response.headers['Content-Disposition']
        with zipfile.ZipFile(io.BytesIO(response.read())) as archive:
            assert archive.testzip() is None
            ticket = json.loads(archive.read('job-ticket.json'))
            assert not ticket['rip_verified'] and not ticket['physically_proofed']
            assert {'color.tif','relief.tif','job-ticket.json'} <= set(archive.namelist())
    project_id = project['id']
    assert api('/api/projects/'+project_id, method='DELETE')['deleted']
    project = None
    assert request(phone, link['path']).status == 410
    assert request(phone, '/api/projects/'+project_id).status == 404
    api('/api/logout', {}, 'POST')
    assert request(phone, '/api/projects').status == 401
    print(json.dumps({'status':'passed','heic':'80 x 60 primary photo with ICC','pixels':job['result']['pixels'],'ppi':args.ppi,'seconds':round(time.monotonic()-start,2),'api_cost_usd':0,'two_device_download':'passed','zip_crc':'passed','deletion_revokes_link':'passed','security_headers':'passed','logout':'passed'}))
finally:
    for item in (uploaded,project):
        if item:
            api('/api/projects/'+item['id'], method='DELETE')
