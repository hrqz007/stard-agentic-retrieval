import fs from "node:fs";
import {gunzipSync} from "node:zlib";
import {createHash} from "node:crypto";
import assert from "node:assert/strict";
import {fileURLToPath} from "node:url";
process.chdir(fileURLToPath(new URL(".", import.meta.url)));
const read = f => JSON.parse(fs.readFileSync(f, "utf8"));
const ver = read("final_validation.json");
const bytes = Buffer.concat(read("local_review_b64.json").map(s=>Buffer.from(s,"base64")));
assert.equal(bytes.length, ver.bytes);
assert.equal(createHash("sha256").update(bytes).digest("hex"),ver.raw);
const {rows,order}=JSON.parse(gunzipSync(bytes));
const scores=read("final_quality.json").metrics;
const net=read("network_review.json");
const affected=new Set(net.items.map(r=>r[0]));
assert.equal(net.unresolved,0);
assert.equal(net.affected,affected.size);
assert.equal(order,"KDTH");
assert.equal(rows.length,1543);
const hits=(x,k)=>x.filter(v=>v>=1&&v<=k).length;
const val=(v,s)=>v[5][order.indexOf(s=="Q"?v[2][0]:s=="E"?v[2][1]:s)];
let n=0,checked=0;
for(const [i,r] of rows.entries()){
  assert.equal(i,r[0]);
  n+=r[1];
  assert.ok(r[1]>0 && /^[KDT]{2}$/.test(r[2]) && /^[orf]{4}$/.test(r[4]));
  assert.equal(r[5].length,4);
  for(const z of r[5]){
    assert.equal(z.length,r[1]);
    assert.ok(z.every(a=>Number.isInteger(a)&&a>=0&&a<=10));
    assert.equal(new Set(z.filter(Boolean)).size,z.filter(Boolean).length);
  }
}
assert.equal(n,2717);
for(const s of "KDTHQE"){
  for(const k of [1,3,5,10]){
    let a={hit:0,links:0,full:0,recall:0};
    for(const r of rows){
      const v=hits(val(r,s),k);
      a.hit+=Number(v>0);
      a.links+=v;
      a.full+=Number(v===r[1]);
      a.recall+=v/r[1]/rows.length;
    }
    for(const [key,num] of Object.entries(a))assert.ok(Math.abs(num-scores[s][k][key])<1e-10);
    checked++;
  }
}
const resultRows=[];
const action={K:"停",D:"深",T:"换"};
const result=(r,s)=>[5,10].map(k=>hits(val(r,s),k)).join(" / ");
const fmt=z=>z.map(a=>a||"·").join("，");
for(const r of rows){
  const [i,m,choices,added,flags,positions]=r;
  const fields=[i,affected.has(i)?"是":"",m,...Array.from(choices,v=>action[v]),...positions.map(fmt),result(r,"Q"),result(r,"E"),flags];
  resultRows.push("| "+fields.join(" | ")+" |");
}
const header=[
  "# STARD 逐题对照 | V1.2.1",
  "",
  "完整 1,543 题，2,717 对题目与标注法条。沿用实验题号 0 至 1542。补跑列只标记曾发生网络故障的题。题号可与 network.md 对照。",
  "",
  "K 停：每路取 50 条；D 深：每路取 200 条；T 换：换词补检后再排；H：每路取 50 条并开启高强度思考。Q 为只看问题决策，E 为同时看首轮前五条的决策。决策只在 K、D、T 中选择。",
  "",
  "四列排名按每题原标注顺序对齐，数字是该条在前十中的位置，· 表示未进前十。Q、E 的两项为前五和前十找回的标注条数。例如 1 / 2 表示前五找到一条，前十共找到两条。状态依次对应 K、D、T、H，o 为通过，r 为编号修复，f 为回退。这不是法律意见正确率。",
  "",
  "| 题号 | 补跑 | 标注数 | Q | E | K 排名 | D 排名 | T 排名 | H 排名 | Q 前五 / 前十 | E 前五 / 前十 | 状态 |",
  "|---:|:---:|---:|:-:|:-:|---|---|---|---|---|---|---|"
];
const report=[...header,...resultRows,""].join("\n");
fs.writeFileSync("cases.md",report,{flag:"wx"});
console.log({n,checked,questions:rows.length,affected:affected.size,bytes:Buffer.byteLength(report)});
