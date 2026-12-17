// Wind on a still: grass / vine / tree sway in one small WebGL canvas over the window, plus a CSS
// leaf-dapple on the sill. Inputs: plate (beauty), mask (<out>_loops.png: R sway, G class/8, B depth),
// meta (<out>_loops.json: hfov, w, h). Displacement <= maxPx (tipPx for tall foreground tips) at 2880 wide.
const VS = `attribute vec2 p; varying vec2 v; void main(){ v = p * 0.5 + 0.5; gl_Position = vec4(p, 0., 1.); }`;
const FS = `precision highp float;
uniform sampler2D plate, plate2, mask; uniform vec4 box; uniform vec2 size, wind; uniform float t, fade, maxpx, tippx, focal, speed; varying vec2 v;
float h(vec2 q){ return fract(sin(dot(q, vec2(127.1, 311.7))) * 43758.5453); }
float n(vec2 q){ vec2 i = floor(q), f = fract(q); f = f * f * (3. - 2. * f);
  return mix(mix(h(i), h(i + vec2(1, 0)), f.x), mix(h(i + vec2(0, 1)), h(i + vec2(1, 1)), f.x), f.y); }
float n1(float x){ return n(vec2(x, 0.37)); }
vec3 col(vec2 uv){ return mix(texture2D(plate, uv).rgb, texture2D(plate2, uv).rgb, fade); }
void main(){
  vec2 px = box.xy + vec2(v.x, 1. - v.y) * box.zw;              // plate pixel, top-left origin
  vec2 uv = px / size;
  vec3 m = texture2D(mask, uv).rgb;
  if (m.g > 0.8) { gl_FragColor = vec4(col(uv), 1.); return; }  // sky: clouds are their own layer
  vec2 d = vec2(2., 0.) / size;                                 // widen the weight so blade edges move over the ground
  float wt = max(m.r, max(max(texture2D(mask, uv - d).r, texture2D(mask, uv + d).r), 0.7 * texture2D(mask, uv + d.yx * 1.5).r));
  float dist = exp2(m.b * 11.) - 1.;                            // metres along the view ray
  vec2 g = vec2((px.x - size.x * .5) / focal, 1.) * dist;      // ground plane (camera frame): lateral, forward
  float tl = t - 0.6 * wt;                                      // tips lag the base
  vec2 q = g - wind * speed * tl;                               // gust field advected downwind (m)
  float gust = n(q / 7.) * 0.65 + n(q / 2.5 + 17.) * 0.35;
  float calm = 0.2 + 0.8 * smoothstep(0.3, 0.7, n1(t / 19.));  // whole-field lulls every ~20-40 s
  float flutter = 0.12 * sin(t * 6.3 + px.x * 0.35 + 6.28 * n(px / 6.));
  float bend = clamp((gust - 0.32) * 3.2 * calm + flutter, -1., 1.);
  vec2 dir = vec2(bend * sign(wind.x + 1e-4), 0.25 * abs(bend));   // sideways, tips dip a little
  dir /= max(1., length(dir));
  float tip = smoothstep(0.55, 0.95, wt) * (1. - smoothstep(12., 25., dist));   // tall grass in the near meadow (11-33 m here)
  vec2 off = dir * mix(maxpx, tippx, tip) * pow(wt, 0.7);       // |off| <= tippx
  vec2 suv = (px - off) / size;
  vec3 ms = texture2D(mask, suv).rgb;
  bool ok = ms.r > 0.02 || ms.b > m.b - 0.02;                   // static and in front (mullion, post): never pull it
  gl_FragColor = vec4(col(ok ? suv : uv), 1.);
}`;

function pixels(img) {
  const c = Object.assign(document.createElement('canvas'), { width: img.width, height: img.height });
  const g = c.getContext('2d', { willReadFrequently: true }); g.drawImage(img, 0, 0);
  return g.getImageData(0, 0, c.width, c.height);
}

function bbox(id, test, pad) {   // bounding box of pixels passing test(r, g, b)
  const d = id.data, W = id.width;
  let x0 = 1e9, y0 = 1e9, x1 = -1, y1 = -1;
  for (let i = 0; i < d.length; i += 4) if (test(d[i], d[i + 1], d[i + 2])) {
    const x = (i >> 2) % W, y = ((i >> 2) / W) | 0;
    x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
  }
  if (x1 < 0) throw new Error('loops: empty mask region');
  x0 = Math.max(0, x0 - pad); y0 = Math.max(0, y0 - pad);
  return [x0, y0, Math.min(W, x1 + pad + 1) - x0, Math.min(id.height, y1 + pad + 1) - y0];
}

