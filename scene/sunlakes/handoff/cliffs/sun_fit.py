"""Fit of the photo sun from cast shadows on the 1 m lidar. Run from scene/sunlakes: ../../.venv/bin/python handoff/cliffs/sun_fit.py"""
import sys; sys.path.insert(0,'.'); sys.path.insert(0,'out/review')
import numpy as np, math, cliffs_lidar as K, cliffs as C, measure as M
from PIL import Image; from scipy.ndimage import gaussian_filter
z,r=K.load(); cam=C.Cam(); o=r[:2]
zf=lambda x,y: np.where((x>r[0])&(x<r[2])&(y>r[1])&(y<r[3]),C._sample(z,1.0,o,x,y),-9)
def rays(us,vs):
    a=math.radians(0.458); du,dv=us-640,vs-426.5
    out=np.array([cam.ray(640+u*math.cos(a)-v*math.sin(a),426.5+u*math.sin(a)+v*math.cos(a)) for u,v in zip(du,dv)]); return out
def cast(us,vs,rm=2200):
    D=rays(us,vs); hit=np.full((len(D),3),np.nan); done=np.zeros(len(D),bool)
    for q in np.arange(300,rm,1.0):
        p=cam.p+q*D; b=(p[:,2]<zf(p[:,0],p[:,1]))&~done; hit[b]=p[b]; done|=b
    return hit
P=np.asarray(Image.open(C.REF).convert('RGB'),float); L=gaussian_filter(M.lab(P)[...,0],0.8)
us,vs=np.meshgrid(np.arange(475,856,2),np.arange(266,374,2)); us,vs=us.ravel(),vs.ravel()
k=~((us>500)&(us<645)&(vs>352))&~((us<560)&(vs>285)&(us<565)&(vs<330)&(us<540)); us,vs=us[k],vs[k]
H=cast(us,vs); g=np.isfinite(H[:,0]); H=H[g]; Lp=L[vs[g],us[g]]; print(g.mean(),len(H))
zs=gaussian_filter(z,1.5); gy,gx=np.gradient(zs)
S=lambda a: C._sample(a,1.0,o,H[:,0],H[:,1]); N=np.stack([-S(gx),-S(gy),np.ones(len(H))],-1); N/=np.linalg.norm(N,axis=1)[:,None]
def score(az,el):
    a,e=math.radians(az),math.radians(el); s=np.array([math.sin(a)*math.cos(e),math.cos(a)*math.cos(e),math.sin(e)])
    lit=N@s>0.03
    for q in np.r_[4:60:3,60:1100:8]:
        p=H+N*1.0+q*s; lit&=p[:,2]>zf(p[:,0],p[:,1])
    t=Lp>36; return .5*(lit[t].mean()+(~lit[~t]).mean()),np.mean(lit==t)
R=sorted([(*score(a,e),a,e) for a in range(84,122,2) for e in range(16,44,2)],reverse=True)
for r_ in R[:14]: print("bal %.3f acc %.3f az %d el %d"%r_)
print('camera.json',score(118,40.8))
