import fs from "node:fs/promises";
import { Workbook, SpreadsheetFile } from "@oai/artifact-tool";

const data=JSON.parse(await fs.readFile("display.json","utf8"));
const summary=JSON.parse(await fs.readFile("../summary.json","utf8"));
const wb=Workbook.create();
const names=["结果总览","逐题清单","逐条名次","方法对照"];
const [main,qs,rels,methods]=names.map(n=>wb.worksheets.add(n));
const ink="#162E42",navy="#17456A",green="#0B675E",rust="#934229",violet="#524A78";
const face="Microsoft YaHei";
const font=(size=10,color=ink,bold=false)=>({name:face,size,color,bold});
const col=i=>String.fromCharCode(65+i);
const zones=[
  ["两路均未命中","两路查询与所有标注法条都没有共同检索词。优先尝试换词或其他通道。",83],
  ["部分无法匹配","至少一条标注无正分，另有可匹配的标注。保留已有命中，针对缺项补检。",155],
  ["需超过 1,000","继续搜深能找齐，但至少一条的最佳名次超过 1,000。宜比较换词与深搜。",144],
  ["扩至 1,000 齐","每路前 500 未齐，扩至 1,000 齐。先用固定扩检作对照。",56],
  ["扩至 500 齐","前 200 未齐，至 500 齐。可优先尝试直接扩大检索范围。",83],
  ["扩至 200 齐","前 100 未齐，至 200 齐。",91],
  ["扩至 100 齐","前 50 未齐，至 100 齐。",99],
  ["前 50 已齐","无需为补全标注而继续扩检，但仍需考察最终排序。",832]
];
const route=r=>({no_term_any:0,no_term_some:1,farther:2,to1000:3,to500:4,covered:({A:7,B:6,C:5})[r.group]})[r.tail];
const accent=[rust,rust,"#84611F","#84611F","#84611F",green,green,navy];
const shades=["#FCE9DE","#FDEEE7","#FFF3D9","#FFF5E2","#FFF8E9","#E3F4EA","#EDF7F2","#ECF2F9"];
const lines=(v,width)=>String(v).split("\n").reduce((z,part)=>z+Math.max(1,Math.ceil([...part].reduce((a,c)=>a+(c.charCodeAt(0)<128 ? .67:1),0)/width)),0);
const best=(x,y)=>x&&y?Math.min(x,y):(x||y);
const ids=a=>a.length?a.join(" / "):null;
const join=(v,field)=>ids(v.filter(field).map(a=>a[0]));
const qrows=[],relrows=[],classification=[],heights=[],checks={};
data.sort((a,b)=>route(a)-route(b)||a.id-b.id);
for(const r of data){
  const cls=route(r),m=r.ranks.length;
  const [, ,n50,n100,n200,n500,n1k,all]=r.h;
  const rem=join(r.ranks,([d,x,y,f])=>!f&&(!best(x,y)||best(x,y)>200));
  const stuck=join(r.ranks,([d,x,y])=>!x&&!y);
  const recovered=join(r.ranks,([d,x,y,f])=>!f&&best(x,y)>50&&best(x,y)<=200);
  const status=n=>n===0?"零命中":n===m?"齐全":"部分";
  qrows.push([r.id,zones[cls][0],r.q,m,n50,n100,n200,rem,stuck,recovered,n500,n1k,all,r.depth||null,status(n50),status(n200)]);
  classification.push(cls);
  heights.push(14+21*Math.max(lines(r.q,27),lines(rem,16),lines(stuck,15),lines(recovered,17)));
  for(const [d,x,y,f,title] of r.ranks){
    const b=best(x,y);
    const band=!b?"无共同检索词":b<=10?"1 至 10":b<=50?"11 至 50":b<=100?"51 至 100":b<=200?"101 至 200":b<=500?"201 至 500":b<=1000?"501 至 1,000":"1,000 以后";
    relrows.push([r.id,d,title,x||null,y||null,b||null,band,f||null,zones[cls][0],r.q]);
  }
}
relrows.sort((a,b)=>Number(!!a[5])-Number(!!b[5])||Number(a[5]<=200)-Number(b[5]<=200)||a[0]-b[0]||a[1]-b[1]);
function table(s,title,color,headers,rows,widths,height,left){
  s.showGridLines=false;
  s.tabColor=color;
  const last=col(headers.length-1),end=rows.length+1;
  const addr="A1:"+last+end;
  s.getRange(addr).values=[headers,...rows];
  const tbl=s.tables.add(addr,true,title);
  tbl.style="TableStyleLight1";
  tbl.showFilterButton=true;
  const area=s.getRange("A2:"+last+end);
  area.format.font=font();
  area.format.wrapText=true;
  area.format.verticalAlignment="center";
  area.format.horizontalAlignment="center";
  area.format.borders={insideHorizontal:{style:"thin",color:"#DCE6EC"}};
  widths.forEach((w,i)=>{
    const a=s.getRange(col(i)+"1:"+col(i)+end);
    a.format.columnWidthPx=w;
    if(left.includes(i))s.getRange(col(i)+"2:"+col(i)+end).format.horizontalAlignment="left";
  });
  let prev=0;
  rows.forEach((v,i)=>{
    const row=s.getRange("A"+(i+2)+":"+last+(i+2));
    if(i>0&&v[0]!==rows[i-1][0])prev++;
    row.format.fill=prev%2?"#F2F6FA":"#FFFFFF";
    row.format.rowHeightPx=height(i,v);
  });
  const header=s.getRange("A1:"+last+"1");
  header.format.fill=color;header.format.font=font(10,"#FFFFFF",true);
  header.format.rowHeightPx=38;header.format.verticalAlignment="center";header.format.horizontalAlignment="center";
  s.freezePanes.freezeRows(1);
  checks[s.name]=[headers,...rows];
}
table(qs,"QueryPanel",navy,
 ["题号","扩检判断","原始咨询问题","标注数","前50命中","前100命中","前200命中","前200仍缺 ID","两路均无正分 ID","扩至200补回 ID","前500命中","前1000命中","全部正分命中","找齐所需深度","前50状态","前200状态"],
 qrows,[76,157,462,85,105,110,110,193,186,189,111,108,138,142,105,115],i=>heights[i],[2,7,8,9]);
