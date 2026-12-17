// Grass / vine sway on a still: one small WebGL canvas over the window region only.
// plate = beauty still, mask = <out>_loops.png from build.py --aov-loops (R sway, G class/8, B depth).
// Displacement <= MAX_PX at 2880 wide, scaled to the plate width. Throttled; stops when hidden.
const MAX_PX_2880 = 2.0;

const VS = `attribute vec2 p; varying vec2 v; void main(){ v = p * 0.5 + 0.5; gl_Position = vec4(p, 0., 1.); }`;
const FS = `precision mediump float;
uniform sampler2D plate, mask; uniform vec4 box; uniform vec2 size; uniform float t, maxpx; varying vec2 v;
float h(vec2 q){ return fract(sin(dot(q, vec2(127.1, 311.7))) * 43758.5453); }
float n(vec2 q){ vec2 i = floor(q), f = fract(q); f = f * f * (3. - 2. * f);
  return mix(mix(h(i), h(i + vec2(1, 0)), f.x), mix(h(i + vec2(0, 1)), h(i + vec2(1, 1)), f.x), f.y); }
void main(){
  vec2 px = box.xy + vec2(v.x, 1. - v.y) * box.zw;              // plate pixel (top-left origin)
  vec2 uv = px / size;
  vec3 m = texture2D(mask, uv).rgb;
  if (m.g > 0.8) { gl_FragColor = texture2D(plate, uv); return; }   // sky: clouds are a separate layer
  vec2 d = vec2(2., 0.) / size;                                // widen the weight so grass edges move over the ground too
  float wt = max(m.r, max(max(texture2D(mask, uv - d).r, texture2D(mask, uv + d).r), 0.7 * texture2D(mask, uv + d.yx * 1.5).r));
  vec2 w = px / size.x * vec2(6., 9.);                         // gusts: noise scrolling with the wind
  float gust = n(w - vec2(t * 0.35, 0.)) * 0.7 + n(w * 2.3 - vec2(t * 0.8, t * 0.1)) * 0.3;
  float sway = sin(t * 2.1 + px.x * 0.013 + 6.28 * n(w * 4.)) * 0.35 + (gust - 0.35) * 1.3;
  vec2 dir = vec2(clamp(sway, -1., 1.), 0.15 * sin(t * 3.3 + px.y * 0.02));
  vec2 off = dir / max(1., length(dir)) * maxpx * wt;            // |off| <= maxpx
  vec2 suv = (px - off) / size;
  vec3 ms = texture2D(mask, suv).rgb;
  bool ok = ms.r > 0.02 || ms.b > m.b - 0.02;                  // static and in front (mullion, post): never pull it
  gl_FragColor = texture2D(plate, ok ? suv : uv);
}`;

function bbox(mask) {   // bounding box of sway > 0, padded; assert there is one
  const c = Object.assign(document.createElement('canvas'), { width: mask.width, height: mask.height });
  const g = c.getContext('2d'); g.drawImage(mask, 0, 0);
  const d = g.getImageData(0, 0, c.width, c.height).data;
  let x0 = 1e9, y0 = 1e9, x1 = -1, y1 = -1;
  for (let i = 0; i < d.length; i += 4) if (d[i] > 2) {
    const x = (i >> 2) % c.width, y = ((i >> 2) / c.width) | 0;
    x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
  }
  console.assert(x1 >= 0, 'loops: mask has no swaying pixels');
  if (x1 < 0) throw new Error('loops: empty mask');
  const p = 4;
  x0 = Math.max(0, x0 - p); y0 = Math.max(0, y0 - p);
  return [x0, y0, Math.min(c.width, x1 + p + 1) - x0, Math.min(c.height, y1 + p + 1) - y0];
}

function tex(gl, img, unit) {
  const t = gl.createTexture(); gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, t);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, img);
  for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR],
    [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
}

// host: positioned element that shows the plate at plate.width CSS-scaled to host width.
export function startLoops(host, plate, mask, { fps = 24, maxPx2880 = MAX_PX_2880 } = {}) {
  if (plate.width !== mask.width || plate.height !== mask.height) throw new Error('loops: plate/mask size mismatch');
  if (!(maxPx2880 > 0 && maxPx2880 <= 2)) throw new Error('loops: displacement bound is 2 px at 2880');
  const box = bbox(mask), s = 100 / plate.width;
  const cv = Object.assign(document.createElement('canvas'), { width: box[2], height: box[3] });
  Object.assign(cv.style, { position: 'absolute', pointerEvents: 'none', left: box[0] * s + '%', top: box[1] * 100 / plate.height + '%',
    width: box[2] * s + '%', height: box[3] * 100 / plate.height + '%' });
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
  tex(gl, plate, 0); tex(gl, mask, 1);
  const U = (k) => gl.getUniformLocation(pr, k);
  gl.uniform1i(U('plate'), 0); gl.uniform1i(U('mask'), 1);
  gl.uniform4f(U('box'), ...box); gl.uniform2f(U('size'), plate.width, plate.height);
  gl.uniform1f(U('maxpx'), maxPx2880 * plate.width / 2880);
  const draw = (t) => { gl.uniform1f(U('t'), t); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4); };

  let timer = 0;
  const tick = () => { draw(performance.now() / 1000); timer = setTimeout(() => requestAnimationFrame(tick), 1000 / fps); };
  const vis = () => { clearTimeout(timer); timer = 0; if (!document.hidden) tick(); };
  document.addEventListener('visibilitychange', vis);
  vis();
  return { box, draw, canvas: cv, stop() { clearTimeout(timer); document.removeEventListener('visibilitychange', vis); cv.remove(); } };
}