const place = (el, b, W, H) => Object.assign(el.style, { position: 'absolute', pointerEvents: 'none',
  left: b[0] * 100 / W + '%', top: b[1] * 100 / H + '%', width: b[2] * 100 / W + '%', height: b[3] * 100 / H + '%' });

function tex(gl, img, unit) {
  const t = gl.createTexture(); gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, t);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, img);
  for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR],
    [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
  return t;
}

// host: positioned element showing the plate scaled to its width. Returns { draw(t), setPlate(img, s), stop(), ... }.
export function startLoops(host, plate, mask, meta, { fps = 24, maxPx2880 = 2, tipPx2880 = 3.5, wind = [1, -0.35], speed = 2 } = {}) {
  const W = plate.width, H = plate.height;
  if (mask.width !== W || mask.height !== H || meta.w !== W || meta.h !== H) throw new Error('loops: plate/mask/meta size mismatch');
  if (!(maxPx2880 > 0 && maxPx2880 <= tipPx2880 && tipPx2880 <= 4)) throw new Error('loops: bounds are maxPx <= tipPx <= 4 px at 2880');
  if (!(speed >= 1 && speed <= 3 && meta.hfov > 20 && meta.hfov < 150)) throw new Error('loops: wind 1-3 m/s, sane hfov');
  const mid = pixels(mask), box = bbox(mid, (r) => r > 2, 6);
  const cv = Object.assign(document.createElement('canvas'), { width: box[2], height: box[3] });
  place(cv, box, W, H); host.appendChild(cv);
  const gl = cv.getContext('webgl', { alpha: false, antialias: false, powerPreference: 'low-power' });
  if (!gl) throw new Error('loops: no WebGL');
  const pr = gl.createProgram();
  for (const [ty, src] of [[gl.VERTEX_SHADER, VS], [gl.FRAGMENT_SHADER, FS]]) {
    const sh = gl.createShader(ty); gl.shaderSource(sh, src); gl.compileShader(sh);
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(sh));
    gl.attachShader(pr, sh);
  }
  gl.linkProgram(pr); if (!gl.getProgramParameter(pr, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(pr));
  gl.useProgram(pr);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
  const U = (k) => gl.getUniformLocation(pr, k);
  let texA = tex(gl, plate, 0), texB = tex(gl, plate, 1); tex(gl, mask, 2);
  gl.uniform1i(U('plate'), 0); gl.uniform1i(U('plate2'), 1); gl.uniform1i(U('mask'), 2);
  gl.uniform4f(U('box'), ...box); gl.uniform2f(U('size'), W, H);
  const wl = Math.hypot(...wind); gl.uniform2f(U('wind'), wind[0] / wl, wind[1] / wl); gl.uniform1f(U('speed'), speed);
  gl.uniform1f(U('maxpx'), maxPx2880 * W / 2880); gl.uniform1f(U('tippx'), tipPx2880 * W / 2880);
  gl.uniform1f(U('focal'), W / 2 / Math.tan(meta.hfov * Math.PI / 360));
  let fade = 0, fadeT0 = 0, fadeDur = 0, fadeDone = null;
  const draw = (t) => {
    if (fadeDur) {
      fade = Math.min(1, (t - fadeT0) / fadeDur);
      if (fade >= 1) {   // incoming plate becomes A
        [texA, texB] = [texB, texA];
        gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, texA);
        gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, texB);
        fade = 0; fadeDur = 0; fadeDone();
      }
    }
    gl.uniform1f(U('fade'), fade); gl.uniform1f(U('t'), t); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
  };
  const dapple = sillDapple(host, plate, mid, W, H);

  let timer = 0, clock = () => performance.now() / 1000;
  const tick = () => { draw(clock()); timer = setTimeout(() => requestAnimationFrame(tick), 1000 / fps); };
  const vis = () => { clearTimeout(timer); timer = 0; if (!document.hidden) tick(); };
  document.addEventListener('visibilitychange', vis);
  vis();
  return {
    box, draw, canvas: cv, dapple,
    pause() { clearTimeout(timer); timer = 0; document.removeEventListener('visibilitychange', vis); },
    // crossfade the canvas to the next minute's plate over `s` seconds (the host fades its <img> alongside)
    setPlate(img, s, now = clock()) {
      if (img.width !== W || img.height !== H) throw new Error('loops: new plate size mismatch');
      if (fadeDur) throw new Error('loops: crossfade already running');
      gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, texB);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, img);
      fadeT0 = now; fadeDur = s;
      return new Promise((ok) => { fadeDone = ok; });
    },
    stop() { this.pause(); cv.remove(); dapple.remove(); },
  };
}

