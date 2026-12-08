import assert from 'node:assert/strict';
import test from 'node:test';
import worker from '../worker/index.js';

const origin = 'https://iswissq.example.test';
const env = {STUDIO_ORIGIN:'https://station.example.ts.net:8443/studio', STUDIO_GATEWAY_TOKEN:'fixture-token', STUDIO_PUBLIC_HOST:'iswissq.example.test'};
let sent;
globalThis.fetch = async (url, options) => {
  sent = {url, ...options};
  return new Response('fixture', {headers:{'Content-Type':'image/png', 'Cache-Control':'public, max-age=86400', 'Set-Cookie':'iswissq_session=fixture; HttpOnly; Secure; SameSite=Strict'}});
};
const request = (path, options={}) => worker.fetch(new Request(origin+path, options), env);

test('only studio routes reach the fixed upstream; configuration fails closed', async () => {
  for(const path of ['/api/health','/api/printers','/api/studio/defaults','/openapi.json','/.env','/studio/','/api/admin','/api/projects/../../settings.env','/https://evil.example/']) {
    sent = null;
    assert.equal((await request(path)).status,404,path);
    assert.equal(sent,null);
  }
  assert.equal((await worker.fetch(new Request(origin+'/'),{})).status,503);
  assert.equal((await worker.fetch(new Request('https://other.example/'),env)).status,503);
  await request('/api/projects');
  assert.equal(sent.url,env.STUDIO_ORIGIN+'/api/projects');
});

test('same-origin writes, image uploads, updates and deletion are supported; cross-site writes fail', async () => {
  const id='a'.repeat(32);
  for(const [method,path] of [['POST','/api/login'],['POST','/api/projects'],['POST',`/api/projects/${id}/jobs`],['POST',`/api/jobs/${id}/download-link`],['PUT',`/api/projects/${id}`],['DELETE',`/api/projects/${id}`]]) {
    assert.equal((await request(path,{method,headers:{Origin:origin},body:method==='DELETE'?undefined:'{}'})).status,200);
    assert.equal(sent.method,method);
  }
  for(const headers of [{},{Origin:'https://evil.example'},{Origin:'http://iswissq.example.test'},{Origin:origin,'Sec-Fetch-Site':'cross-site'}]) {
    sent=null;
    assert.equal((await request('/api/login',{method:'POST',headers})).status,403);
    assert.equal(sent,null);
  }
  assert.equal((await request('/api/projects',{method:'POST',headers:{Origin:origin,'Content-Length':String(43*1024*1024)}})).status,413);
});

test('only studio cookies cross the edge; identity spoofing and shared caches are blocked', async () => {
  const response=await request('/api/jobs/'+'a'.repeat(32)+'/files/preview.jpg', {headers:{
    Cookie:'other=secret; iswissq_session=fixture; iswissq_return=%2F; iswissq_session_bad=wrong',
    Authorization:'Bearer private', 'X-iSwissQ-Gateway':'attacker', 'Tailscale-User-Login':'owner',
    'X-Forwarded-For':'192.168.1.1',Range:'bytes=0-4'
  }});
  assert.equal(sent.headers.get('Cookie'),'iswissq_session=fixture; iswissq_return=%2F');
  assert.equal(sent.headers.get('X-iSwissQ-Gateway'),env.STUDIO_GATEWAY_TOKEN);
  for(const name of ['Authorization','Tailscale-User-Login','X-Forwarded-For']) assert.equal(sent.headers.has(name),false);
  assert.equal(sent.headers.get('Range'),'bytes=0-4');
  assert.equal(response.headers.get('Cache-Control'),'private, no-store');
  assert.equal(response.headers.get('CDN-Cache-Control'),'no-store');
  assert.match(response.headers.get('Set-Cookie'),/HttpOnly; Secure; SameSite=Strict/);
  assert.equal(await response.text(),'fixture');
});

test('redirects stay on the public site and upstream failures do not leak details', async () => {
  const original=globalThis.fetch;
  try {
    globalThis.fetch=async()=>new Response(null,{status:303,headers:{Location:'/login?next=%2F'}});
    assert.equal((await request('/')).headers.get('Location'),'/login?next=%2F');
    for(const target of ['https://evil.example/','//evil.example/','/\\evil.example/']) {
      globalThis.fetch=async()=>new Response(null,{status:303,headers:{Location:target}});
      assert.equal((await request('/')).status,502);
    }
    globalThis.fetch=async()=>{throw new Error('private upstream configuration');};
    const response=await request('/');
    assert.equal(response.status,502);
    assert.doesNotMatch(await response.text(),/private upstream configuration/);
  } finally {globalThis.fetch=original;}
});
