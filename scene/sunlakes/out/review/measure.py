"""Reference measurements for SPEC.md. Run: python out/review/measure.py [image] (default: the reference photo).
Regions are pixel polygons at 1280x853 (x right, y down). Writes out/review/ref_stats.json + regions_overlay.png."""
import sys, json, numpy as np
from PIL import Image, ImageDraw
REF = 'ref/Park_Lake_5145.jpg'
W, H = 1280, 853
REGIONS = {  # name: list of polygons
 'sky_zenith':      [[(620,0),(1000,0),(1000,110),(620,110)]],
 'sky_mid':         [[(620,130),(1000,130),(1000,230),(620,230)]],
 'sky_horizon':     [[(880,296),(1035,296),(1035,326),(880,326)]],
 'cliffL_rimband':  [[(100,215),(200,219),(200,227),(100,224)]],
 'cliffL_upper':    [[(210,222),(300,232),(380,252),(440,285),(440,296),(210,296)]],
 'cliffL_colonnade':[[(250,297),(470,297),(480,312),(250,312)]],
 'cliffL_talus':    [[(215,316),(490,316),(560,360),(215,360)]],
 'cliffL_roadband': [[(215,362),(480,362),(480,376),(215,376)]],
 'mesa_cap_lit':    [[(566,285),(600,275),(622,270),(688,272),(688,279),(640,283),(600,290),(566,292)]],
 'mesa_face_shade': [[(640,286),(790,286),(840,312),(860,336),(640,332)]],
 'mesa_bench_lit':  [[(600,342),(860,342),(900,372),(600,376)]],
 'mesa_leftslope_lit':[[(476,284),(545,284),(600,300),(600,330),(560,330),(500,300)]],
 'far_benches':     [[(866,336),(1035,348),(1035,372),(905,372)]],
 'far_shore_strip': [[(220,390),(880,376),(880,384),(220,398)]],
 'lake':            [[(215,398),(500,392),(500,420),(215,420)],[(650,389),(880,385),(880,402),(650,408)]],
 'lake_dark_streak':[[(230,404),(430,402),(430,409),(230,411)]],
 'reeds':           [[(215,432),(500,430),(500,492),(215,500)],[(650,420),(890,410),(890,478),(650,490)]],
 'willow_left':     [[(75,285),(120,272),(170,300),(200,340),(200,440),(110,455),(75,400)]],
 'willow_centre':   [[(540,362),(585,358),(610,395),(635,420),(630,450),(520,450),(510,410)]],
 'shrub_right':     [[(905,382),(1000,378),(1010,425),(905,425)]],
 'willow_right':    [[(1090,220),(1160,130),(1200,125),(1280,160),(1280,450),(1060,450),(1040,330)]],
 'tree_trunk':      [[(4,0),(10,0),(12,100),(28,150),(42,200),(50,300),(58,400),(60,480),(10,480),(6,300),(14,170),(4,100)]],
 'tree_branch':     [[(70,201),(200,207),(262,236),(300,258),(335,268),(400,268),(430,258),(432,266),(400,277),(335,277),(296,268),(255,246),(200,217),(70,212)]],
 'lawn_sun_near':   [[(520,690),(1280,690),(1280,853),(300,853)]],
 'lawn_sun_mid':    [[(0,626),(1280,636),(1280,652),(0,650)]],
 'lawn_sun_far':    [[(1080,462),(1280,461),(1280,472),(1080,473)]],
 'lawn_dapple':     [[(120,520),(1280,500),(1280,620),(120,600)]],
 'lawn_cabin_shadow':[[(0,672),(455,680),(250,840),(0,840)]],
 'dirt_patch_1':    [[(556,728),(600,722),(636,734),(636,752),(600,760),(552,756),(544,742)]],
 'dirt_patch_2':    [[(170,828),(262,824),(262,853),(160,853)]],
 'dry_patch_a':     [[(690,733),(760,733),(760,746),(690,746)]],
 'dry_patch_b':     [[(920,765),(968,765),(968,780),(920,780)]],
}
def lin(c): c = c/255.; return np.where(c <= .04045, c/12.92, ((c+.055)/1.055)**2.4)
def lab(rgb):
    l = lin(rgb); M = np.array([[.4124,.3576,.1805],[.2126,.7152,.0722],[.0193,.1192,.9505]])
    xyz = l @ M.T / np.array([.9505, 1., 1.089])
    f = np.where(xyz > .008856, np.cbrt(xyz), 7.787*xyz + 16/116)
    return np.stack([116*f[...,1]-16, 500*(f[...,0]-f[...,1]), 200*(f[...,1]-f[...,2])], -1)
def mask(polys):
    m = Image.new('L', (W, H), 0); d = ImageDraw.Draw(m)
    for p in polys: d.polygon(p, fill=255)
    return np.asarray(m) > 0
def stats(img):
    a = np.asarray(img.convert('RGB').resize((W, H), Image.LANCZOS)).astype(float)
    L = lab(a); Yl = lin(a) @ np.array([.2126,.7152,.0722]); out = {}
    from PIL import ImageFilter
    Li = Image.fromarray(np.clip(L[...,0]*2.55,0,255).astype(np.uint8))
    HF = L[...,0] - np.asarray(Li.filter(ImageFilter.GaussianBlur(2))).astype(float)/2.55
    out['_global'] = dict(clip_hi=round(float((a.max(-1) >= 254).mean()),4), clip_lo=round(float((a.max(-1) <= 6).mean()),4),
        Lstar_p01_50_99=[round(v,1) for v in np.percentile(L[...,0],[1,50,99])])
    for k, polys in REGIONS.items():
        m = mask(polys); px = a[m]; y = Yl[m]; l = L[m]
        out[k] = dict(n=int(m.sum()), rgb_mean=[round(float(v),1) for v in px.mean(0)],
            rgb_p05=[int(round(v)) for v in np.percentile(px,5,0)], rgb_p50=[int(round(v)) for v in np.percentile(px,50,0)],
            rgb_p95=[int(round(v)) for v in np.percentile(px,95,0)],
            lab_mean=[round(float(v),1) for v in l.mean(0)], Lstar_p05_50_95=[round(float(v),1) for v in np.percentile(l[:,0],[5,50,95])],
            Ylin_mean=round(float(y.mean()),4), rms_contrast=round(float(y.std()/y.mean()),3), hf_std=round(float(HF[m].std()),2), Lstar_std=round(float(l[:,0].std()),1))
    return out, a
if __name__ == '__main__':
    src = sys.argv[1] if len(sys.argv) > 1 else REF
    out, a = stats(Image.open(src))
    if src == REF:
        json.dump(dict(out), open('out/review/ref_stats.json', 'w'), indent=1)
        ov = Image.fromarray(a.astype(np.uint8)); d = ImageDraw.Draw(ov)
        for i, (k, polys) in enumerate(REGIONS.items()):
            for p in polys: d.polygon(p, outline=[(255,0,0),(255,255,0),(0,255,255),(255,0,255)][i%4])
            d.text(polys[0][0], k, fill=(255,255,255))
        ov.save('out/review/regions_overlay.png')
    print(out.pop('_global'))
    for k, v in out.items():
        print('%-20s n=%6d rgb=%-22s p05=%-16s p95=%-16s Lab=%-22s L*5/50/95=%-20s Y=%.3f rms=%.2f hf=%.1f Lsd=%.1f' % (k, v['n'], v['rgb_mean'], v['rgb_p05'], v['rgb_p95'], v['lab_mean'], v['Lstar_p05_50_95'], v['Ylin_mean'], v['rms_contrast'], v['hf_std'], v['Lstar_std']))
