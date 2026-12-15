import fs from "node:fs/promises";
import { Workbook, SpreadsheetFile } from "@oai/artifact-tool";
const rows=JSON.parse(await fs.readFile("rows.json","utf8"));
const wb=Workbook.create();
const pages=[["单标注题","single","SingleGold","#19446B"],["多标注题明细","multiple","MultipleGold","#13675D"]];
const headers=["题号","咨询原题（STARD train）","法条 ID","原标注法条名称"];
function lines(v,n){
  return v.split("\n").reduce((count,part)=>count+Math.max(1,Math.ceil([...part].reduce((a,c)=>a+(c.charCodeAt(0)<128?.65:1),0)/n)),0)
}
for(const [name,tag,tableName,color] of pages){
  const s=wb.worksheets.add(name);
  s.showGridLines=false;
  s.tabColor=color;
  const data=rows[tag], end=data.length+1;
  const region="A1:D"+end;
  s.getRange(region).values=[headers,...data];
  const table=s.tables.add(region,true,tableName);
  table.style="TableStyleLight1";
  table.showFilterButton=true;
  const font={name:"Microsoft YaHei",size:10,color:"#16283B"};
  const all=s.getRange("A2:D"+end);
  all.format.font=font;
  all.format.wrapText=true;
  all.format.verticalAlignment="center";
  all.format.horizontalAlignment="left";
  all.format.borders={insideHorizontal:{style:"thin",color:"#DCE4EA"}};
  for (const [k,width] of Object.entries({A:84,B:535,C:105,D:440})){
    s.getRange(k+"1:"+k+end).format.columnWidthPx=width;
  }
  for (const c of ["A","C"]){
    const ids=s.getRange(c+"2:"+c+end);
    ids.setNumberFormat("@");
    ids.format.horizontalAlignment="center";
    ids.format.font={...font,color,bold:true};
  }
  const head=s.getRange("A1:D1");
  head.format.fill=color;
  head.format.font={...font,size:11,color:"#FFFFFF",bold:true};
  head.format.verticalAlignment="center";
  head.format.horizontalAlignment="center";
  head.format.rowHeightPx=38;
  let tint=false;
  for(let i=0;i<data.length;i++){
    const [id,q,,law]=data[i], j=i+2;
    if(i && data[i-1][0]!==id)tint=!tint;
    const row=s.getRange("A"+j+":D"+j);
    row.format.fill=tint?(tag==="single"?"#EEF5FA":"#ECF6F2"):"#FFFFFF";
    row.format.rowHeightPx=20*Math.max(lines(q,32),lines(law,26))+15;
  }
  s.freezePanes.freezeRows(1);
}
wb.recalculate();
for (const [name,tag] of pages){
  const s=wb.worksheets.getItem(name);
  const inputs=s.getRange("A2:D"+(rows[tag].length+1)).values;
  if(JSON.stringify(inputs)!==JSON.stringify(rows[tag]))throw Error("cells "+tag);
  const p=await wb.inspect({kind:"table",range:name+"!A1:D3",include:"values,formulas",tableMaxRows:3,tableMaxCols:4});
  if(/#(?:REF!|DIV\/0!|VALUE!|NAME\?|N\/A)/.test(p.ndjson))throw Error(tag);
  const png=await wb.render({sheetName:name,range:"A1:D8",scale:1,format:"png"});
  await fs.writeFile(tag+".png",new Uint8Array(await png.arrayBuffer()));
  console.log(name,inputs.length,"checked");
}
const dir="../outputs/STARD-20261213";
await fs.mkdir(dir,{recursive:true});
const file=await SpreadsheetFile.exportXlsx(wb);
await file.save(dir+"/STARD法条检索参考答案.xlsx");
