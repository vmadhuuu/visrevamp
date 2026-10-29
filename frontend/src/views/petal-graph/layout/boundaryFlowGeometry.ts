import { path } from "d3";
import type { AnnotationCase, BoundaryInferenceNode } from "../../../types";
export type ContextNeighborhood={key:string;label:string;relationship:string;nodes:BoundaryInferenceNode[]};
/** Exact runtime schema equality; no inference label, score or visual position participates. */
export function contextNeighborhoods(nodes:BoundaryInferenceNode[],cases:Map<string,AnnotationCase>){
  const buckets=new Map<string,ContextNeighborhood>();
  for(const node of [...nodes].sort((a,b)=>a.case_id.localeCompare(b.case_id))){
    const item=cases.get(node.case_id),header=typeof item?.column_context.header==="string"?item.column_context.header:"";
    const headers=Array.isArray(item?.table_context.headers)?item.table_context.headers.map(String):[];
    const hasSchema=Boolean(header.trim()||headers.some(value=>value.trim()));
    const key=hasSchema?JSON.stringify(["schema",item?.dataset_id??"",header,headers]):JSON.stringify(["source",item?.dataset_id??"",item?.table_id||node.case_id]);
    const context=hasSchema?[header,...headers.filter(value=>value!==header)].filter(Boolean).slice(0,3).join(" · "):item?.table_id||"Context unavailable";
    const group=buckets.get(key)??{key,label:`${item?.dataset_id?`${item.dataset_id} · `:""}${context}`,relationship:hasSchema?"Same dataset, target header and ordered table schema. Row meaning may differ.":item?.table_id?"Same source table; schema context is unavailable.":"No contextual relationship available; separate occurrence.",nodes:[]};
    group.nodes.push(node);buckets.set(key,group);
  }
  return [...buckets.values()].sort((a,b)=>a.key.localeCompare(b.key));
}
export function occurrenceHexPolygon(x:number,y:number,radius:number){return Array.from({length:6},(_,i)=>{const angle=Math.PI/6+i*Math.PI/3;return `${x+radius*Math.cos(angle)},${y+radius*Math.sin(angle)}`;}).join(" ");}
export function ribbonPath(x0:number,y0:number,x1:number,y1:number,width:number){const p=path(),mid=(x0+x1)/2;p.moveTo(x0,y0);p.bezierCurveTo(mid,y0,mid,y1,x1,y1);p.lineTo(x1,y1+width);p.bezierCurveTo(mid,y1+width,mid,y0+width,x0,y0+width);p.closePath();return p.toString();}
export function occurrenceScale(population:number,neighborhoods:number,height:number){return (height-150-neighborhoods*14)/Math.max(1,population);}
