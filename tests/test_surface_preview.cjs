const {test} = require('node:test');
const assert = require('node:assert/strict');
const {sample, detailCrop, fixedCrop, buildMesh, createViewIntent, DEPTH} = require('../web/surface-preview.js');
test('texture view waits for its surface, switches once, and accepts a cached surface', () => {
  const intent = createViewIntent();
  assert.equal(intent.resolve('surface-a', true), false);
  intent.request('surface-a');
  assert.equal(intent.resolve('surface-a', false), false);
  assert.equal(intent.resolve('surface-a', true), true);
  assert.equal(intent.resolve('surface-a', true), false);
  intent.request('cached-surface');
  assert.equal(intent.resolve('cached-surface', true), true);
});
test('manual view choices cancel a pending automatic switch', () => {
  const intent = createViewIntent();
  intent.request('surface-a');
  assert.equal(intent.resolve('surface-a', false), false);
  intent.cancel();
  assert.equal(intent.resolve('surface-a', true), false);
});
test('the latest texture owns the switch and changing context cancels it', () => {
  const intent = createViewIntent();
  intent.request('subtle'); intent.request('expressive');
  assert.equal(intent.resolve('expressive', false), false);
  assert.equal(intent.resolve('expressive', true), true);
  intent.request('project-a-surface');
  assert.equal(intent.resolve('project-b-surface', true), false);
  assert.equal(intent.resolve('project-a-surface', true), false);
});
function map(width, height, value) {
  const data = new Uint8ClampedArray(width * height * 4);
  for (let y = 0; y < height; y++) for (let x = 0; x < width; x++) {
    const offset = (y * width + x) * 4;
    data[offset] = data[offset + 1] = data[offset + 2] = value(x, y); data[offset + 3] = 255;
  }
  return {width, height, data};
}
test('height sampling interpolates and clamps the source map', () => {
  const image = map(2, 2, (x, y) => (x + y) * 100);
  assert.equal(sample(image, .5, .5), 100 / 255);
  assert.equal(sample(image, -2, -2), 0);
  assert.equal(sample(image, 2, 2), 200 / 255);
});
test('flat artwork stays flat with a stable central close-up', () => {
  const image = map(100, 60, () => 0), mesh = buildMesh(image);
  assert.equal(mesh.maxHeight, 0);
  assert.equal(mesh.crop.x, (1 - mesh.crop.w) / 2);
  assert.equal(mesh.crop.y, (1 - mesh.crop.h) / 2);
  for (let k = 0; k < mesh.positions.length; k += 3) {
    assert.equal(mesh.positions[k + 2], 0); assert.equal(mesh.normals[k + 2], 1);
  }
});
test('automatic close-up chooses detailed marks rather than blank margins', () => {
  const image = map(240, 120, (x, y) => x > 135 && x < 215 && y > 25 && y < 100 ? (x + y) % 2 * 255 : 0);
  const crop = detailCrop(image), center = crop.x + crop.w / 2;
  assert.ok(center > .55 && center < .95);
  assert.ok(Math.abs(crop.w * image.width - crop.h * image.height) < 1e-8);
  assert.ok(crop.x >= 0 && crop.y >= 0 && crop.x + crop.w <= 1 && crop.y + crop.h <= 1);
});
test('the same project keeps exactly the same section when textures or preview sizes change', () => {
  const artwork = map(240, 120, (x, y) => x > 135 && y > 25 ? (x + y) % 2 * 255 : 0);
  const crop = fixedCrop(artwork, 'fixed-section-fixture');
  for (const texture of [map(240, 120, () => 0), map(240, 120, (x, y) => x < 90 ? (x + y) % 2 * 255 : 0), map(480, 240, () => 180)]) {
    const same = fixedCrop(texture, 'fixed-section-fixture');
    assert.deepEqual(same, crop);
    const mesh = buildMesh(texture, same, 12);
    assert.deepEqual(mesh.crop, crop);
  }
  assert.notDeepEqual(fixedCrop(map(240, 120, () => 0), 'another-project-fixture'), crop);
});
test('mesh is displaced by saved heights and retains build strength', () => {
  const crop = {x: 0, y: 0, w: 1, h: 1};
  const full = buildMesh(map(20, 20, () => 200), crop, 8);
  const half = buildMesh(map(20, 20, () => 100), crop, 8);
  assert.ok(Math.abs(full.maxHeight - 200 / 255 * DEPTH) < 1e-7);
  assert.equal(full.maxHeight, half.maxHeight * 2);
  assert.ok(full.maxHeight / 2 < .015, 'Preview relief must stay shallow relative to the patch width');
});
test('color UVs and displaced vertices use the same crop with correct orientation', () => {
  const crop = {x: .2, y: .3, w: .4, h: .5};
  const mesh = buildMesh(map(20, 20, (x, y) => y * 10), crop, 4);
  assert.ok(Math.abs(mesh.uv[0] - .2) < 1e-7 && Math.abs(mesh.uv[1] - .3) < 1e-7);
  assert.equal(mesh.positions[0], -1); assert.equal(mesh.positions[1], 1);
  assert.ok(mesh.positions.at(-1) > mesh.positions[2]);
  assert.ok(Math.abs(mesh.uv.at(-2) - .6) < 1e-7 && Math.abs(mesh.uv.at(-1) - .8) < 1e-7);
});
test('normals are unit length and slope with the displaced surface', () => {
  const mesh = buildMesh(map(30, 30, x => x * 8), {x: 0, y: 0, w: 1, h: 1}, 8);
  for (let i = 0; i < mesh.normals.length; i += 3) {
    assert.ok(Math.abs(Math.hypot(...mesh.normals.slice(i, i + 3)) - 1) < 1e-6);
    assert.ok(mesh.normals[i] < 0); assert.equal(mesh.normals[i + 1], 0);
  }
});
test('mesh remains bounded on WebGL1 without 32-bit index extensions', () => {
  const mesh = buildMesh(map(10, 10, () => 200), undefined, 1000);
  assert.ok(mesh.indices instanceof Uint16Array);
  assert.equal(mesh.positions.length / 3, 241 ** 2);
  assert.equal(mesh.indices.length, 240 * 240 * 6);
  assert.equal(Math.max(...mesh.indices.subarray(-6)), 241 ** 2 - 1);
});
test('view updates reuse a context, leaving releases it, and unsupported devices keep a fallback', async () => {
  const api = require('../web/surface-preview.js');
  const saved = {document: global.document, Image: global.Image, window: global.window, ResizeObserver: global.ResizeObserver};
  let lost = 0, buffers = 0, loads = 0, nextFrame = 0;
  const frames = new Map(), events = new Map(), mediaEvents = new Map(), angles = [];
  const reduced = {matches: true, addEventListener: (name, fn) => mediaEvents.set(name, fn), removeEventListener: name => mediaEvents.delete(name)};
  const gl = new Proxy({
    createBuffer: () => { buffers++; return {}; }, deleteBuffer: () => buffers--,
    createShader: () => ({}), getShaderParameter: () => true,
    createProgram: () => ({}), getProgramParameter: () => true,
    createTexture: () => ({}), getAttribLocation: () => 0,
    getUniformLocation: (_program, name) => name, uniform1f: (name, value) => { if (name === 'rotation') angles.push(value); },
    getExtension: () => ({loseContext: () => lost++}),
  }, {get: (target, key) => target[key] || (/^[A-Z_]+$/.test(key) ? 1 : () => {})});
  const canvas = {dataset: {}, isConnected: true, parentElement: {getBoundingClientRect: () => ({width: 350, height: 235})},
    addEventListener() {}, removeEventListener() {}, getContext: () => gl};
  const elements = () => {
    const clicks = new Map();
    return {color: '/color.jpg', height: '/height.png', fallback: {hidden: false}, note: {},
      motionButton: {dataset: {}, addEventListener: (name, fn) => clicks.set(name, fn), removeEventListener: name => clicks.delete(name), click: () => clicks.get('click')()},
      context: {style: {}, querySelector: () => ({style: {}})}};
  };
  global.document = {visibilityState: 'visible', querySelector: () => null, addEventListener: (name, fn) => events.set(name, fn), removeEventListener: name => events.delete(name),
    createElement: () => ({getContext: () => ({drawImage() {}, getImageData: () => map(16, 16, x => x * 10)})})};
  global.window = {devicePixelRatio: 2, matchMedia: () => reduced,
    requestAnimationFrame: fn => { const id = ++nextFrame; frames.set(id, fn); return id; }, cancelAnimationFrame: id => frames.delete(id)};
  global.ResizeObserver = class {observe() {} disconnect() {}};
  global.Image = class {
    naturalWidth = 16; naturalHeight = 16;
    set src(url) { if (url) { loads++; queueMicrotask(() => this.onload?.()); } }
  };
  const settle = () => new Promise(resolve => setImmediate(resolve));
  try {
    const first = elements(); api.mount(canvas, first); await settle();
    assert.equal(canvas.dataset.status, 'ready'); assert.equal(buffers, 4); assert.equal(first.fallback.hidden, true);
    assert.equal(frames.size, 1, 'Surface starts rotating automatically, including with gentler reduced motion');
    reduced.matches = false; mediaEvents.get('change')(); assert.equal(frames.size, 1);
    for (const time of [100, 150]) { const callbacks = [...frames.values()]; frames.clear(); callbacks.forEach(fn => fn(time)); }
    assert.notEqual(angles.at(-1), angles.at(-2)); assert.ok(angles.every(a => a >= .04 && a <= .40));
    document.querySelector = () => ({contains: () => false});
    const obscured = [...frames.values()]; frames.clear(); obscured.forEach(fn => fn(200)); assert.equal(frames.size, 0);
    document.querySelector = () => null; events.get('close')(); assert.equal(frames.size, 1);
    document.visibilityState = 'hidden'; events.get('visibilitychange')(); assert.equal(frames.size, 0);
    document.visibilityState = 'visible'; events.get('visibilitychange')(); assert.equal(frames.size, 1);
    first.motionButton.click(); assert.equal(frames.size, 0); assert.equal(first.motionButton.textContent, 'Rotate preview');
    first.motionButton.click(); assert.equal(frames.size, 1);
    const next = elements(); next.height = '/new-height.png'; api.mount(canvas, next); await settle();
    assert.equal(canvas.dataset.status, 'ready'); assert.equal(lost, 0); assert.equal(buffers, 4); assert.equal(frames.size, 1);
    api.dispose(canvas); assert.equal(buffers, 0); assert.equal(frames.size, 0); assert.equal(events.size, 0); assert.equal(mediaEvents.size, 0);
    canvas.isConnected = false; api.clear(); assert.equal(lost, 1);
    const unsupported = {...canvas, dataset: {}, isConnected: true, getContext: () => null}, fallback = elements();
    api.mount(unsupported, fallback); await settle();
    assert.equal(unsupported.dataset.status, 'unavailable'); assert.equal(fallback.fallback.hidden, false);
    assert.match(fallback.note.textContent, /shaded preview/);
    const count = loads; api.mount(unsupported, fallback); await settle(); assert.equal(loads, count);
  } finally { api.clear(); Object.assign(global, saved); }
});
