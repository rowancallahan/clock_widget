// The room is a still picture; this makes it feel lived in. One WebGL canvas at half size over the stage, 8 frames a second, stops while hidden.
//   grain   film grain, under 1/255: people prefer clean video to visible grain (Electronic Imaging 2024), so it sits near the threshold
//   breath  the light of each window and of the lamp wanders on its own by up to 5 % over many seconds, spread over the room as the 3D scene says
//           (light.js from lightmaps.py: the share of the left window and the lamp in every pixel; masks of leaves, glass and brass) (steep 1/f: the slow end is what people like best; 10-20 Hz is what they notice most)
//   sway    vines, trees and the pot plant stir by about a pixel, added as light and dark only ("Deformation Lamps", Kawabe et al. 2016)
//   gleam   highlights on the glass, brass and water jug on the desk shift by up to 8 percent, each at its own time
//   dust    a few specks in the light from the window by day, under the lamp in the evening
// Output is premultiplied: rgb is light added, alpha is light taken away. ?alive=0 (tests) or setAlive(false) turns it off; ?alive=4 exaggerates it.
"use strict";
(() => {
  const FPS = 8, TEST = +(Q.get("alive") ?? 1), w = Math.round(W / 2), h = Math.round(H / 2);
  let GAIN = TEST, on = GAIN > 0, gl = null, cv = null, P, D2, t0 = 0, timer = 0, tmin = 720, pic = null, dirty = false;
  const small = document.createElement("canvas"); small.width = w; small.height = h; const sg = small.getContext("2d");
  const VS = "attribute vec2 p; varying vec2 v; void main(){ v = p * .5 + .5; gl_Position = vec4(p, 0., 1.); }";
  const FS = `precision highp float; varying vec2 v; uniform sampler2D room, noise, maps; uniform vec2 off; uniform float t, gain, day, left, front, lamp, gust;
    float box(vec2 p, vec4 b, float f) { vec2 a = smoothstep(b.xy, b.xy + f, p) * (1. - smoothstep(b.zw - f, b.zw, p)); return a.x * a.y; }   // p in full-size pixels, y down
    void main() {
      vec2 uv = vec2(v.x, 1. - v.y), p = uv * vec2(${W}., ${H}.); vec3 c = texture2D(room, uv).rgb; float y = dot(c, vec3(.2126, .7152, .0722));
      vec3 share = texture2D(maps, vec2(min(uv.x * .5, .499), uv.y)).rgb, mask = texture2D(maps, vec2(max(.5 + uv.x * .5, .501), uv.y)).rgb;   // left window, lamp | leaves, glass and brass
      float green = smoothstep(.0, .06, c.g - max(c.r * .92, c.b)), out_ = max(box(p, vec4(1120., 1050., 1302., 1160.), 10.), box(p, vec4(1370., 1000., 1548., 1160.), 10.)) * (.25 + .75 * green);   // not the village
      float pot = mask.r;
      vec2 a = vec2(sin(p.x * .045 + t * 1.1) + .6 * sin(p.x * .11 - p.y * .05 + t * 1.9), .35 * sin(p.x * .07 + t * 1.4)) * gust;
      vec2 b = vec2(sin(p.y * .03 + p.x * .02 + t * .55), .6 * sin(p.x * .05 + t * .43));
      vec3 d = texture2D(room, uv + (a * 1.7 * out_ + b * 1.1 * pot) * gain / vec2(${W}., ${H}.)).rgb - c;
      d += c * (.05 * mix(front, left, share.r) * day * (1. - .8 * out_) + .035 * lamp * share.g * (1. - day)) * gain;
      float hi = mask.g * smoothstep(.25, .6, y);
      d += c * .08 * hi * sin(t * .37 + p.x * .021 + 2. * sin(t * .13 + p.y * .017)) * gain;
      d += c / max(y, .04) * (texture2D(noise, gl_FragCoord.xy / 256. + off).r - .5) * .026 * gain * smoothstep(0., .08, y) * (1. - .6 * smoothstep(.4, .9, y));
      vec3 neg = max(-d, 0.) / max(c, .02);
      gl_FragColor = vec4(max(d, 0.), min(max(neg.r, max(neg.g, neg.b)), 1.)); }`;
  const VD = "attribute vec4 q; varying float a; void main(){ gl_Position = vec4(q.x * 2. - 1., 1. - q.y * 2., 0., 1.); gl_PointSize = q.z; a = q.w; }";
  const FD = "precision mediump float; varying float a; void main(){ float r = length(gl_PointCoord - .5) * 2.; gl_FragColor = vec4(vec3(1., .9, .72) * a * smoothstep(1., .1, r), 0.); }";
  const prog = (a, b) => { const p = gl.createProgram(); for (const [ty, s] of [[gl.VERTEX_SHADER, a], [gl.FRAGMENT_SHADER, b]]) { const o = gl.createShader(ty); gl.shaderSource(o, s); gl.compileShader(o); assert(gl.getShaderParameter(o, gl.COMPILE_STATUS) || gl.isContextLost(), gl.getShaderInfoLog(o)); gl.attachShader(p, o); }
    gl.bindAttribLocation(p, 0, a === VS ? "p" : "q"); gl.linkProgram(p); return p; };
  const tex = (unit, filter, wrap) => { gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, gl.createTexture()); for (const k of ["MIN", "MAG"]) gl.texParameteri(gl.TEXTURE_2D, gl[`TEXTURE_${k}_FILTER`], filter); for (const k of "ST") gl.texParameteri(gl.TEXTURE_2D, gl["TEXTURE_WRAP_" + k], wrap); };
  let quad, pts, U = {};
  let maps = null, busy = false;
  async function start() {
    if (!maps) { if (busy) return; busy = true; await loadScript("sprites/light.js"); maps = await load(window.LIGHT); delete window.LIGHT; busy = false; if (!on || cv) return; }
    cv = document.createElement("canvas"); cv.width = w; cv.height = h; Object.assign(cv.style, {position: "absolute", left: 0, top: 0, width: W + "px", height: H + "px", pointerEvents: "none"}); stage.appendChild(cv);
    gl = cv.getContext("webgl", {alpha: true, premultipliedAlpha: true, antialias: false, depth: false, powerPreference: "low-power"}); if (!gl) { stop(); on = false; live.noWebGL = true; return; }   // no graphics chip: the still picture
    const me = cv;
    cv.addEventListener("webglcontextlost", () => { if (cv !== me) return; stop(); setTimeout(() => { if (on && !cv) start(); }, 5000); });   // the GPU was reset or the Mac slept: begin again
    P = prog(VS, FS); D2 = prog(VD, FD); for (const n of ["room", "noise", "maps", "off", "t", "gain", "day", "left", "front", "lamp", "gust"]) U[n] = gl.getUniformLocation(P, n);
    quad = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, quad); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW); pts = gl.createBuffer(); gl.enableVertexAttribArray(0);
    tex(1, gl.NEAREST, gl.REPEAT); const n = new Uint8Array(65536); for (let i = 0; i < n.length; i++) n[i] = Math.round((Math.random() + Math.random() + Math.random()) / 3 * 255);
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1); gl.texImage2D(gl.TEXTURE_2D, 0, gl.LUMINANCE, 256, 256, 0, gl.LUMINANCE, gl.UNSIGNED_BYTE, n);
    tex(2, gl.LINEAR, gl.CLAMP_TO_EDGE); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, maps);
    tex(0, gl.LINEAR, gl.CLAMP_TO_EDGE); dirty = true; live.alive = 0; draw();
  }
  function stop() { clearTimeout(timer); timer = 0; const c = cv, g = gl; cv = gl = null; if (c) c.remove(); if (g) g.getExtension("WEBGL_lose_context")?.loseContext(); }   // give the memory back now
  const slow = (t, s) => (Math.sin(t * .11 + s) + .6 * Math.sin(t * .27 + 2.1 * s) + .3 * Math.sin(t * .63 + 3.7 * s) + .12 * Math.sin(t * 1.7 + s)) / 1.5;   // steep 1/f: the slow waves are the big ones
  const N = 12, dust = Array.from({length: N}, () => ({age: 1, life: 0}));
  function specks(t, dt, day) {
    const o = new Float32Array(N * 4);
    dust.forEach((m, i) => {
      if (m.age >= m.life) { const [x, y, a, b] = day > .5 ? [.38, .42, .26, .42] : [.59, .5, .13, .14]; Object.assign(m, {x: x + Math.random() * a, y: y + Math.random() * b, age: m.life ? 0 : Math.random() * 14, life: 14 + Math.random() * 14, r: 2.2 + Math.random() * 2.4, b: .06 + .12 * Math.random() ** 2, s: Math.random() * 9}); }
      m.age += dt; m.x += dt * (.0014 * Math.sin(t * .21 + m.s) + .0006); m.y += dt * (.0011 * Math.sin(t * .17 + 2 * m.s) + .0009);
      o.set([m.x, m.y, m.r, m.b * Math.sin(Math.PI * Math.min(m.age / m.life, 1)) * (.6 + .4 * Math.sin(t * .8 + m.s)) * Math.min(GAIN, 4)], i * 4);
    });
    return o;
  }
  function draw() {
    timer = 0; if (!on || !gl || document.hidden || !pic) return;
    const ms = Date.now(), t = ms / 1000 % 36000, dt = Math.min(.5, t0 ? (ms - t0) / 1000 : 0); t0 = ms;
    const day = Math.min(1, Math.max(0, Math.min((tmin - 414) / 6, (1220 - tmin) / 10)));   // the lamp goes off about 06:57 and on about 20:15
    if (dirty) { gl.activeTexture(gl.TEXTURE0); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, small); dirty = false; }
    gl.viewport(0, 0, w, h); gl.disable(gl.BLEND); gl.useProgram(P); gl.bindBuffer(gl.ARRAY_BUFFER, quad); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    gl.uniform1i(U.room, 0); gl.uniform1i(U.noise, 1); gl.uniform1i(U.maps, 2); gl.uniform2f(U.off, Math.floor(Math.random() * 256) / 256, Math.floor(Math.random() * 256) / 256);
    for (const [k, v] of Object.entries({t, gain: GAIN, day, left: .5 * slow(t, 1) + .5 * slow(t * 1.3, 9), front: .5 * slow(t, 1) + .5 * slow(t * 1.2, 5), lamp: slow(t * 2.2, 4), gust: .55 + .45 * slow(t * 1.3, 7)})) gl.uniform1f(U[k], v);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE); gl.useProgram(D2); gl.bindBuffer(gl.ARRAY_BUFFER, pts); gl.bufferData(gl.ARRAY_BUFFER, specks(t, dt, day), gl.DYNAMIC_DRAW); gl.vertexAttribPointer(0, 4, gl.FLOAT, false, 0, 0); gl.drawArrays(gl.POINTS, 0, N);
    live.alive++; timer = setTimeout(draw, 1000 / FPS);
  }
  window.Alive = {room(minute) { tmin = minute; pic = true; sg.drawImage(C, 0, 0, w, h); dirty = true; if (on && !cv) start(); else if (on && !timer) draw(); }};
  window.setAlive = v => { GAIN = TEST * v; on = GAIN > 0;   // the strength: false or 0 off, true or 1 normal, up to 8 plainly exaggerated
    if (!on) stop(); else if (pic && !cv) start(); };
  window.aliveInfo = () => ({frames: live.alive || 0, webgl: !live.noWebGL, on});
  document.addEventListener("visibilitychange", () => { if (document.hidden) { clearTimeout(timer); timer = 0; t0 = 0; } else if (on && gl && !timer) draw(); });
})();
