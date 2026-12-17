// Minimal WebGL2 viewer for the baked interactive tiers. No realtime lights: every surface is albedo x baked lightmap.
// URL: ?tier=default|low  &pano=<index into tier.json panos>
// Host hooks: window.__setPaused(bool), window.__timeSource = () => Date, window.__stats (read-only, for tests and the host).
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { KTX2Loader } from 'three/addons/loaders/KTX2Loader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

const q = new URLSearchParams(location.search);
const tier = q.get('tier') || 'default';
const base = `./assets/${tier}/`;
const stats = (window.__stats = { tier, loaded: false, assets: 0, assetsExpected: 0, fps: 0, frames: 0, dpr: 0, tris: 0, sceneTris: 0, calls: 0, errors: [] });
const fail = (msg) => { stats.errors.push(String(msg)); throw new Error(msg); };
const assert = (c, msg) => { if (!c) fail(`assert: ${msg}`); };

const canvas = document.createElement('canvas');
document.body.appendChild(canvas);
const gl = canvas.getContext('webgl2', { antialias: true, powerPreference: 'high-performance' });
assert(gl, 'WebGL2 unavailable');
const renderer = new THREE.WebGLRenderer({ canvas, context: gl });
let dpr = Math.min(window.devicePixelRatio || 1, 2);
renderer.setPixelRatio(dpr);
renderer.setSize(innerWidth, innerHeight, false);
renderer.toneMapping = THREE.AgXToneMapping;   // Blender renders with AgX too

const T = await (await fetch(base + 'tier.json')).json();
stats.assetsExpected = T.files.filter((f) => f.endsWith('.glb')).length + 1;   // glbs + the one panorama shown
const scene = new THREE.Scene();
const C = T.camera;
const camera = new THREE.PerspectiveCamera(C.vfov, innerWidth / innerHeight, 0.05, 200);
camera.position.fromArray(C.pos);

const ktx2 = new KTX2Loader().setTranscoderPath('./vendor/three/addons/libs/basis/').detectSupport(renderer);
const loader = new GLTFLoader().setKTX2Loader(ktx2).setMeshoptDecoder(MeshoptDecoder);

// --- panorama (equirect HDR, UASTC HDR KTX2) behind the window openings
const panoIdx = Number(q.get('pano') || 0);
const P = T.panos[panoIdx];
assert(P, `pano ${panoIdx}`);
const pano = await ktx2.loadAsync(base + P.file);
pano.mapping = THREE.EquirectangularReflectionMapping;
scene.background = pano;
renderer.toneMappingExposure = 2 ** T.exposure;
stats.assets++;

// --- baked meshes
function bakeMaterial(m) {
  // albedo x lightmap. The exporter wrote the lightmap into occlusionTexture (glTF has no lightmap slot); lmax per group in tier.json.
  if (m.name === 'NearStrip') {
    return new THREE.MeshBasicMaterial({ name: m.name, map: m.map, transparent: true, depthWrite: false, side: THREE.FrontSide,
      color: new THREE.Color().setScalar(T.near.scale) });
  }
  const g = m.name.replace(/_baked(\.\d+)?$/, '');
  assert(m.name.includes('_baked') && T.lightmap[g] > 0, `material ${m.name} has no baked lightmap`);
  assert(m.aoMap && m.map, `material ${m.name} lacks albedo or lightmap`);
  const lm = m.aoMap;
  return new THREE.MeshBasicMaterial({ name: m.name, map: m.map, lightMap: lm, lightMapIntensity: Math.PI * T.lightmap[g],
    alphaTest: T.cutout.includes(g) ? 0.5 : 0 });   // decals, dial: alpha baked into the albedo atlas
}
const clock = {};
for (const f of T.files.filter((f) => f.endsWith('.glb'))) {
  const gltf = await loader.loadAsync(base + f);
  gltf.scene.traverse((o) => {
    if (o.isMesh) {
      o.material = bakeMaterial(o.material);
      stats.sceneTris += o.geometry.index ? o.geometry.index.count / 3 : o.geometry.attributes.position.count / 3;
    }
    if (T.clock[o.name]) clock[o.name] = { node: o, q0: o.quaternion.clone(), ...T.clock[o.name] };
  });
  scene.add(gltf.scene);
  stats.assets++;
}
assert(Object.keys(clock).length === Object.keys(T.clock).length, `clock nodes: found ${Object.keys(clock)}`);