let pos=2;
for(let i=0;i<zones.length;i++){
  const len=classification.filter(t=>t===i).length;
  if(len!==zones[i][2])throw new Error("group count "+i);
  const region=qs.getRange("B"+pos+":B"+(pos+len-1));
  region.format.fill=shades[i];region.format.font=font(10,accent[i],true);
  pos+=len;
}
table(rels,"TargetRanks",green,
 ["题号","法条 ID","原标注法条名称","原问名次","改写名次","较优名次","较优名次段","融合前十名次","题目扩检判断","原始咨询问题"],
 relrows,[74,94,391,108,108,108,155,144,154,450],(i,v)=>14+21*Math.max(lines(v[2],23),lines(v[9],27)),[2,9]);
rels.getRange("G2:G296").format.fill=shades[0];
rels.getRange("G2:G296").format.font=font(10,rust,true);
const report=[],types={C:"双路并集加融合前十",U:"双路直接并集",O:"仅原问",R:"仅改写",F:"融合前十"};
for(const cat of ["C","U","O","R","F"]){
  for(const [k,r] of Object.entries(summary.metrics[cat])){
    report.push([types[cat],Number(k)===55348?"全部正分":String(k),r.avg_size,r.macro,r.micro,r.full,r.part,r.zero,r.links,r.upper]);
  }
}
table(methods,"DepthRows",violet,["候选构成","每路深度","平均候选数","宏覆盖率","配对覆盖率","找齐题数","部分命中","零命中","命中配对","前十召回上限"],
 report,[198,124,128,110,117,108,103,99,109,144],()=>34,[0]);
methods.getRange("C2:C34").setNumberFormat("#,##0.0");
methods.getRange("D2:E34").setNumberFormat("0.00%");
methods.getRange("J2:J34").setNumberFormat("0.00%");
methods.getRange("F2:I34").setNumberFormat("#,##0");

