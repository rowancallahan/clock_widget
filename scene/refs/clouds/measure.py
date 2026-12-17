import numpy as np, json
from PIL import Image
from scipy import ndimage as ndi
# name: (horizon_frac, sun_xy_frac or None)  horizon_frac = fraction of image height where sky ends
CFG={
"Sunset_over_Roddino":(0.40,(0.205,0.24)),
"Monviso_da_Clavesana":(0.57,None),
"Il_Monviso_si_specchia":(0.37,(0.83,0.20)),
"Monviso_al_tramonto_dalla_pianura":(0.84,None),
"Monviso_tramonto_Pinerolo":(0.57,None),
"Primavera_a_La_Morra":(0.50,None),
"RAGGI_DI_SOLE":(0.66,None),
"Sunset_in_Turin_pano":(0.78,None),
"Tramonto_Barbaresco":(0.14,None),
"TRAMONTO_SUL_MONVISO_VISTO_DA_PANCALIERI":(0.36,(0.57,0.24)),
"Tramonto_del_Monviso":(0.70,None),
"Tramonto_di_Settembre":(0.60,None),
"Tramonto_Carmagnola":(0.90,None),
"Tramonto_da_Superga":(0.82,None),
"Mongardino_2525":(0.38,None),
"Cielo_d_estate_2011":(0.85,None),
"Il_cielo_su_Torino_2_":(0.90,None),
}
HFOV=65.0  # ASSUMED horizontal FOV (deg), ~28 mm equiv; +-30 %
def lin(c): c=c/255.; return np.where(c<=0.04045,c/12.92,((c+0.055)/1.055)**2.4)
def Y(rgb): l=lin(rgb); return 0.2126*l[...,0]+0.7152*l[...,1]+0.0722*l[...,2]
out={}
for n,(hf,sun) in CFG.items():
    im=np.asarray(Image.open(f"{n}.jpg").convert("RGB")).astype(float); H,W,_=im.shape
    hr=int(hf*H); sky=im[:hr]; ppd=W/HFOV
    y=Y(sky); ly=np.log(np.maximum(y,1e-4))
    ref=np.median(ly,axis=1,keepdims=True); dev=ly-ref
    cloud=np.abs(dev)>0.35
    # shadow-free rows: ignore top/bottom 5%
    r={"size":[W,H],"horizon_row":hr,"cloud_cover_frac":round(float(cloud.mean()),2)}
    # gradient: bands of 2 deg up from horizon, median colour, full width (or +-8% around sun col)
    cols=slice(0,W)
    if sun: sx=int(sun[0]*W); cols=slice(max(0,sx-int(.08*W)),min(W,sx+int(.08*W)))
    g=[]
    for e0 in range(0,31,3):
        a=hr-int((e0+3)*ppd); b=hr-int(e0*ppd)
        if a<0: break
        blk=sky[a:b,cols].reshape(-1,3); m=np.median(blk,axis=0)
        g.append([e0+1.5,[int(v) for v in m],[round(float(v),3) for v in lin(m)],round(float(m[0]/max(m[2],1)),2)])
    r["gradient_deg_rgb_lin_RB"]=g
    r["max_elev_deg_in_frame"]=round(hr/ppd,1)
    # haze band: 0-1.5 deg above horizon, median
    hz=sky[hr-int(1.5*ppd):hr].reshape(-1,3); r["haze_band_rgb"]=[int(v) for v in np.median(hz,axis=0)]
    # clouds: lit vs shadow relative to clear reference
    valid=np.zeros_like(cloud); valid[int(.05*hr):int(.95*hr)]=True
    clearm=(np.abs(dev)<0.12)&valid
    clearrgb=np.median(sky[clearm],axis=0) if clearm.sum()>500 else None
    if cloud.sum()>2000:
        yy=np.where(cloud&valid,dev,np.nan)
        hi=cloud&valid&(dev>=np.nanpercentile(yy,90)); lo=cloud&valid&(dev<=np.nanpercentile(yy,10))
        for k,m in (("lit_p90",hi),("dark_p10",lo)):
            c=np.mean(sky[m],axis=0); r[k]={"srgb":[int(v) for v in c],"lin":[round(float(v),3) for v in lin(c)],"RB":round(float(c[0]/max(c[2],1)),2)}
        if clearrgb is not None:
            r["clear_ref_srgb"]=[int(v) for v in clearrgb]; cl=Y(clearrgb[None,None])[0,0]
            r["lit_over_clear_Y"]=round(float(Y(np.array(r["lit_p90"]["srgb"],float)[None,None])[0,0]/cl),2)
            r["dark_over_clear_Y"]=round(float(Y(np.array(r["dark_p10"]["srgb"],float)[None,None])[0,0]/cl),2)
        # rim profile: mean dev vs distance inside cloud (bright clouds only)
        bright=(dev>0.35)
        if bright.sum()>2000:
            d=ndi.distance_transform_edt(bright); 
            prof=[round(float(dev[(d>=a)&(d<a+4)&bright].mean()),2) if ((d>=a)&(d<a+4)&bright).sum()>200 else None for a in range(1,40,4)]
            r["bright_cloud_rim_dev_by_4px_from_edge"]=prof; r["px_per_deg_assumed"]=round(ppd,1)
        # cloud size: connected components angular width
        lab,nl=ndi.label(cloud); sizes=sorted(ndi.find_objects(lab),key=lambda s:-(s[0].stop-s[0].start)*(s[1].stop-s[1].start))[:3]
        r["largest_clouds_wxh_deg_and_base_elev_deg"]=[[round((s[1].stop-s[1].start)/ppd,1),round((s[0].stop-s[0].start)/ppd,1),round((hr-s[0].stop)/ppd,1)] for s in sizes]
    if sun:
        sx=int(sun[0]*W); zones={}
        for nm,(a,b) in {"within_15deg":(0,15),"15_to_35deg":(15,35),"beyond_35deg":(35,200)}.items():
            m=np.zeros(W,bool)
            for x in range(W):
                if a*ppd<=abs(x-sx)<b*ppd: m[x]=True
            if m.sum()<50: continue
            sub=dev[int(.05*hr):int(.95*hr)][:,m]; zones[nm]={"logY_std":round(float(sub.std()),2),"meanY_lin":round(float(y[:,m].mean()),3)}
        r["sun_zones"]=zones
    out[n]=r
json.dump(out,open("measurements.json","w"),indent=1)
for n,r in out.items(): print(n,r["cloud_cover_frac"],r.get("lit_over_clear_Y"),r.get("dark_over_clear_Y"),r["haze_band_rgb"],r.get("sun_zones"))
