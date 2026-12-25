import json,torch,collections
from firstword.v2 import decode as D
from firstword.v2.labels import KINDS
from firstword.v2.train import read,token_f1
m,tok=D.load()
def raw(rows):
    out=[]
    for b in range(0,len(rows),64):
        R=rows[b:b+64]; e=tok([r['text'] for r in R],padding=True,truncation=True,max_length=64,return_tensors='pt',return_offsets_mapping=True)
        with torch.no_grad(): c,k,s,z=[x.softmax(-1) for x in m(e['input_ids'],e['attention_mask'])]
        for i,r in enumerate(R):
            n=int(e['attention_mask'][i].sum()); off=e['offset_mapping'][i][:n].tolist(); t=r['text']; best=(0,None)
            for a in range(1,n-1):
                for j in range(a,min(n-1,a+D.MAX_PIECES)):
                    v=float(s[i,a]*z[i,j])
                    if v>best[0]: best=(v,(a,j))
            x=''
            if best[1]:
                a,b2=off[best[1][0]][0],off[best[1][1]][1]
                while a>0 and t[a-1].isalnum(): a-=1
                while b2<len(t) and t[b2].isalnum(): b2+=1
                x=t[a:b2].strip()
            out.append(dict(kind=KINDS[int(k[i].argmax())],null=float(s[i,0]*z[i,0]),score=best[0],span=x))
    return out
def ev(rows,P,cut,usenull=True):
    ok=miss=badsp=0; T=[(r,p) for r,p in zip(rows,P) if r['topic'] is not None and r['kind']]
    pos=[(r,p) for r,p in T if r['topic']]; neg=[(r,p) for r,p in T if not r['topic']]
    f=lambda p: p['span'] if p['kind']=='topic' and p['score']>=cut and (not usenull or p['score']>p['null']) else ''
    for r,p in pos:
        x=f(p)
        if not x: miss+=1
        elif token_f1(r['topic'],x)>=.6: ok+=1
        else: badsp+=1
    return f"right {ok/len(pos):.3f} missing {miss/len(pos):.3f} wrong-span {badsp/len(pos):.3f} (n={len(pos)}) | false topic {sum(bool(f(p)) for r,p in neg)}/{len(neg)}"
dev,held=read('dev'),read('heldout'); pd,ph=raw(dev),raw(held)
for nm,r,p in(('dev',dev,pd),('heldout',held,ph)):
    for u in(True,False):
        for c in(0,.05,.1,.15,.2,.25,.3,.4,.5): print(nm,'null rule' if u else 'no null ',c,ev(r,p,c,u))
R=[json.loads(l) for l in open('v2/check100/results.jsonl')]
for r,p in zip(R,raw(R)):
    if r['opus_kind']=='topic' and not r['topic']: print('EMPTY',r['text'],'|',p)
