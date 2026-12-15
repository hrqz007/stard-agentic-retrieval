// Convert the two-source audit into an Excel-readable table; no model required.
import {readFileSync,writeFileSync,existsSync} from "node:fs";
import {gunzipSync} from "node:zlib";
import {createHash} from "node:crypto";
import {fileURLToPath} from "node:url";
import assert from "node:assert/strict";
process.chdir(fileURLToPath(new URL(".",import.meta.url)));
const sha=v=>createHash("sha256").update(v).digest("hex");
const read=n=>JSON.parse(readFileSync(n+".json"));
const a=read("audit"),table=read("metrics").ids,pairs=read("pairs");
const zip=Buffer.concat(read("packed").map(v=>Buffer.from(v,"base64")));
assert.equal(sha(zip),a.export);assert.equal(zip.length,a.size);
const data=JSON.parse(gunzipSync(zip));
const names={D:"E6",T:"E7",R:"E12",L:"E13",H:"E12P",A:"E14",J:"E15"};
const code={no_choice:"无差异候选",swap:"换入新条文",retain:"选回原条文",keep:"主动保留",
  length:"输出长度回退",json:"JSON异常回退",schema:"结构异常回退",choice:"编号异常回退",anchor:"原问摘录未通过",quote:"引文未通过"};
const out=[["原始qid","标注数","差异候选数","E14决策","E15决策","原第十匿名序号","E15选中序号","E15和E14末位变化","E6可补标注数","E15互补情况",
"E15对E7新增","E15对E7丢失","E15对E14新增","E15对E14丢失","E15对E14净增",
...Object.values(names).flatMap(s=>[s+"前五命中",s+"前十命中",s+"命中名次"])]];
let labels=0;
const counters={},hits={},checks={};
for(const [i,m,n,o,j,old,pick,eq,opp,pT,mT,pA,mA,...positions] of data){
  assert.equal(i,out.length-1);labels+=m;
  assert.ok(code[j]&&code[o]&&n>=0&&old>=1&&old<=n+1);
  assert.equal(j==="swap",pick!==0&&pick!==old);
  assert.equal(j==="no_choice",n===0);
  assert.equal(j==="retain",pick===old);
  counters[j]=(counters[j]??0)+1;
  const example=!opp?"无互补标注":pT?"补入标注":j==="swap"?"替换未补到标注":j==="retain"?"有候选但选回原条文":"技术回退未补";
  const change=eq?"相同":o!=="swap"?"改为替换":j!=="swap"?"改为保留":"改换另一条";
  const row=[i,m,n,code[o],code[j],n?old:"无",pick||"无",change,opp,example,pT,mT,pA,mA,pA-mA];
  const per={};
  for(const [idx,s] of Object.keys(names).entries()){
    const pos=positions[idx];
    assert.ok(new Set(pos).size===pos.length&&pos.every(x=>x>=1&&x<=10));
    per[s]=pos;
    row.push(pos.filter(x=>x<=5).length,pos.length,"名次:"+(pos.join("|")||"无"));
    for (const cut of [1,3,5,10]){
      const w=hits[s+cut]??={hit:0,full:0,links:0,recall:0};
      const h=pos.filter(x=>x<=cut).length;
      w.hit+=Number(h>0);w.full+=Number(h===m);w.links+=h;w.recall+=h/m/data.length;
    }
  }
  assert.deepEqual(per.T.filter(k=>k<=9),per.J.filter(k=>k<=9));
  assert.equal(per.J.length-per.T.length,pT-mT);
  assert.equal(per.J.length-per.A.length,pA-mA);
  for(const s of "ALTHR")for(const cut of [5,10]){
    const z=checks["ids_"+s+cut]??={win:0,loss:0,tie:0,delta:0};
    const diff=per.J.filter(x=>x<=cut).length-per[s].filter(x=>x<=cut).length;
    z[diff===0?"tie":diff>0?"win":"loss"]++;z.delta+=diff/m/data.length;
  }
  out.push(row);
}
assert.equal(data.length,1543);assert.equal(labels,2717);
for(const [s,w] of Object.entries(hits))for(const [k,v] of Object.entries(w))assert.ok(Math.abs(table[s[0]][s.slice(1)][k]-v)<1e-10);
for(const [s,w] of Object.entries(checks)){
  assert.ok(Math.abs(pairs[s].delta-w.delta)<1e-10);
  for(const name of ["win","loss","tie"])assert.equal(pairs[s].pairs[name]??0,w[name]);
}
assert.ok(out.every(r=>r.length===out[0].length&&r.every(v=>v!==undefined&&!/[\r\n,"]/.test(v))));
const csv="\uFEFF"+out.map(row=>row.join(",")).join("\r\n")+"\r\n";
const file="E15-1543题核对表.csv";
if(!existsSync(file))writeFileSync(file,csv,{flag:"wx"});
assert.equal(readFileSync(file,"utf8"),csv);
console.log(JSON.stringify({sha:sha(csv),cases:out.length-1,columns:out[0].length,labels,counters}));
