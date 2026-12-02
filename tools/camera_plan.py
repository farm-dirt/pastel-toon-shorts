#!/usr/bin/env python3
"""Reference-style camera coverage: cuts on caption starts, a new angle each cut, slow push-in per shot.
usage: camera_plan.py PROJECT_DIR [intensity 0-1 (default 0.8)] [gentle,ids] [keep,ids]
Re-plans every scene's camera from project.nocam.json (a backup of your hand-set cameras, made on first run), so it
is safe to re-run with a lower intensity or more scenes in 'gentle'. Then build + lint; add failing scenes to
'gentle' (base framing, keeps the cuts) or 'keep' (your original camera, for walking/tracking shots)."""
import json, os, sys, math, shutil
D=os.path.expanduser(sys.argv[1]); PF=os.path.join(D,'project-files'); P=os.path.join(PF,'project.json'); BK=os.path.join(PF,'project.nocam.json')
if not os.path.exists(BK): shutil.copy(P,BK)
src=json.load(open(BK)); tim=json.load(open(os.path.join(PF,'timing.json')))
INT=float(sys.argv[2]) if len(sys.argv)>2 else 0.8
SKIP=set(sys.argv[3].split(',')) if len(sys.argv)>3 and sys.argv[3] else set()
KEEP=set(sys.argv[4].split(',')) if len(sys.argv)>4 and sys.argv[4] else set()
def sm(x): return x*x*(3-2*x)
def f(keys,t):  # original camera path
    ks=sorted(keys,key=lambda k:k['t'])
    if t<=ks[0]['t']: k=ks[0]; return dict(x=k['x'],y=k['y'],z=k['zoom'],r=k.get('roll',0))
    for a,b in zip(ks,ks[1:]):
        if t<=b['t']:
            u=sm((t-a['t'])/max(1e-6,b['t']-a['t'])); L=lambda n,d=0:a.get(n,d)+(b.get(n,d)-a.get(n,d))*u
            return dict(x=L('x'),y=L('y'),z=L('zoom'),r=L('roll'))
    k=ks[-1]; return dict(x=k['x'],y=k['y'],z=k['zoom'],r=k.get('roll',0))
VAR={'close':(1.28,1.5,-20,0),'wide':(0.84,-1.5,30,0),'low':(1.20,3.5,-60,0),'high':(0.90,-3.0,70,0),'ots':(1.12,0.0,0,-90)}
ORDER=['close','low','wide','ots','high','close','low','wide']
capstarts=[c['s'] for c in tim['captions']]
out=json.loads(json.dumps(src))
fgcount=0
for si,s in enumerate(out['scenes']):
    d=s['end']-s['start']; orig=s['camera']
    # cut plan: caption starts inside the scene, >=1.3 s apart, segments <= 2.7 s
    cuts=[]; last=0.0
    cand=[c-s['start'] for c in capstarts if 1.2<=c-s['start']<=d-1.0]
    for c in cand:
        if c-last>=1.15 and d-c>=0.9: cuts.append(round(c,2)); last=c
    # break up long segments
    full=[0.0]+cuts+[d]; fixed=[0.0]
    for a,b in zip(full,full[1:]):
        n=max(1,math.ceil((b-a)/2.3))
        for k in range(1,n): fixed.append(round(a+(b-a)*k/n,2))
        fixed.append(b)
    bounds=sorted(set(fixed))
    # focus point (face) for scenes with actors, else camera centre
    acts=s.get('actors') or []
    c0=f(orig,0)
    if acts:
        xs=[a['keys'][0]['x'] for a in acts]; fx=sum(xs)/len(xs); fy=1560-0.78*acts[0].get('h',820)
    else: fx,fy=c0['x'],c0['y']
    sx0=(fx-c0['x'])*c0['z']+540; sy0=(fy-c0['y'])*c0['z']+960
    keys=[]; fg=[]
    seq=ORDER[si%len(ORDER):]+ORDER[:si%len(ORDER)]
    for k,(a,b) in enumerate(zip(bounds,bounds[1:])):
        mid=(a+b)/2; base=f(orig,mid if k>0 else a)
        if k==0 or s['id'] in SKIP: name='base'; m,r,dy,dx=1.0,0,0,0
        else:
            name=seq[(k-1)%len(seq)]; m,r,dy,dx=VAR[name]
            m=1+(m-1)*INT; r*=INT; dy*=INT; dx*=INT
        z1=base['z']*m
        # keep the subject at its original screen spot (+ offset) when the zoom changes
        bsx=(fx-base['x'])*base['z']+540 if acts else 540; bsy=(fy-base['y'])*base['z']+960 if acts else 960
        tx,ty=bsx+dx,bsy+dy
        cx=fx-(tx-540)/z1 if acts else base['x']-dx/z1; cy=fy-(ty-960)/z1 if acts else base['y']-dy/z1
        push=1.06   # slow dolly-in through the shot
        st=dict(t=round(a,2),x=round(cx),y=round(cy),zoom=round(z1,3),roll=round(base['r']+r,2))
        en=dict(t=round(max(a+0.05,b-0.02),2),x=round(cx+(8 if k%2 else -8)),y=round(cy),zoom=round(z1*push,3),roll=round(base['r']+r*0.6,2),ease='inout')
        if k>0: st['ease']='snap'
        keys+= [st,en]
        if name=='ots': fg.append((a,b))
    s['camera']=orig if s['id'] in KEEP else keys
    # over-the-shoulder foreground: a dark pillar/stone slides across the lens edge (parallax)
    if fg:
        kind='pillar' if s['location'] in ('night','shop') else 'stone'
        px=980 if si%2==0 else 100
        pk=[{'t':0,'x':px,'y':1500,'visible':False}]
        for a,b in fg: pk+=[{'t':round(a,2),'x':px,'y':1500,'visible':True,'ease':'snap'},{'t':round(b-0.02,2),'x':px+(-30 if px>500 else 30),'y':1500,'visible':True},{'t':round(b,2),'x':px,'y':1500,'visible':False,'ease':'snap'}]
        s.setdefault('props',[]).append({'type':kind,'x':px,'y':1500,'size':320 if kind=='pillar' else 210,'keys':pk,'z':2100})
    # whip-pan only where the location changes
    s['transition']='cut'
json.dump(out,open(P,'w'),indent=1)
print('scenes',len(out['scenes']),'segments',sum(len(s['camera'])//2 for s in out['scenes']))
