// Rebuild the de-identified per-question table from the server-sealed export.
import { readFileSync,writeFileSync,existsSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';
import { createHash } from 'node:crypto';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
process.chdir(fileURLToPath(new URL('.',import.meta.url)));
const read = f => JSON.parse(readFileSync(f+'.json'));
const sha = b => createHash('sha256').update(b).digest('hex');
const audit=read("audit"),table=read("quality").ids,pairs=read("pairs"),diag=read("diagnosis");
const z=Buffer.concat(read("packed").map(t=>Buffer.from(t,"base64")));
assert.equal(sha(z),audit.export);
assert.equal(z.length,audit.size);
const data=JSON.parse(gunzipSync(z));
assert.equal(data.length,1543);
const rows=[['原始qid','标注数','首轮池外标注数','有效争点数','E10目标','E11目标','E11决策','风险提示','核对状态','E10与E11候选池不同','E10重排','E11重排',
  ...['首轮','E7','E10','E11'].flatMap(s=>[s+'前五命中数',s+'前十命中数',s+'标注名次']),
  'E11比E10前十命中数差','E11比E7前十命中数差','网络重试已恢复']];
const sums={},groups={},swing=[];
const reasons={P:'局部',N:'未见',allD:'全覆盖转通用',uncertain:'不确定转通用',invalid_P:'争点表无效',citation:'引文未通过',format_size:'核对数量异常'};
const trace={A:"E10重排",B:"E11重排",P:"争点表",C:"证据核对"};
const reportFlags={o:'有效',r:'修复',f:'回退'};
const ids="KTAB";
let total=0,outer=0;
for(const [i,m,absent,n,b,t,why,states,flags,pool,...hits] of data){
  assert.equal(i,rows.length-1);
  assert.ok(m>0 && absent>=0 && m>=absent && n<=3);
  total+=m;outer+=absent;
  assert.ok(reasons[why]);
  const risk=t!=="W0"?"阳性":why==="allD"?"阴性":"不确定";
  const change=(t!=="W0" && t!==b);
  const tag=t==="W0" ? reasons[why] : ((change?"改查":"沿用")+"("+reasons[why]+")");
  const counts=hits.map(x=>[x.filter(j=>j<=5).length,x.length,'名次:'+(x.join('|')||'无')]);
  const [K,T,A,B]=counts.map(a=>a[1]);
  const rec=audit.network.recovered.filter(x=>x.i===i).map(x=>trace[x.stage]).join('|');
  rows.push([i,m,absent,n,b,t,tag,risk,states||'无',pool?'是':'否',
    ...[...flags].map(f=>reportFlags[f]),...counts.flat(),B-A,B-T,rec||'无']);
  if(change && B!==A)swing.push({i,m,states,b,t,hits});
  for(const group of ['全体',risk,change?'改查':t==='W0'?'通用':'不改查',why]){
    const h=groups[group]??={n:0,better:0,worse:0,switchLift:0,E7:0,E11:0};
    h.n++;h.better+=Number(B>T);h.worse+=Number(B<T);h.switchLift+=(B-A)/m;h.E7+=T/m;h.E11+=B/m;
  }
  for(let j=0;j<ids.length;j++)for(let k=0;k<2;k++){
    const y=sums[ids[j]+[5,10][k]]??={r:0,h:0,f:0,l:0};
    const a=counts[j][k];y.r+=a/m;y.h+=Number(a>0);y.f+=Number(a===m);y.l+=a;
  }
}
assert.equal(total,2717);assert.equal(outer,1107);
for(const [key,v] of Object.entries(sums)){
  const q=table[key[0]][key.slice(1)];
  assert.ok(Math.abs(q.recall-v.r/data.length)<1e-12);
  assert.equal(q.hit,v.h);assert.equal(q.full,v.f);assert.equal(q.links,v.l);
}
for(const [key,g] of Object.entries(groups)){
  g.contribution=(g.E11-g.E7)/1543;
  for(const k of ["E7","E11","switchLift"])g[k]/=g.n;
}
assert.ok(Math.abs(groups["全体"].switchLift-pairs.BA10.delta)<1e-11);
assert.ok(Math.abs(groups["阳性"].contribution-pairs.BT10.delta)<1e-11);
assert.equal(groups["改查"].n,88);
assert.equal(groups["阳性"].n,diag.window.n*diag.window.yes);
assert.equal(groups["通用"].better+groups["通用"].worse,0);
assert.ok(rows.every(r=>r.length===rows[0].length && r.every(v=>v!==undefined && !/[",\r\n]/.test(v))));
const csv='\uFEFF'+rows.map(v=>v.join(',')).join('\r\n')+'\r\n';
const out='E10-E11-1543题核对表.csv';
if(!existsSync(out))writeFileSync(out,csv,{flag:'wx'});
assert.equal(readFileSync(out,'utf8'),csv);
console.log(JSON.stringify({total,outer,groups,swing,sha256:sha(csv)}));