main.showGridLines=false;
main.tabColor=navy;
const m=area=>main.getRange(area);
m("A1:J38").format.fill="#FFFFFF";
m("A1:J38").format.font=font(10);
m("A1:J38").format.rowHeightPx=31;
m("A1:J38").format.verticalAlignment="center";
[21,159,91,108,104,119,123,125,164,21].forEach((width,i)=>{m(col(i)+"1:"+col(i)+"38").format.columnWidthPx=width;});
function strip(address,text,size,fg,bg,bold=false){
  const span=m(address);
  span.merge();
  m(address.split(":")[0]).values=[[text]];
  span.format.font=font(size,fg,bold);
  span.format.fill=bg;
  span.format.horizontalAlignment="left";
}
function band(row,labels){
  const a=m("B"+row+":I"+row);
  a.values=[labels];a.format.font=font(10,"#FFFFFF",true);a.format.fill=navy;a.format.horizontalAlignment="center";
  a.format.rowHeightPx=35;
}
m("A1:J1").format.rowHeightPx=10;
strip("B2:I2","STARD 中文法条检索失败分布",18,ink,"#FFFFFF",true);
m("A2:J2").format.rowHeightPx=45;
strip("B3:I3","第一阶段   2026-12-14      上海     1,543 道题     2,717 个题目与法条配对     55,348 条法条     方案 V1.0",10,"#516976","#FFFFFF");
strip("B4:I4","每路从前 50 扩至前 200，新增 190 题找齐。另有 238 题即使查遍所有正分法条，答案仍不齐。",12,green,"#E3F3ED",true);
m("A4:J4").format.rowHeightPx=43;
strip("B5:I5","原问与改写分别取前 k 条，合并去重，再加入固定融合前十。下表衡量候选覆盖，不代表重排后的前十召回率。",10,ink,"#FFFFFF");
band(6,["每路深度","找齐","部分命中","零命中","命中配对","宏覆盖率","平均候选数","前十召回上限"]);
for(let i=0;i<8;i++){
  const line=i+7;
  const r=m("B"+line+":I"+line);
  r.formulas=[["B","F","G","H","I","D","C","J"].map(c=>"='方法对照'!"+c+(2+i))];
  r.format.horizontalAlignment="center";
  r.format.fill=i%2?"#EFF4F8":"#FFFFFF";
  if(i===2||i===4){r.format.fill="#E0F0ED";r.format.font=font(10,green,true);}
}
m("C7:F14").setNumberFormat("#,##0");
m("G7:G14").setNumberFormat("0.00%");m("I7:I14").setNumberFormat("0.00%");
m("H7:H14").setNumberFormat("#,##0.0");
strip("B15:I15","宏覆盖率为每题命中比例的均值。50 至 200 提升 11.36 个百分点，近重复题分组配对 95% 区间为 10.02 至 12.76 个百分点。",10,"#385169","#F4F7F9");
m("A16:J16").format.rowHeightPx=12;
strip("B17:I17","哪些题值得补检",13,ink,"#FFFFFF",true);
m("B18:D18").values=[["扩检判断","题数","占全体"]];
strip("E18:I18","判断依据与后续对照",10,"#FFFFFF",navy,true);
m("B18:D18").format.fill=navy;m("B18:D18").format.font=font(10,"#FFFFFF",true);m("B18:D18").format.horizontalAlignment="center";
for(let i=0;i<8;i++){
  const n=19+i;
  const block=m("B"+n+":D"+n);
  block.format.fill=shades[i];block.format.font=font(10,accent[i],true);
  block.format.horizontalAlignment="center";block.format.rowHeightPx=37;
  m("B"+n).values=[[zones[i][0]]];
  m("C"+n).formulas=[["=COUNTIF('逐题清单'!$B$2:$B$1544,B"+n+")"]];
  m("D"+n).formulas=[["=C"+n+"/$C$27"]];
  strip("E"+n+":I"+n,zones[i][1],10,ink,i%2?"#F4F7FA":"#FFFFFF");
}
m("B27").values=[["合计"]];
m("C27").formulas=[["=SUM(C19:C26)"]];
m("D27").formulas=[["=SUM(D19:D26)"]];
m("B27:D27").format.horizontalAlignment="center";m("B27:D27").format.fill="#EAF0F7";m("B27:D27").format.font=font(10,navy,true);
m("D19:D27").setNumberFormat("0.00%");m("C19:C27").setNumberFormat("#,##0");
strip("E27:I27","表内各行互斥。逐题清单按同一顺序列出全部题号，逐条名次按缺失原因排列。",10,ink,"#EAF0F7");
m("A28:J28").format.rowHeightPx=12;
strip("B29:I29","读表口径",13,ink,"#FFFFFF",true);
[
"逐题清单：前 50 等列是命中标注数。找齐所需深度是保留固定融合前十时，两路至少各取多少条才覆盖全部标注；空白表示无法找齐。",
"逐条名次：原问或改写名次为空表示该路没有正分，融合名次为空表示不在融合前十。无共同检索词只指固定分词与停用词规则下的结果。",
"方法对照：配对覆盖率以 2,717 个配对为分母。前十上限先对每题命中数封顶为 10，再除以该题标注数，最后在全部问题上取平均。",
"判断只用于离线分析，不是智能体可读的输入。不能由这些结果推断法律结论是否正确，也不能据此认定智能体优于其他检索器。",
"数据：oneal2000/STARD 版本 bae10e1f3586。上海计算输出 summary.json、cases.jsonl、targets.jsonl，已按原始标注独立复核。"
].forEach((v,i)=>strip("B"+(30+i)+":I"+(30+i),v,10,"#3C5267",i%2?"#FFFFFF":"#F4F7FA"));
wb.recalculate();
if(m("C27").values[0][0]!==1543 || m("C11").values[0][0]!==1022)throw Error("counts "+JSON.stringify(m("C27").values));
const ranges=["B2:I34","A1:I8","A1:I8","A1:J12"];
for(let i=0;i<names.length;i++){
  const sheet=wb.worksheets.getItem(names[i]);
  if(i){
    const matrix=checks[names[i]],area="A1:"+col(matrix[0].length-1)+matrix.length;
    if(JSON.stringify(sheet.getRange(area).values)!==JSON.stringify(matrix))throw Error("contents "+i);
  }
  const review=await wb.inspect({kind:"table",range:names[i]+"!"+ranges[i],include:"values,formulas",tableMaxRows:40,tableMaxCols:12});
  if(/#(?:REF!|DIV\/0!|VALUE!|NAME\?|N\/A)/.test(review.ndjson))throw Error("formula "+i);
  const png=await wb.render({sheetName:names[i],range:ranges[i],scale:1,format:"png"});
  await fs.writeFile("sheet"+i+".png",new Uint8Array(await png.arrayBuffer()));
}
const dir="../outputs/STARD-1543-V1";
await fs.mkdir(dir,{recursive:true});
const file=await SpreadsheetFile.exportXlsx(wb);
await file.save(dir+"/第一阶段-1543题扩检与补检清单.xlsx");
console.log("exported",qrows.length,relrows.length,report.length);
