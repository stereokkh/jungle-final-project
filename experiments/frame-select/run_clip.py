from pathlib import Path
import os,sys,json,time
import cv2 as cv
import numpy as np
root=Path.cwd()
if not (root/'frame_select.py').exists():raise SystemExit('Run from frame-select folder')
sys.path.insert(0,str(root))
import frame_select as f
cv.setNumThreads(1)
data={}
for p in sorted((root/'out/_xiph_source').glob('*_cif.y4m')):
    seq=f.extract(p)
    cap=cv.VideoCapture(str(p)); frames=[];i=0
    while i<len(seq) and cap.grab():
        if abs(cap.get(cv.CAP_PROP_POS_MSEC)/1000-seq[i].t)<1e-6:
            ok,a=cap.retrieve();assert ok
            frames.append(cv.resize(a,(160,90),interpolation=cv.INTER_AREA));i+=1
    cap.release()
    x=np.stack(frames); assert len(seq)==len(x)
    assert all(np.array_equal(s.gray,cv.cvtColor(a,cv.COLOR_BGR2GRAY)) for s,a in zip(seq,x))
    data[p.stem.split('_')[0]]=x
assert len(data)==6
kinds=['HUD','color','cut','fade','move']
def inject(x,seed):
    rng=np.random.default_rng(seed)
    y=x.copy(); events=[]
    for j,t in enumerate(rng.permutation(kinds)):
        i=2+j*8+int(rng.integers(0,4))
        a=int(rng.integers(0,82));b=int(rng.integers(0,145))
        if t=='HUD':
            y[i:i+2,a:a+9,b:b+16]=255 if x[i,a:a+9,b:b+16].mean()<128 else 0
        if t=='color':
            y[i-1:i+2,15:75,35:125]=(0,0,255)
            y[i:i+2,15:75,35:125]=(0,130,0)
        if t=='cut':y[i:i+2]=255-x[i:i+2]
        if t=='fade':
            for q in range(2):y[i+q]=cv.add(x[i+q],(20*(q+1),)*3)
        if t=='move':
            y[i-1,30:60,20:50]=255
            y[i:i+2,30:60,100:130]=255
        events.append((str(t),i))
    return y,events

def grayseq(x):return [f.Sample(j/5,cv.cvtColor(a,cv.COLOR_BGR2GRAY)) for j,a in enumerate(x)]
def scores(x,m):
    if m in (1,2):return np.array(f.METHODS['AB'[m-1]](grayseq(x),10)[0])
    if m==6:
        h=np.stack([cv.calcHist([cv.cvtColor(a,cv.COLOR_BGR2HSV)],[0,1],None,[18,8],[0,180,0,256]) for a in x])
        return np.r_[0,np.abs(np.diff(h,axis=0)).sum((1,2))/(2*90*160)*100]
    g=np.stack([s.gray for s in grayseq(x)])
    if m==5:g=np.stack([cv.Canny(a,60,150) for a in g])
    d=np.abs(np.diff(g.astype('int16'),axis=0))
    if m==3:return np.r_[0,(d>20).mean((1,2))*100]
    if m==4:return np.r_[0,d.reshape(-1,9,10,16,10).mean((2,4)).max((1,2))*100/255]
    if m==5:return np.r_[0,d.mean((1,2))*100/255]
    if m==7:
        v=d.mean((1,2))*100/255
        return np.r_[0,[z/(1+np.median(v[max(0,j-5):j])) if j else z for j,z in enumerate(v)]]
    raise ValueError(m)

def choose(v,k):
    return sorted([0]+(np.argsort(-v[1:],kind='stable')[:k-1]+1).tolist())

import hashlib,urllib.request,shutil,subprocess
folder=root/'out'/'clip_eval'
folder.mkdir(exist_ok=True,parents=True)
model=folder/'vision_model_quantized.onnx'
url='https://huggingface.co/Xenova/clip-vit-base-patch32/resolve/main/onnx/vision_model_quantized.onnx'
sha='583fd1110a514667812fee7d684952aaf82a99b959760c8d7dca7e0ab9839299'
def check(p):
    if hashlib.sha256(p.read_bytes()).hexdigest()!=sha:raise ValueError('CLIP SHA256 mismatch: '+str(p))
