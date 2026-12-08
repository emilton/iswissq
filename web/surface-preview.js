'use strict';
(() => {
  // Shallow illustrative depth, not millimeters. It never changes the height
  // map, artwork, or printer files.
  const DEPTH = .024;
  // One-shot view change owned by a texture choice. A manual tab choice can
  // cancel it while the matching surface is still being prepared.
  function createViewIntent() {
    let pending = null;
    return {
      request(key) { pending = key; },
      cancel() { pending = null; },
      resolve(currentKey, ready) {
        if (pending === null) return false;
        if (pending !== currentKey) { pending = null; return false; }
        if (!ready) return false;
        pending = null; return true;
      },
    };
  }
  function sample(map, u, v) {
    const x = Math.max(0, Math.min(map.width - 1, u * (map.width - 1)));
    const y = Math.max(0, Math.min(map.height - 1, v * (map.height - 1)));
    const ix = Math.floor(x), iy = Math.floor(y), fx = x - ix, fy = y - iy;
    const at = (a, b) => map.data[(Math.min(b, map.height - 1) * map.width + Math.min(a, map.width - 1)) * 4] / 255;
    return (at(ix, iy) * (1 - fx) + at(ix + 1, iy) * fx) * (1 - fy) + (at(ix, iy + 1) * (1 - fx) + at(ix + 1, iy + 1) * fx) * fy;
  }
  function detailCrop(map) {
    const edge = Math.min(map.width, map.height) * .42;
    const w = edge / map.width, h = edge / map.height;
    let best = {x: (1 - w) / 2, y: (1 - h) / 2, w, h}, score = -1;
    // Favor visible local variation, including fine ridges. Blank fit margins
    // and broad scene gradients contribute very little.
    for (let cy = 0; cy <= 10; cy++) for (let cx = 0; cx <= 10; cx++) {
      const x = cx / 10 * (1 - w), y = cy / 10 * (1 - h);
      let detail = 0;
      for (let j = 0; j < 18; j++) for (let i = 0; i < 18; i++) {
        const u = x + (i + .5) / 18 * w, v = y + (j + .5) / 18 * h;
        const z = sample(map, u, v);
        detail += Math.abs(z - sample(map, u + 1 / map.width, v)) + Math.abs(z - sample(map, u, v + 1 / map.height));
      }
      // Stable central crop for flat images and ties.
      detail -= .00001 * ((cx - 5) ** 2 + (cy - 5) ** 2);
      if (detail > score) { score = detail; best = {x, y, w, h}; }
    }
    return best;
  }
  const projectCrops = new Map();
  function fixedCrop(map, key) {
    if (!key) return detailCrop(map);
    if (projectCrops.has(key)) return projectCrops.get(key);
    const storageKey = 'iswissq-surface-crop-v1-' + key;
    let crop;
    try { crop = JSON.parse(window.sessionStorage.getItem(storageKey)); } catch {}
    if (!crop || !['x', 'y', 'w', 'h'].every(name => Number.isFinite(crop[name])) || crop.x < 0 || crop.y < 0 || crop.w <= 0 || crop.h <= 0 || crop.x + crop.w > 1 || crop.y + crop.h > 1) crop = detailCrop(map);
    projectCrops.set(key, crop);
    try { window.sessionStorage.setItem(storageKey, JSON.stringify(crop)); } catch {}
    return crop;
  }
  function buildMesh(map, crop = detailCrop(map), segments = 192) {
    segments = Math.max(2, Math.min(240, Math.floor(segments)));
    const count = (segments + 1) ** 2, positions = new Float32Array(count * 3), normals = new Float32Array(count * 3), uv = new Float32Array(count * 2);
    let maxHeight = 0;
    const zAt = (u, v) => sample(map, crop.x + u * crop.w, crop.y + v * crop.h) * DEPTH;
    const delta = 1 / segments;
    for (let j = 0; j <= segments; j++) for (let i = 0; i <= segments; i++) {
      const k = j * (segments + 1) + i, u = i / segments, v = j / segments, z = zAt(u, v);
      positions.set([u * 2 - 1, 1 - v * 2, z], k * 3);
      uv.set([crop.x + u * crop.w, crop.y + v * crop.h], k * 2);
      const left = Math.max(0, u - delta), right = Math.min(1, u + delta), top = Math.max(0, v - delta), bottom = Math.min(1, v + delta);
      const nx = -(zAt(right, v) - zAt(left, v)) / ((right - left) * 2);
      const ny = (zAt(u, bottom) - zAt(u, top)) / ((bottom - top) * 2);
      const length = Math.hypot(nx, ny, 1);
      normals.set([nx / length, ny / length, 1 / length], k * 3);
      maxHeight = Math.max(maxHeight, z);
    }
    const indices = new Uint16Array(segments * segments * 6);
    let k = 0;
    for (let j = 0; j < segments; j++) for (let i = 0; i < segments; i++) {
      const a = j * (segments + 1) + i, b = a + segments + 1;
      indices.set([a, b, a + 1, a + 1, b, b + 1], k); k += 6;
    }
    return {positions, normals, uv, indices, crop, maxHeight};
  }
  const vertexSource = `
    attribute vec3 position; attribute vec3 normal; attribute vec2 uv;
    uniform float aspect; uniform float rotation; varying vec3 N; varying vec2 UV;
    void main(){
      float c=cos(rotation), s=sin(rotation); mat2 turn=mat2(c,s,-s,c); vec2 p=turn*position.xy;
      // Camera sits about 18 degrees above the surface for a grazing view.
      float y=p.y*.309 + (position.z-.006)*.951;
      float depth=-p.y*.951 + (position.z-.006)*.309;
      // Magnify the held detail to fill the frame at this low viewing angle.
      // The patch edges can extend beyond the window, like a macro close-up.
      float scale=max(aspect/1.05,2.65);
      float perspective=1.0-depth*.10;
      gl_Position=vec4(p.x*scale/aspect,y*scale,-depth*.25,perspective);
      N=vec3(turn*normal.xy,normal.z); UV=uv;
    }`;
  const fragmentSource = `
    precision mediump float;
    uniform sampler2D artwork; varying vec3 N; varying vec2 UV;
    void main(){
      vec3 n=normalize(N), light=normalize(vec3(-.12,.97,.22));
      vec3 eye=normalize(vec3(0.,-.951,.309));
      float diffuse=max(dot(n,light),0.);
      float reflection=max(dot(n,normalize(light+eye)),0.);
      float specular=pow(reflection,100.)*.42 + pow(reflection,14.)*.03;
      vec3 color=texture2D(artwork,UV).rgb;
      gl_FragColor=vec4(color*(.82+diffuse*.66)+vec3(specular),1.);
    }`;
  function loadImage(url, signal) {
    return new Promise((resolve, reject) => {
      const image = new Image();
      const finish = (error) => { signal.removeEventListener('abort', abort); image.onload = image.onerror = null; error ? reject(error) : resolve(image); };
      const abort = () => { image.src = ''; finish(new Error('Preview closed')); };
      image.onload = () => finish(); image.onerror = () => finish(new Error('Preview image unavailable'));
      signal.addEventListener('abort', abort, {once: true}); image.src = url;
    });
  }
  function shader(gl, kind, source) {
    const value = gl.createShader(kind); gl.shaderSource(value, source); gl.compileShader(value);
    if (!gl.getShaderParameter(value, gl.COMPILE_STATUS)) { gl.deleteShader(value); throw new Error('3D shader unavailable'); }
    return value;
  }
  const sessions = new Map(), contexts = new Map();
  let rotationPreference = true;
  function dispose(canvas, releaseContext = false) {
    const session = sessions.get(canvas);
    if (session) {
      sessions.delete(canvas); session.abort.abort(); session.observer?.disconnect();
      session.stopMotion?.();
      canvas.removeEventListener('webglcontextlost', session.lost);
      const gl = session.gl;
      if (gl) {
        for (const buffer of session.buffers) gl.deleteBuffer(buffer);
        if (session.texture) gl.deleteTexture(session.texture);
        if (session.program) gl.deleteProgram(session.program);
        gl.useProgram(null); gl.bindBuffer(gl.ARRAY_BUFFER, null); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, null); gl.bindTexture(gl.TEXTURE_2D, null);
      }
    }
    if (releaseContext) { contexts.get(canvas)?.getExtension('WEBGL_lose_context')?.loseContext(); contexts.delete(canvas); }
  }
  function clear(root = document) {
    for (const canvas of new Set([...sessions.keys(), ...contexts.keys()])) if (!canvas.isConnected || root === document || root.contains(canvas)) {
      dispose(canvas, true);
      // A retained view needs a fresh canvas after its old GPU context is released.
      if (canvas.isConnected) { const fresh = canvas.cloneNode(false); delete fresh.dataset.source; delete fresh.dataset.status; canvas.replaceWith(fresh); }
    }
  }
  function mount(canvas, {color, height, fallback, note, context, motionButton, cropKey}) {
    const key = color + '|' + height;
    if (sessions.get(canvas)?.key === key) { fallback.hidden = canvas.dataset.status === 'ready'; return; }
    if (canvas.dataset.source === key && canvas.dataset.status === 'unavailable') return;
    dispose(canvas);
    canvas.dataset.source = key;
    const session = {key, abort: new AbortController(), buffers: []}; sessions.set(canvas, session);
    canvas.hidden = true; fallback.hidden = false; context.hidden = true;
    canvas.dataset.status = 'loading'; note.textContent = 'Loading 3D close-up…'; note.hidden = false;
    const unavailable = () => {
      if (sessions.get(canvas) !== session) return;
      dispose(canvas); canvas.dataset.status = 'unavailable'; canvas.hidden = true; fallback.hidden = false; context.hidden = true;
      note.textContent = '3D unavailable on this device · shaded preview';
      if (motionButton) motionButton.hidden = true;
    };
    session.lost = event => { event.preventDefault(); unavailable(); };
    canvas.addEventListener('webglcontextlost', session.lost);
    Promise.all([loadImage(color, session.abort.signal), loadImage(height, session.abort.signal)]).then(([art, relief]) => {
      if (session.abort.signal.aborted || !canvas.isConnected) return;
      const image = document.createElement('canvas'), scale = Math.min(1, 768 / Math.max(relief.naturalWidth, relief.naturalHeight));
      image.width = Math.max(2, Math.round(relief.naturalWidth * scale)); image.height = Math.max(2, Math.round(relief.naturalHeight * scale));
      const ctx = image.getContext('2d', {willReadFrequently: true});
      // Pick the detail from the artwork once, then hold it across every build
      // strength, brush texture, workflow step for this project.
      ctx.drawImage(art, 0, 0, image.width, image.height);
      const crop = fixedCrop(ctx.getImageData(0, 0, image.width, image.height), cropKey);
      ctx.drawImage(relief, 0, 0, image.width, image.height);
      const mesh = buildMesh(ctx.getImageData(0, 0, image.width, image.height), crop);
      const gl = canvas.getContext('webgl', {alpha: false, antialias: true, depth: true, powerPreference: 'low-power'});
      if (!gl) throw new Error('WebGL unavailable'); session.gl = gl; contexts.set(canvas, gl);
      const program = gl.createProgram(); session.program = program;
      const shaders = [];
      try {
        shaders.push(shader(gl, gl.VERTEX_SHADER, vertexSource)); shaders.push(shader(gl, gl.FRAGMENT_SHADER, fragmentSource));
        for (const value of shaders) gl.attachShader(program, value);
        gl.linkProgram(program);
        if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error('3D shader link unavailable');
      } finally { for (const value of shaders) gl.deleteShader(value); }
      gl.useProgram(program);
      for (const [name, data, size] of [['position', mesh.positions, 3], ['normal', mesh.normals, 3], ['uv', mesh.uv, 2]]) {
        const buffer = gl.createBuffer(); session.buffers.push(buffer); gl.bindBuffer(gl.ARRAY_BUFFER, buffer); gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
        const location = gl.getAttribLocation(program, name); gl.enableVertexAttribArray(location); gl.vertexAttribPointer(location, size, gl.FLOAT, false, 0, 0);
      }
      const indices = gl.createBuffer(); session.buffers.push(indices); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, indices); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, mesh.indices, gl.STATIC_DRAW);
      const texture = gl.createTexture(); session.texture = texture; gl.bindTexture(gl.TEXTURE_2D, texture);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, art);
      gl.uniform1i(gl.getUniformLocation(program, 'artwork'), 0); gl.enable(gl.DEPTH_TEST);
      const aspect = gl.getUniformLocation(program, 'aspect'), rotation = gl.getUniformLocation(program, 'rotation');
      let angle = .22;
      const draw = () => {
        const bounds = canvas.parentElement.getBoundingClientRect(); if (!bounds.width || !bounds.height) return;
        const ratio = Math.min(window.devicePixelRatio || 1, 2);
        const width = Math.round(bounds.width * ratio), height = Math.round(bounds.height * ratio);
        if (canvas.width !== width || canvas.height !== height) { canvas.width = width; canvas.height = height; }
        gl.viewport(0, 0, canvas.width, canvas.height); gl.uniform1f(aspect, bounds.width / bounds.height);
        gl.uniform1f(rotation, angle);
        gl.clearColor(.065, .07, .08, 1); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT); gl.drawElements(gl.TRIANGLES, mesh.indices.length, gl.UNSIGNED_SHORT, 0);
      };
      canvas.hidden = false; fallback.hidden = true; canvas.dataset.status = 'ready'; draw();
      session.observer = new ResizeObserver(draw); session.observer.observe(canvas.parentElement);
      note.textContent = mesh.maxHeight > .0001 ? '3D close-up · illustrative depth' : '3D close-up · no relief in this area';
      if (motionButton) {
        const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)');
        let frame = null, previous = 0, elapsed = 0, visible = true;
        const wantsMotion = () => rotationPreference;
        const running = () => {
          const dialog = document.querySelector('dialog[open]');
          return wantsMotion() && visible && document.visibilityState !== 'hidden' && (!dialog || dialog.contains(canvas));
        };
        const animate = time => {
          frame = null;
          if (!running() || session.abort.signal.aborted) { previous = 0; return; }
          if (!previous || time - previous >= 1000 / 24) {
            elapsed += previous ? Math.min(time - previous, 100) : 0; previous = time;
            // A slow, limited turn keeps the artwork upright and recognizable.
            const period = reduced?.matches ? 18000 : 14000, swing = reduced?.matches ? .12 : .18;
            angle = .22 + Math.sin(elapsed / period * Math.PI * 2) * swing; draw();
          }
          frame = window.requestAnimationFrame(animate);
        };
        const updateMotion = () => {
          motionButton.hidden = false; motionButton.textContent = wantsMotion() ? 'Pause rotation' : 'Rotate preview';
          motionButton.dataset.motion = wantsMotion() ? 'running' : 'paused';
          if (running()) { if (frame === null) frame = window.requestAnimationFrame(animate); }
          else { if (frame !== null) window.cancelAnimationFrame(frame); frame = null; previous = 0; }
        };
        const toggleMotion = () => { rotationPreference = !wantsMotion(); for (const active of sessions.values()) active.updateMotion?.(); };
        motionButton.addEventListener('click', toggleMotion);
        document.addEventListener('visibilitychange', updateMotion); reduced?.addEventListener('change', updateMotion);
        document.addEventListener('close', updateMotion, true);
        const visibility = typeof IntersectionObserver === 'undefined' ? null : new IntersectionObserver(entries => { visible = entries[0].isIntersecting; updateMotion(); });
        visibility?.observe(canvas);
        session.updateMotion = updateMotion;
        session.stopMotion = () => {
          if (frame !== null) window.cancelAnimationFrame(frame); visibility?.disconnect();
          motionButton.removeEventListener('click', toggleMotion); motionButton.hidden = true;
          document.removeEventListener('visibilitychange', updateMotion); reduced?.removeEventListener('change', updateMotion);
          document.removeEventListener('close', updateMotion, true);
        };
        updateMotion();
      }
      // Small context map shows which part of the artwork is magnified.
      context.querySelector('img').src = color;
      context.style.aspectRatio = art.naturalWidth + ' / ' + art.naturalHeight;
      const box = context.querySelector('span');
      Object.assign(box.style, {left: mesh.crop.x * 100 + '%', top: mesh.crop.y * 100 + '%', width: mesh.crop.w * 100 + '%', height: mesh.crop.h * 100 + '%'});
      context.hidden = false;
    }).catch(() => { if (!session.abort.signal.aborted) unavailable(); });
  }
  const api = {mount, dispose, clear, sample, detailCrop, fixedCrop, buildMesh, createViewIntent, DEPTH};
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else window.iSwissQSurface = api;
})();
