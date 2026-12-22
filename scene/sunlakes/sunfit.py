"""Which sun explains the lit / shaded pattern on the mesa and the saddle? Lidar ray casting only (7 s): python sunfit.py. Result in handoff/build_report.md."""
import sys,json,time; sys.path.insert(0,'/home/user/clock_widget/scene/sunlakes'); sys.path.insert(0,'/home/user/clock_widget/scene/sunlakes/out/review')
import numpy as np, terrain, measure
from PIL import Image
from scipy.ndimage import uniform_filter
t0=time.time()
lv,_=terrain.load(); j=json.load(open('/home/user/clock_widget/scene/sunlakes/data/camera.json'))
P=np.asarray(Image.open('/home/user/clock_widget/scene/sunlakes/ref/Park_Lake_5145.jpg').convert('RGB'),float); L=measure.lab(P)[...,0]; L=uniform_filter(L,3)
rx,ry,rz=np.radians(j['blender_rotation_euler_xyz_deg']); c,s=np.cos,np.sin
Rx=np.array([[1,0,0],[0,c(rx),-s(rx)],[0,s(rx),c(rx)]]);Ry=np.array([[c(ry),0,s(ry)],[0,1,0],[-s(ry),0,c(ry)]]);Rz=np.array([[c(rz),-s(rz),0],[s(rz),c(rz),0],[0,0,1]])
R=Rz@Ry@Rx; o=np.array(j['position']); f=j['f_px']
xs,ys=np.meshgrid(np.arange(470,870,4),np.arange(286,374,2)); xs,ys=xs.ravel(),ys.ravel()
d=np.stack([(xs-640)/f,-(ys-426.5)/f,-np.ones(len(xs))],1)@R.T; d/=np.hypot(d[:,0],d[:,1])[:,None]
S=lambda p: terrain.sample(lv,p[:,0],p[:,1])
r=np.arange(250,3500,2.5); hit=np.full(len(xs),np.nan)
for t in r:
    m=np.isnan(hit); 
    if not m.any(): break
    q=o+d[m]*t; b=S(q)>=q[:,2]; i=np.nonzero(m)[0][b]; hit[i]=t
k=~np.isnan(hit); xs,ys,d,hit=xs[k],ys[k],d[k],hit[k]; Q=o+d*hit[:,None]-d*2.5
e=3.0; gx=(terrain.sample(lv,Q[:,0]+e,Q[:,1])-terrain.sample(lv,Q[:,0]-e,Q[:,1]))/(2*e); gy=(terrain.sample(lv,Q[:,0],Q[:,1]+e)-terrain.sample(lv,Q[:,0],Q[:,1]-e))/(2*e)
n=np.stack([-gx,-gy,np.ones(len(gx))],1); n/=np.linalg.norm(n,axis=1)[:,None]
Lp=L[ys,xs]; z0=S(Q)+1.0
print('pts',len(xs),'t',time.time()-t0,flush=True)

from scipy.ndimage import median_filter
Lm=median_filter(measure.lab(P)[...,0],9)[ys,xs]; lit_p=Lm>34; reg={"saddle":(xs<640)&(ys>296),"mesa":xs>=640}
def lit(az,el):
    a,E=np.radians(az),np.radians(el); sv=np.array([s(a)*c(E),c(a)*c(E),s(E)]); l=n@sv>0.05
    for t in np.geomspace(6,900,60):
        l&=terrain.sample(lv,Q[:,0]+sv[0]*t,Q[:,1]+sv[1]*t)<z0+sv[2]*t
    return l
for k,m in reg.items():
    R=sorted([(float((lit(az,el)[m]==lit_p[m]).mean()),az,el) for az in range(102,128,4) for el in range(26,46,3)],reverse=True); print(k,int(m.sum()),'photo lit',round(float(lit_p[m].mean()),2),'best',R[:6])
    for az,el in ((118,40.8),(112,36),(110,33.5),(107,31)): l=lit(az,el); print('  ',az,el,'agree %.3f lit %.2f'%((l[m]==lit_p[m]).mean(),l[m].mean()))
print(time.time()-t0)
