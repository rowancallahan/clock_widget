// Raw Blender exports -> shipped tier. Usage: node pack.mjs <rawDir> <outDir> <tier: default|low>
// Meshes: meshopt (EXT_meshopt_compression + KHR_mesh_quantization). Textures: KTX2 (ETC1S colour, UASTC normals, UASTC HDR panorama).
// Every budget is an assert: a tier that does not fit is not written as "done".
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import sharp from 'sharp';
import { MeshoptEncoder, MeshoptSimplifier } from 'meshoptimizer';
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS, KHRTextureBasisu } from '@gltf-transform/extensions';
import { dedup, prune, weld, simplify, reorder, quantize, meshopt, getBounds } from '@gltf-transform/functions';
import { encodeToKTX2 } from 'ktx2-encoder';

const [rawDir, outDir, tier] = process.argv.slice(2);
const TIERS = {   // tris: whole scene; mb: everything the viewer downloads (glb + panoramas); tex: max texture edge; keep: simplify ratio per part
  default: { tris: 400e3, mb: 40, tex: 4096, keep: { hero: 1, shell: 1, lod1: 1, near: 1 }, panoTimes: null },
  low:     { tris: 150e3, mb: 15, tex: 1024, keep: { hero: 0.5, shell: 0.5, lod1: 0.35, near: 1 }, panoTimes: 1 },
};
const T = TIERS[tier];
assert.ok(T, `tier ${tier}`);
const man = JSON.parse(fs.readFileSync(path.join(rawDir, 'manifest.json'), 'utf8'));
fs.mkdirSync(outDir, { recursive: true });
await MeshoptEncoder.ready;
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({ 'meshopt.encoder': MeshoptEncoder });
const pot = (n) => n > 0 && (n & (n - 1)) === 0;
const decode = async (buf) => { const { data, info } = await sharp(buf).ensureAlpha().raw().toBuffer({ resolveWithObject: true }); return { data, width: info.width, height: info.height }; };

async function packTextures(doc) {
  const root = doc.getRoot();
  doc.createExtension(KHRTextureBasisu).setRequired(true);
  for (const t of root.listTextures()) {
    const slots = [...new Set(t.listParents().flatMap((p) => doc.getGraph().listParentEdges(t).filter((e) => e.getParent() === p).map((e) => e.getName())))];
    const normal = slots.includes('normalTexture');
    let img = sharp(t.getImage());
    const { width, height } = await img.metadata();
    assert.ok(pot(width) && pot(height), `${t.getName()} ${width}x${height} not power of two`);
    const k = Math.min(1, T.tex / Math.max(width, height));
    const w = width * k, h = height * k;
    const png = await img.resize(w, h).png().toBuffer();
    const ktx = await encodeToKTX2(new Uint8Array(png), {
      isUASTC: normal, qualityLevel: 160, compressionLevel: 2, generateMipmap: true, enableRDO: normal, rdoQualityLevel: 1,
      isKTX2File: true, isNormalMap: normal, isSetKTX2SRGBTransferFunc: !normal,   // lightmaps (occlusion slot) are stored sRGB-encoded too: 8-bit range for dark corners
      imageDecoder: decode,
    });
    t.setImage(new Uint8Array(ktx)).setMimeType('image/ktx2').setURI('');
    assert.ok(w <= 4096 && h <= 4096 && pot(w) && pot(h), `${t.getName()} ${w}x${h}`);
    man.textures.push({ tier, name: t.getName(), w, h, slot: slots.join('+'), kb: Math.round(ktx.length / 1024) });
  }
}

function tris(doc) {
  let n = 0;
  for (const m of doc.getRoot().listMeshes()) for (const p of m.listPrimitives()) n += p.getIndices().getCount() / 3;
  // a node instancing a mesh twice would be counted once: the Blender export bakes instances, assert that
  assert.equal(doc.getRoot().listNodes().filter((x) => x.getMesh()).length, doc.getRoot().listMeshes().length, 'instanced meshes');
  return n;
}

const out = { tier, files: [], tris: {}, mb: 0 };
for (const part of man.parts) {   // hero, lod1, shell, near
  const doc = await io.read(path.join(rawDir, `${part.name}.glb`));
  const keep = T.keep[part.name];
  await doc.transform(dedup(), prune(), weld());
  if (keep < 1) await doc.transform(simplify({ simplifier: MeshoptSimplifier, ratio: keep, error: 0.002, lockBorder: true }));
  await packTextures(doc);
  await doc.transform(reorder({ encoder: MeshoptEncoder }), quantize(), meshopt({ encoder: MeshoptEncoder, level: 'medium' }));
  out.tris[part.name] = tris(doc);
  const f = `${part.name}.glb`;
  await io.write(path.join(outDir, f), doc);
  out.files.push(f);
}

// panoramas: equirect HDR (Radiance .hdr from Cycles) -> UASTC HDR KTX2
out.panos = [];
for (const p of man.panos.slice(0, T.panoTimes ?? man.panos.length)) {
  const hdr = fs.readFileSync(path.join(rawDir, p.file));
  const ktx = await encodeToKTX2(new Uint8Array(hdr), { isHDR: true, imageType: 'hdr', hdrQualityLevel: 0, generateMipmap: false, isKTX2File: true, imageDecoder: decode });
  const f = p.file.replace('.hdr', '.ktx2');
  fs.writeFileSync(path.join(outDir, f), ktx);
  out.panos.push({ ...p, file: f });
  out.files.push(f);
}

for (const f of out.files) out.mb += fs.statSync(path.join(outDir, f)).size / 2 ** 20;
out.total_tris = Object.values(out.tris).reduce((a, b) => a + b, 0);
out.build_time = man.build_time; out.cutout = man.cutout; out.lightmap = man.lightmap; out.camera = man.camera; out.clock = man.clock; out.exposure = man.exposure; out.near = man.near;
out.textures = man.textures.filter((t) => t.tier === tier);
fs.writeFileSync(path.join(outDir, 'tier.json'), JSON.stringify(out, null, 1));
console.log(`${tier}: ${out.total_tris} tris ${JSON.stringify(out.tris)}, ${out.mb.toFixed(1)} MB`);
assert.ok(out.total_tris <= T.tris, `${tier}: ${out.total_tris} tris > ${T.tris}`);
assert.ok(out.mb <= T.mb, `${tier}: ${out.mb.toFixed(1)} MB > ${T.mb}`);