dry='--check' in sys.argv
if not dry:
    if not model.exists():
        print('Downloading CLIP vision encoder (89.1 MB)',flush=True)
        tmp=model.with_suffix('.part')
        with urllib.request.urlopen(url,timeout=90) as response,tmp.open('wb') as dst:shutil.copyfileobj(response,dst)
        check(tmp);tmp.replace(model)
    check(model)
    deps=folder/'deps'
    sys.path.insert(0,str(deps))
    if not (deps/'onnxruntime').is_dir():
        subprocess.check_call([sys.executable,'-m','pip','install','--only-binary=:all:','--target',str(deps),'onnxruntime'])
    import onnxruntime as ort
    sess=ort.InferenceSession(str(model),providers=['CPUExecutionProvider'])
    print('Runtime',ort.__version__,[p.name for p in sess.get_outputs()])
    output=next((p.name for p in sess.get_outputs() if p.name=='image_embeds'),sess.get_outputs()[0].name)
cache={}
def embed(im):
    key=hashlib.sha256(im.tobytes()).digest()
    if key not in cache:
        a=cv.resize(im,(224,224),interpolation=cv.INTER_CUBIC)[:,:,::-1]/255.
        a=(a-[.48145466,.4578275,.40821073])/[.26862954,.26130258,.27577711]
        z=sess.run([output],{sess.get_inputs()[0].name:a.transpose(2,0,1)[None].astype('float32')})[0].reshape(512)
        if not np.isfinite(z).all() or np.linalg.norm(z)<1e-8:raise ValueError('bad embedding')
        cache[key]=z/np.linalg.norm(z)
    return cache[key]
def clip(x):
    z=np.stack([embed(im) for im in x])
    return np.r_[0,1-(z[1:]*z[:-1]).sum(1)]
def trial(x,m,k):
    n=len(x)
    if m==0:return (np.arange(k)*n//k).tolist()
    if m==10:
        # exploratory equal-weight reciprocal rank fusion, first frame always included
        ranks=[np.argsort(np.argsort(-scores(x,t)[1:],kind='stable'))+1 for t in (4,6)]
        return choose(np.r_[0,1/ranks[0]+1/ranks[1]],k)
    if m<=7:return choose(scores(x,m),k)
    if m==8:return choose(clip(x),k)
    pool=choose(scores(x,4),min(n,2*k))
    return [pool[i] for i in choose(clip(x[pool]),k)]
out={'versions':[cv.__version__,np.__version__],'original':{},'experiments':{}}
for name,x in data.items():
    out['original'][name]={'n':len(x)}
    for m in [1,2]:
        ids=f.METHODS['AB'[m-1]](grayseq(x),10)[1]
        out['original'][name][str(m)]=ids
    print(name,len(x),*[len(out['original'][name][str(m)]) for m in [1,2]])
N=20
out['model_sha256']=sha
out['note']='Embeddings cached across trials. Timing is not comparable to uncached inference.'
for m in ([0,4] if dry else [8,9]):
    res={};out['experiments'][m]=res
    for budget in ([110] if m==10 else [5,10,15,110]):
        rows=[];times=[];hits=dict.fromkeys(kinds,0);byvideo={}
        for v,(name,x) in enumerate(data.items()):
            byvideo[name]=0
            for j in range(N):
                seed=1000*v+j+(500 if budget==110 else 0);y,events=inject(x,seed)
                t=time.perf_counter();ids=trial(y,m,budget%100);times.append((time.perf_counter()-t)*1000)
                assert ids==sorted(set(ids)) and len(ids)==budget%100 and ids[0]==0 and ids[-1]<len(y)
                rows.append([name,seed,events,ids])
                for kind,i in events:
                    if i in ids or i+1 in ids:
                        hits[kind]+=1;byvideo[name]+=1
        key='repeat10' if budget==110 else budget
        res[key]={'hits':hits,'total':len(rows)*5,'byvideo':byvideo,'cached_ms':round(float(np.median(times)),3),'trials':rows}
        print('EXP',m,key,'hits / 600',sum(hits.values()),list(hits.values()),res[key]['cached_ms'],flush=True)
    if not dry: (folder/'clip_results.json').write_text(json.dumps(out),encoding='utf8')
if not dry: (folder/'clip_results.json').write_text(json.dumps(out),encoding='utf8')


if dry:
    assert [sum(out['experiments'][m][10]['hits'].values()) for m in (0,4)]==[247,338]
    print('DATA CHECK PASSED, NO CLIP RUN')
else:print(folder/'clip_results.json')