// --- orbit-limited camera: turn around the look target, dolly a little, never leave the room box
const controls = new OrbitControls(camera, canvas);
controls.target.fromArray(C.target);
controls.enablePan = false;
controls.enableDamping = true;
controls.rotateSpeed = -0.35;   // drag = look around (camera stays near the eye point)
const d0 = camera.position.distanceTo(controls.target);
controls.minDistance = d0 * 0.6; controls.maxDistance = d0 * 1.15;
const sph = new THREE.Spherical().setFromVector3(camera.position.clone().sub(controls.target));
controls.minAzimuthAngle = sph.theta - 0.6; controls.maxAzimuthAngle = sph.theta + 0.6;
controls.minPolarAngle = sph.phi - 0.35; controls.maxPolarAngle = sph.phi + 0.3;
const R = C.room, rot = THREE.MathUtils.degToRad(R.rot_deg), ctr = new THREE.Vector3().fromArray(R.center);
const local = new THREE.Vector3();
function clampToRoom(p) {   // room-local (Blender x, y, z) = rotate world about +Y by -rot; Blender y = -gl z
  local.copy(p).sub(ctr).applyAxisAngle(THREE.Object3D.DEFAULT_UP, -rot);
  local.x = THREE.MathUtils.clamp(local.x, -R.rx / 2 + 0.25, R.rx / 2 - 0.25);
  local.z = THREE.MathUtils.clamp(local.z, -R.ry / 2 + 0.25, R.ry / 2 - 0.25);
  local.y = THREE.MathUtils.clamp(local.y, 0.4, R.h - 0.25);
  p.copy(local.applyAxisAngle(THREE.Object3D.DEFAULT_UP, rot).add(ctr));
}
controls.addEventListener('change', () => clampToRoom(camera.position));
controls.update();

// --- clock: pluggable time source (the web player's source can be assigned to window.__timeSource)
window.__timeSource = window.__timeSource || (() => new Date());
const handAngle = { Clock_HourHand: (d) => ((d.getHours() % 12) * 3600 + d.getMinutes() * 60 + d.getSeconds()) / 43200,
  Clock_MinuteHand: (d) => (d.getMinutes() * 60 + d.getSeconds()) / 3600, Clock_SecondHand: (d) => d.getSeconds() / 60 };
const [bh, bm] = T.build_time.split(':').map(Number);
const buildDate = new Date(2026, 6, 15, bh, bm, 0);
const axis = new THREE.Vector3(), dq = new THREE.Quaternion();
function updateClock(now, tSec) {
  for (const [name, c] of Object.entries(clock)) {
    let ang = 0;
    if (handAngle[name]) ang = (handAngle[name](now) - handAngle[name](buildDate)) * 2 * Math.PI;
    else if (name === 'Clock_Pendulum') ang = 0.06 * Math.sin(Math.PI * tSec);   // 2 s period, seconds beat
    c.node.quaternion.copy(c.q0).multiply(dq.setFromAxisAngle(axis.fromArray(c.axis), ang));
  }
}

// --- loop: rAF only while visible and not paused; lower the DPR when the frame rate drops below 50
const fpsEl = document.getElementById('fps');
let paused = false, raf = 0, frames = 0, tWin = performance.now();
window.__setPaused = (p) => { paused = !!p; schedule(); };
document.addEventListener('visibilitychange', schedule);
addEventListener('resize', () => { camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix(); renderer.setSize(innerWidth, innerHeight, false); });
function schedule() {
  const run = !paused && document.visibilityState === 'visible';
  if (run && !raf) { tWin = performance.now(); frames = 0; raf = requestAnimationFrame(frame); }
  if (!run && raf) { cancelAnimationFrame(raf); raf = 0; }
}
function frame(t) {
  raf = requestAnimationFrame(frame);
  controls.update();
  updateClock(window.__timeSource(), t / 1000);
  renderer.render(scene, camera);
  stats.tris = renderer.info.render.triangles; stats.calls = renderer.info.render.calls;
  frames++; stats.frames++;
  if (t - tWin >= 1000) {
    stats.fps = (frames * 1000) / (t - tWin);
    if (stats.fps < 50 && dpr > 0.5) { dpr = Math.max(0.5, dpr * 0.8); renderer.setPixelRatio(dpr); }
    frames = 0; tWin = t;
    fpsEl.textContent = `${stats.fps.toFixed(0)} fps  dpr ${dpr.toFixed(2)}  ${stats.tris} tris  ${stats.calls} calls  ${tier}`;
  }
  stats.dpr = dpr;
}
stats.loaded = true;
schedule();
