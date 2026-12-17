// Wind on a still: grass / vine / tree sway and leaf dapple on the sunlit sill, in one small WebGL canvas.
// Inputs (from build.py --aov-loops): plate (beauty), mask (<out>_loops.png: R sway, G class/8, B depth; per layout),
// meta (<out>_loops.json: hfov, w, h), sun (<out>_sun.png: sun visibility x cos, any size of the same aspect; per lighting key).
// Displacement <= maxPx, <= tipPx for tall near tips (at 2880 wide). Throttled; stops when hidden or paused by the host.
const VS = `attribute vec2 p; varying vec2 v; void main(){ v = p * 0.5 + 0.5; gl_Position = vec4(p, 0., 1.); }`;
const FS = `precision highp float;
uniform sampler2D plate, plate2, mask, sun, sun2; uniform vec4 box; uniform vec2 size, wind;
uniform float t, fade, maxpx, tippx, focal, speed, dapple; varying vec2 v;
float h(vec2 q){ return fract(sin(dot(q, vec2(127.1, 311.7))) * 43758.5453); }
float n(vec2 q){ vec2 i = floor(q), f = fract(q); f = f * f * (3. - 2. * f);
  return mix(mix(h(i), h(i + vec2(1, 0)), f.x), mix(h(i + vec2(0, 1)), h(i + vec2(1, 1)), f.x), f.y); }
float n1(float x){ return n(vec2(x, 0.37)); }
vec3 col(vec2 uv){ return mix(texture2D(plate, uv).rgb, texture2D(plate2, uv).rgb, fade); }
float calm(){ return 0.2 + 0.8 * smoothstep(0.3, 0.7, n1(t / 19.)); }   // whole-field lulls every ~20-40 s
bool sill(vec2 uv){ return abs(texture2D(mask, uv).g - 0.625) < 0.02; }
void main(){
  vec2 px = box.xy + vec2(v.x, 1. - v.y) * box.zw;              // plate pixel, top-left origin
  vec2 uv = px / size;
  vec3 m = texture2D(mask, uv).rgb;
  if (m.g > 0.8) { gl_FragColor = vec4(col(uv), 1.); return; }  // sky: clouds are their own layer
  if (abs(m.g - 0.625) < 0.02) {                                // sill: leaf shadow over the sunlit part
    vec2 e = 3. / size;                                         // AA edges between sky and frame also read as 5/8: need solid sill
    float s = mix(texture2D(sun, uv).r, texture2D(sun2, uv).r, fade);
    if (!(sill(uv + vec2(e.x, 0.)) && sill(uv - vec2(e.x, 0.)) && sill(uv + vec2(0., e.y)) && sill(uv - vec2(0., e.y)))) s = 0.;
    float g = (n1(t * speed / 7.) - 0.4) * calm();              // the casting leaves swing with the same gusts
    vec2 q = mat2(0.8, -0.6, 0.6, 0.8) * px / 24. + vec2(g * 0.6, 0.3 * g) + 0.06 * vec2(sin(t * 1.3), cos(t * 0.9));
    float leaf = smoothstep(0.56, 0.8, n(q) * 0.55 + n(mat2(0.6, 0.8, -0.8, 0.6) * q * 2.3 + 5.) * 0.3 + n(q * 5.1 + 9.) * 0.15);   // sparse, soft-edged
    gl_FragColor = vec4(col(uv) * (1. - dapple * s * leaf), 1.);
    return;
  }
  // low-pass the inputs of the displacement field (3x3 taps, 3 px apart): neighbouring blades and the ground
  // between them get nearly the same weight, depth and gust, so they move together instead of sparkling
  float ws = 0., bs = 0., bn = 0.;
  for (int j = -1; j <= 1; j++) for (int i = -1; i <= 1; i++) {
    vec3 k = texture2D(mask, uv + vec2(float(i), float(j)) * 3. / size).rgb;
    ws += k.r; if (k.r > 0.02) { bs += k.b; bn += 1.; }
  }
  float wt = min(1., ws / 9. * 1.4);
  if (wt < 0.004) { gl_FragColor = vec4(col(uv), 1.); return; }
  float dist = exp2((bn > 0. ? bs / bn : m.b) * 11.) - 1.;      // metres along the view ray (mean over the swaying taps)
  vec2 gp = vec2((px.x - size.x * .5) / focal, 1.) * dist;     // ground plane (camera frame): lateral, forward
  vec2 q = gp - wind * speed * (t - 0.6 * wt);                  // gust field advected downwind (m); tips lag the base
  float gust = n(q / 7.) * 0.7 + n(q / 2.5 + 17.) * 0.3;
  float flutter = 0.05 * sin(t * 4.1 + 6.28 * n(px / 40.));   // small, spatially smooth
  float bend = clamp((gust - 0.32) * 3.4 * calm() + flutter, -1., 1.);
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

// bbox of swaying pixels plus solid (3 px eroded) sill pixels, padded
function region(id) {
  const d = id.data, W = id.width, H = id.height;
  const sill = (i) => i >= 0 && i < W * H && Math.abs(d[i * 4 + 1] - 159) < 6;
  let x0 = W, y0 = H, x1 = -1, y1 = -1, nSill = 0;
  for (let i = 0; i < W * H; i++) {
    const sw = d[i * 4] > 2 && d[i * 4 + 1] < 200;
    const sl = sill(i) && sill(i - 3) && sill(i + 3) && sill(i - 3 * W) && sill(i + 3 * W);
    if (!sw && !sl) continue;
    nSill += sl;
    const x = i % W, y = (i / W) | 0;
    x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
  }
  if (x1 < 0) throw new Error('loops: mask has nothing to animate');
  const p = 6;
  x0 = Math.max(0, x0 - p); y0 = Math.max(0, y0 - p);
  return { box: [x0, y0, Math.min(W, x1 + p + 1) - x0, Math.min(H, y1 + p + 1) - y0], nSill };
}

function tex(gl, img, unit) {
  const t = gl.createTexture(); gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, t);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, img);
  for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR],
    [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
  return t;
}

function checkAspect(img, W, H, what) {   // plates and sun masks are sampled by uv: any size of the mask's aspect
  if (Math.abs(img.width / img.height - W / H) > 0.01) throw new Error(`loops: ${what} aspect differs from the mask`);
}

// host: positioned element showing the plate scaled to its width (the canvas is placed over it in %).
// key = { plate, sun } (per lighting key), mask + meta (per layout; they set the pixel grid W x H).
// ownTimer: false -> no timer of its own; the host calls draw(seconds) from its loop (and owns pausing).
export function startLoops(host, key, mask, meta, { fps = 24, maxPx2880 = 2, tipPx2880 = 3.5, wind = [1, -0.35], speed = 2, dapple = 0.25, ownTimer = true } = {}) {
  const { plate, sun } = key, W = mask.width, H = mask.height;
  if (meta.w !== W || meta.h !== H) throw new Error('loops: mask/meta size mismatch');
  checkAspect(plate, W, H, 'plate'); checkAspect(sun, W, H, 'sun mask');
  if (!(maxPx2880 > 0 && maxPx2880 <= tipPx2880 && tipPx2880 <= 4)) throw new Error('loops: bounds are maxPx <= tipPx <= 4 px at 2880');
  if (!(speed >= 1 && speed <= 3 && meta.hfov > 20 && meta.hfov < 150)) throw new Error('loops: wind 1-3 m/s, sane hfov');
  if (!(dapple >= 0 && dapple <= 0.6)) throw new Error('loops: dapple strength 0..0.6');
  const { box, nSill } = region(pixels(mask));
  const cv = Object.assign(document.createElement('canvas'), { width: box[2], height: box[3] });
  Object.assign(cv.style, { position: 'absolute', pointerEvents: 'none', left: box[0] * 100 / W + '%', top: box[1] * 100 / H + '%',
    width: box[2] * 100 / W + '%', height: box[3] * 100 / H + '%' });
  host.appendChild(cv);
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
  // units: 0 plate A, 1 plate B, 2 mask, 3 sun A, 4 sun B. A is current, B the incoming key during a crossfade.
  const T = { plate: [tex(gl, plate, 0), tex(gl, plate, 1)], sun: [tex(gl, sun, 3), tex(gl, sun, 4)] };
  tex(gl, mask, 2);
  gl.uniform1i(U('plate'), 0); gl.uniform1i(U('plate2'), 1); gl.uniform1i(U('mask'), 2); gl.uniform1i(U('sun'), 3); gl.uniform1i(U('sun2'), 4);
  gl.uniform4f(U('box'), ...box); gl.uniform2f(U('size'), W, H);
  const wl = Math.hypot(...wind); gl.uniform2f(U('wind'), wind[0] / wl, wind[1] / wl); gl.uniform1f(U('speed'), speed);
  gl.uniform1f(U('maxpx'), maxPx2880 * W / 2880); gl.uniform1f(U('tippx'), tipPx2880 * W / 2880);
  gl.uniform1f(U('focal'), W / 2 / Math.tan(meta.hfov * Math.PI / 360));
  gl.uniform1f(U('dapple'), nSill ? dapple : 0);
  const bind = () => { for (const [k, u] of [['plate', 0], ['sun', 3]]) for (const j of [0, 1]) { gl.activeTexture(gl.TEXTURE0 + u + j); gl.bindTexture(gl.TEXTURE_2D, T[k][j]); } };

  let fade = 0, fadeT0 = 0, fadeDur = 0, fadeDone = null;
  const draw = (t) => {
    if (fadeDur) {
      fade = Math.min(1, (t - fadeT0) / fadeDur);
      if (fade >= 1) { T.plate.reverse(); T.sun.reverse(); bind(); fade = 0; fadeDur = 0; fadeDone(); }   // incoming key becomes A
    }
    gl.uniform1f(U('fade'), fade * fade * (3 - 2 * fade)); gl.uniform1f(U('t'), t); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);   // smoothstep ~ CSS ease-in-out
  };

  // Run only when the page is visible and the host has not paused us. The Mac app (scene-macapp) calls
  // window.__setPaused(bool) on occlusion, display sleep and screen lock; chain onto it.
  let timer = 0, hostPaused = false, stopped = false, clock = () => performance.now() / 1000;
  const tick = () => { draw(clock()); timer = setTimeout(() => requestAnimationFrame(tick), 1000 / fps); };
  const update = () => { clearTimeout(timer); timer = 0; if (ownTimer && !stopped && !hostPaused && !document.hidden) tick(); };
  document.addEventListener('visibilitychange', update);
  const prevPaused = window.__setPaused;
  window.__setPaused = (p) => { if (prevPaused) prevPaused(p); hostPaused = !!p; update(); };
  update();
  return {
    box, draw, canvas: cv, sillPixels: nSill,
    get running() { return timer !== 0; },
    setPaused(p) { hostPaused = !!p; update(); },
    // crossfade to the next lighting key over `s` seconds; the host fades its base <img> alongside
    setKey(next, s, now = clock()) {
      checkAspect(next.plate, W, H, 'plate'); checkAspect(next.sun, W, H, 'sun mask');
      if (fadeDur) throw new Error('loops: crossfade already running');
      if (!(s > 0)) throw new Error('loops: crossfade needs a duration');
      for (const [k, u] of [['plate', 1], ['sun', 4]]) {
        gl.activeTexture(gl.TEXTURE0 + u); gl.bindTexture(gl.TEXTURE_2D, T[k][1]);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, next[k]);
      }
      fadeT0 = now; fadeDur = s;
      return new Promise((ok) => { fadeDone = ok; });
    },
    stop() {
      stopped = true; update(); document.removeEventListener('visibilitychange', update);
      window.__setPaused = prevPaused; cv.remove();
    },
  };
}
