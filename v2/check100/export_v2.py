import json,os,sys,hashlib,shutil
os.environ["ORT_DISABLE_TELEMETRY"]="1"
from pathlib import Path
import torch, numpy as np
from firstword.v2 import decode as D
from firstword.v2.memory import Memory
from firstword.v2 import pair as P
from firstword.v2.labels import ACTIONS,CATEGORIES,GREETING_LINE,KINDS,LINES,UNCLEAR_LINE,UNSURE_LINE
A=Path(sys.argv[1]); m,tok=P.load(D.MODEL_DIR); ids=torch.tensor([[101,2054,2003,102]]); n=torch.export.Dim("length",min=2,max=112)
torch.onnx.export(m,(ids,torch.ones_like(ids),torch.tensor([[0,0,1,1]])),str(A/"v2.onnx"),dynamo=True,external_data=False,input_names=["input_ids","attention_mask","token_type_ids"],
  output_names=["category","kind","action","start","end"],dynamic_shapes=({1:n},{1:n},{1:n}))
v=tok.get_vocab(); (A/"vocab.txt").write_text("\n".join(sorted(v,key=v.get))+"\n",encoding="utf-8")
(A/"spec.json").write_text(json.dumps(dict(max_tokens=D.MAXLEN,max_pieces=D.MAX_PIECES,category_cutoff=D.CATEGORY_CUTOFF,sure_cutoff=D.SURE_CUTOFF,topic_cutoff=D.TOPIC_CUTOFF,follow_up_cutoff=D.FOLLOW_UP_CUTOFF,settled=P.SETTLED,look_back_cutoff=P.LOOK_BACK_CUTOFF,previous_max=P.PREV,
  categories=CATEGORIES,kinds=KINDS,actions=ACTIONS,unclear_line=UNCLEAR_LINE,unsure_line=UNSURE_LINE,lines=LINES,flip=D.FLIP,greeting_line=GREETING_LINE),ensure_ascii=False))
rows=[json.loads(l) for f in("v2/check100/queries.jsonl","v2/exam_followup/gold.jsonl") for l in open(f)]; rows=[dict(id=r["id"],text=r["text"]) for r in rows]
CHATS=[[(0,"write a poem about rain"),(20,"make it shorter"),(40,"now in hindi"),(60,"thanks"),(80,"one more")],
 [(0,"how do i make pasta at home"),(10,"my card was stolen"),(20,"what do i do now"),(30,"continue")],
 [(0,"explain binary search"),(100,"give an example"),(1901,"give an example"),(3800,"give an example"),(3810,"plan a trip to goa"),(3820,"make it cheaper")],
 [(0,"rewrite again"),(5,"hi"),(9,"i want to make something"),(15,"fix my python code for sorting a list"),(25,"it still does not work"),(35,"explain the second line")]]
if Path("work/v2/pairs_key.jsonl").exists(): CHATS+=[[(0,r["before"]),(20,r["text"])] for r in map(json.loads,(l for f in ("work/v2/pairs_key.jsonl","work/v2/rule_key.jsonl") for l in open(f)))]
rows+=[dict(id=f"c{i:03d}_{j}",text=t,chat=f"c{i:03d}",at=at) for i,c in enumerate(CHATS) for j,(at,t) in enumerate(c)]
(A/"queries.jsonl").write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows))
ALONE=[P.predict(m,tok,[r["text"]])[0] for r in rows]          # one at a time, like the phone
mem={}
def remembered(r,p):
    if "chat" not in r: return {}
    a=P.send(m,tok,mem.setdefault(r["chat"],Memory()),r["text"],r["at"]); return {"with_memory":[a["category"],a["about"],a["line"],a["from_memory"]],"looked":a["looked"],"in_chat":[a["kind"],a["action"],a["topic"]]}
with open(sys.argv[2],"w") as f:
    for r,p in zip(rows,ALONE): f.write(json.dumps({"id":r["id"],**{k:v for k,v in p.items() if k!="kind_p"},**remembered(r,p),"ids":tok(r["text"],truncation=True,max_length=D.MAXLEN)["input_ids"]},ensure_ascii=False)+"\n")
print("onnx MB",(A/"v2.onnx").stat().st_size/1e6,"vocab",len(v),"sha",hashlib.sha256((A/"v2.onnx").read_bytes()).hexdigest()[:12])