// Leaf shadow on the sunlit part of the sill board (class 5). Pure CSS: a masked box with two drifting
// dapple layers, multiplied over the plate. Transform-only keyframes, so the compositor can animate it.
function sillDapple(host, plate, mid, W, H) {
  const W_ = W, G = (i) => Math.abs(mid.data[i * 4 + 1] - 159) < 6;   // G = 5/8 * 255
  const solid = new Uint8Array(W * H);   // eroded 3 px: AA edges between sky (7/8) and frame (0) also pass through 5/8
  for (let y = 3; y < H - 3; y++) for (let x = 3; x < W - 3; x++) {
    const i = y * W_ + x;
    solid[i] = G(i) && G(i - 3) && G(i + 3) && G(i - 3 * W_) && G(i + 3 * W_) ? 1 : 0;
  }
  const isSillAt = (i) => solid[i] === 1;
  let bx0 = W, by0 = H, bx1 = -1, by1 = -1;
  for (let i = 0; i < solid.length; i++) if (solid[i]) { const x = i % W, y = (i / W) | 0; bx0 = Math.min(bx0, x); bx1 = Math.max(bx1, x); by0 = Math.min(by0, y); by1 = Math.max(by1, y); }
  if (bx1 < 0) throw new Error('loops: no sill pixels (class 5) in mask');
  const box = [bx0, by0, bx1 - bx0 + 1, by1 - by0 + 1];
  const pl = pixels(plate), [x0, y0, w, h] = box;
  const mk = Object.assign(document.createElement('canvas'), { width: w, height: h }), mg = mk.getContext('2d');
  const md = mg.createImageData(w, h);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {   // alpha = sill AND sunlit
    const i = ((y0 + y) * W + x0 + x) * 4, o = (y * w + x) * 4;
    const luma = 0.2 * pl.data[i] + 0.7 * pl.data[i + 1] + 0.1 * pl.data[i + 2];
    md.data[o + 3] = isSillAt(i >> 2) ? Math.max(0, Math.min(255, (luma - 150) * 4)) : 0;
  }
  mg.putImageData(md, 0, 0);
  const T = 256, dc = Object.assign(document.createElement('canvas'), { width: T, height: T }), dg = dc.getContext('2d');
  dg.fillStyle = '#fff'; dg.fillRect(0, 0, T, T); dg.filter = 'blur(7px)'; dg.fillStyle = '#6d6455';
  let s = 7; const rnd = () => ((s = (s * 16807) % 2147483647) / 2147483647);
  for (let k = 0; k < 26; k++) {   // leaf blobs, drawn 9x so the tile wraps
    const x = rnd() * T, y = rnd() * T, rx = 10 + rnd() * 22, ry = 5 + rnd() * 10, a = rnd() * 3.14;
    for (const dx of [-T, 0, T]) for (const dy of [-T, 0, T]) { dg.beginPath(); dg.ellipse(x + dx, y + dy, rx, ry, a, 0, 6.283); dg.fill(); }
  }
  const el = document.createElement('div'); place(el, box, W, H); host.appendChild(el);
  const mURL = `url(${mk.toDataURL()})`;
  Object.assign(el.style, { overflow: 'hidden', mixBlendMode: 'multiply', opacity: '0.35',
    maskImage: mURL, webkitMaskImage: mURL, maskSize: '100% 100%', webkitMaskSize: '100% 100%' });
  const cssPerPx = el.getBoundingClientRect().width / w, url = `url(${dc.toDataURL()})`;
  for (const [sz, dur, amp, delay] of [[1, 5.3, 9, 0], [0.6, 3.1, 5, -1.7]]) {   // amp in plate px
    const lay = document.createElement('div'), a = amp * cssPerPx;
    Object.assign(lay.style, { position: 'absolute', left: '-20%', top: '-40%', width: '140%', height: '180%', backgroundImage: url,
      backgroundSize: `${T * sz * cssPerPx}px`, opacity: sz < 1 ? '0.6' : '1' });
    lay.animate([   // irregular sway: leaves swing on gusts, settle in lulls
      { transform: 'translate(0,0)' }, { transform: `translate(${a}px,${a * 0.3}px)`, offset: 0.18 },
      { transform: `translate(${a * 0.4}px,0)`, offset: 0.35 }, { transform: `translate(${a * 0.5}px,${a * 0.2}px)`, offset: 0.62 },
      { transform: 'translate(0,0)' }], { duration: dur * 1000, iterations: Infinity, easing: 'ease-in-out', delay: delay * 1000 });
    el.appendChild(lay);
  }
  return el;
}
