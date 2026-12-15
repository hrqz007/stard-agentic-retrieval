// Offline rendering from de-identified, digest-checked Shanghai exports.
import {readFileSync,writeFileSync,existsSync} from "node:fs";
import {gunzipSync} from "node:zlib";
import {createHash} from "node:crypto";
import {fileURLToPath} from "node:url";
import assert from "node:assert/strict";
process.chdir(fileURLToPath(new URL(".",import.meta.url)));
const sha=v=>createHash("sha256").update(v).digest("hex");
const read=n=>JSON.parse(readFileSync(n+".json"));
const unpack=(n,a)=>{
  const b=Buffer.concat(read(n).map(x=>Buffer.from(x,"base64")));
  assert.equal(b.length,a.size);
  assert.equal(sha(b),a.export);
  return JSON.parse(gunzipSync(b));
};
const audit=read("audit_extra"),base=unpack("packed",read("audit")),extra=unpack("more",audit);
const methods={D:"E6",T:"E7",R:"E12",L:"E13",H:"E12P",A:"E14"};
const labels={no_choice:"无差异候选",keep:"主动保留",swap:"替换",json:"JSON异常",quote:"引文不符"};
const table={...read("metrics").ids,H:read("H_effects").metrics.ids,A:read("A_effects").metrics.ids};
const stats={},contrib={},swap={};
const rows=[["原始qid","标注数","E6独有候选数","E6独有标注数","E13替补在E6的排名","E13换出条目两榜共有","E12第十名跨界同分","E14决策","E14所选差异候选序号","E14互补结果","严格回退改变输入",
 ...Object.values(methods).flatMap(m=>[m+"前五命中",m+"前十命中",m+"标注排名"]),
 ...["E12","E13","E12P","E14"].flatMap(m=>[m+"对E7前十新增",m+"对E7前十丢失",m+"对E7前十净增"])]];
const sign=x=>x>0?"win":x<0?"loss":"tie";
const count=(obj,name,n=1)=>obj[name]=(obj[name]??0)+n;
assert.equal(base.length,1543);assert.equal(extra.length,base.length);
let links=0;
for(let j=0;j<base.length;j++){
  const [i,m,n,first,common,tie,T,D,R,L,op,rm,rp]=base[j];
  const [id,code,pick,altered,H,A,ap,am,hp,hm]=extra[j];
  assert.equal(i,j);assert.equal(id,j);links+=m;
  assert.ok(labels[code] && (pick>0)===(code==="swap") && pick<=n);
  const cols={D,T,R,L,H,A},yn=b=>b?"是":"否";
  const bucket=op===0?"没有可补标注":ap>0?"补入标注":pick?"替换未命中新增标注":"保留未补";
  count(swap,bucket);
  const line=[i,m,n,op,first||"无",first?yn(common):"无",yn(tie),labels[code],pick||"无",bucket,yn(altered)];
  for (const s of Object.keys(methods)){
    const positions=cols[s];
    for(const k of [1,3,5,10]){
      const tag=s+k,r=stats[tag]??={hit:0,full:0,links:0,recall:0};
      const h=positions.filter(v=>v<=k).length;
      if(k>=5)line.push(h);
      r.hit+=Number(h>0);r.full+=Number(h===m);r.links+=h;r.recall+=h/m/1543;
    }
    line.push("名次:"+(positions.join("|")||"无"));
  }
  const lp=Number(L.length>T.length),lm=Number(L.length<T.length);
  for(const [s,plus,minus] of [["R",rp,rm],["L",lp,lm],["H",hp,hm],["A",ap,am]]){
    const v=cols[s].length-T.length;
    assert.equal(v,plus-minus);
    line.push(plus,minus,v);
    const r=contrib[s]??={win:0,tie:0,loss:0,plus:0,minus:0};
    count(r,sign(v));r.plus+=plus;r.minus+=minus;
  }
  rows.push(line);
}
assert.equal(read("parts").ids.arms.L.both,0);
assert.equal(links,2717);
for(const [name,actual] of Object.entries(stats)){
  const rec=table[name[0]][name.slice(1)];
  for(const field of Object.keys(actual))assert.ok(Math.abs(actual[field]-rec[field])<1e-10);
}
for(const [s,v] of Object.entries(contrib)){
  const ref=("RL".includes(s)?read("tests")[s+"T10"]:read(s+"_effects").tests.ids_T10).pairs;
  for(const k of Object.keys(v))assert.equal(ref[k],v[k]);
}
assert.ok(rows.every(a=>a.length===rows[0].length && a.every(v=>v!==undefined&&!/[",\r\n]/.test(v))));
const dest="E12-E14-1543题核对表.csv",body="\uFEFF"+rows.map(r=>r.join(",")).join("\r\n")+"\r\n";
if(!existsSync(dest))writeFileSync(dest,body,{flag:"wx"});
assert.equal(readFileSync(dest,"utf8"),body);
console.log(JSON.stringify({sha:sha(body),n:rows.length-1,cols:rows[0].length,links,swap,contrib}));
