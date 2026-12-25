"""Join the three models' answers and build the page for the final check. Run from the project root: python v2/test3/make_page.py"""
import collections, json, random, re
from pathlib import Path
D = Path("v2/test3"); P = Path("v2/label/LABEL_PROMPT.md").read_text(); L = lambda f: [json.loads(l) for l in open(D / f) if l.strip().startswith("{")]
sec = lambda a, b: re.findall(r"^- (\w+): (.+)$", P[P.index(a):P.index(b)], re.M)
LISTS = dict(category=re.findall(r"^([a-z_]+): (.+)$", P, re.M), kind=sec("**2. kind**", "**3. action**"), action=sec("**3. action**", "**4. topic"))
def f1(a, b):
    a, b = a.lower().split(), b.lower().split(); c = sum((collections.Counter(a) & collections.Counter(b)).values()); return 2 * c / (len(a) + len(b)) if a and b else float(a == b)
Q = L("queries.jsonl"); O = {r["text"]: r for r in L("opus.jsonl")}; H = {r["id"]: r for r in L("helium.jsonl")}; V = {r["id"]: r for r in L("v2_phone.jsonl")}; bad = 0
for q in Q:
    h = H.get(q["id"])
    if not h: print("missing", q["id"]); bad += 1; continue
    for k in LISTS:
        if h[k] not in dict(LISTS[k]): print(q["id"], "unknown", k, h[k]); bad += 1
    if h["topic_copied"] and h["topic_copied"].lower() not in q["text"].lower(): print(q["id"], "topic is not in the message:", h["topic_copied"]); bad += 1
print("Helium:", len(H), "answers,", bad, "problems")
if len(H) < 100 or bad: raise SystemExit
A = {q["id"]: dict(v2=V[q["id"]], opus=O[q["text"]], helium={**H[q["id"]], "topic": H[q["id"]]["topic_copied"]}) for q in Q}
(D / "answers.json").write_text(json.dumps(A, ensure_ascii=False)); rng = random.Random(77); rows = []; n = collections.Counter()
for q in Q:
    a, ask = A[q["id"]], []
    for k in LISTS:
        o = sorted({m[k] for m in a.values()}); rng.shuffle(o)
        if len(o) > 1: ask.append(dict(field=k, options=o)); n[k] += 1
    t = [m["topic"] or "" for m in a.values()]
    if min(f1(x, y) for x in t for y in t) < .6: o = sorted(set(t)); rng.shuffle(o); ask.append(dict(field="topic", options=o)); n["topic"] += 1
    if ask: rows.append(dict(id=q["id"], message=q["text"], ask=ask))
print("messages to check:", len(rows), "of 100, questions:", sum(n.values()), dict(n))
J = lambda x: json.dumps(x, ensure_ascii=False).replace("<", "\\u003c"); old = Path("v2/label/my_picks.html").read_text(); css = old[old.index("<style>") + 7:old.index("</style>")]
(D / "final_check.html").write_text("""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Final check</title><style>""" + css + """
fieldset{margin-top:16px;grid-template-columns:repeat(auto-fit,minmax(190px,1fr))}legend{position:static;width:auto;height:auto;clip-path:none;overflow:visible;padding:0 0 8px;font-size:14px;font-weight:600}
label.o{font-size:12px;padding:9px 12px}label.o strong{font-size:15px;overflow-wrap:anywhere}fieldset select,fieldset .own{align-self:start;margin:0;font-size:14px}
</style></head><body>
<header><div><span id="count"></span><button id="save">Download final_check.jsonl</button></div></header>
<main><p>These are the messages where the three models gave different answers. Tick every answer that is right; you can tick more than one. If none is right, use the last box. The page does not say which model said what. Your choices are kept in this browser.</p><div id="list"></div></main>
<script>
const ROWS=__ROWS__,LISTS=__LISTS__,KEY="firstword-test3";let A={};try{A=JSON.parse(localStorage.getItem(KEY))||{}}catch(e){}
const el=(t,p={},...k)=>{const e=Object.assign(document.createElement(t),p);e.append(...k);return e};
const TITLE={category:"Category",kind:"Kind",action:"Action",topic:"Topic"},KEYS=ROWS.flatMap(r=>r.ask.map(q=>r.id+"|"+q.field)),done=k=>!!(A[k]&&(A[k].ticks.length||A[k].own));
function refresh(){count.textContent=KEYS.filter(done).length+" of "+KEYS.length+" answered";ROWS.forEach(r=>document.getElementById(r.id).className=r.ask.every(q=>done(r.id+"|"+q.field))?"ok":"")}
function store(k,v){A[k]=v;try{localStorage.setItem(KEY,JSON.stringify(A))}catch(e){}refresh()}
ROWS.forEach((r,n)=>{const s=el("section",{id:r.id},el("p",{},el("b",{textContent:n+1}),r.message));
r.ask.forEach(q=>{const k=r.id+"|"+q.field,now=()=>A[k]||{ticks:[],own:""},about=Object.fromEntries(LISTS[q.field]||[]),boxes=[];
const own=q.field==="topic"?el("input",{className:"own",placeholder:"None is right? Type the topic",value:now().own}):el("select",{},el("option",{value:"",textContent:"None is right? Choose"}),...LISTS[q.field].filter(x=>!q.options.includes(x[0])).map(x=>el("option",{value:x[0],textContent:x[0]})));
own.value=now().own;own.setAttribute("aria-label","Another "+q.field);own.addEventListener("input",()=>{if(own.value)boxes.forEach(b=>b.checked=false);store(k,{ticks:boxes.filter(b=>b.checked).map(b=>q.options[b.dataset.i]),own:own.value})});
const f=el("fieldset",{},el("legend",{textContent:TITLE[q.field]}));q.options.forEach((o,i)=>{const b=el("input",{type:"checkbox",checked:now().ticks.includes(o)});b.dataset.i=i;b.onchange=()=>{own.value="";store(k,{ticks:boxes.filter(b=>b.checked).map(b=>q.options[b.dataset.i]),own:""})};boxes.push(b);f.append(el("label",{className:"o"},b,el("strong",{textContent:o||"(no topic)"}),about[o]||""))});f.append(own);s.append(f)});list.append(s)});
const output=()=>ROWS.flatMap(r=>r.ask.map(q=>JSON.stringify({id:r.id,field:q.field,options:q.options,right:(A[r.id+"|"+q.field]||{ticks:[]}).ticks,own:(A[r.id+"|"+q.field]||{own:""}).own}))).join("\\n")+"\\n";
save.onclick=()=>{const u=URL.createObjectURL(new Blob([output()],{type:"application/x-ndjson"}));el("a",{href:u,download:"final_check.jsonl"}).click();setTimeout(()=>URL.revokeObjectURL(u),2000)};refresh();
</script></body></html>""".replace("__ROWS__", J(rows)).replace("__LISTS__", J(LISTS)))
