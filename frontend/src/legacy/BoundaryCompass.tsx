import { arc, pie } from "d3";
import { Check, X, Lightbulb } from "lucide-react";
import type { CaseBoundaryState } from "../state/boundaryState";
import { OccurrenceHex } from "../views/petal-graph/OccurrenceHex";

/** Counts encode human decisions. Equal action sectors carry no inference score. */
export function BoundaryCompass({state,label,counts=[0,0,0,0],approveDisabled,exceptionDisabled,teachDisabled,onApprove,onException,onTeach}:{
  state:CaseBoundaryState|null;label:string;counts?:number[];approveDisabled:boolean;exceptionDisabled:boolean;teachDisabled:boolean;
  onApprove:()=>void;onException:(element:HTMLElement)=>void;onTeach:(element:HTMLElement)=>void;
}){
  const sectors=[{name:"Approve Scope",label:"Approve Scope",icon:<Check size={21} />,color:"#477f91",disabled:approveDisabled,action:()=>onApprove()},
    {name:"Mark selected as exception",label:"Mark Exception",icon:<X size={21} />,color:"#aa6770",disabled:exceptionDisabled,action:(element:HTMLElement)=>onException(element)},
    {name:"Teach Next",label:"Teach Next",icon:<Lightbulb size={21} />,color:"#9d875c",disabled:teachDisabled,action:(element:HTMLElement)=>onTeach(element)}];
  const shape=arc<unknown>().innerRadius(62).outerRadius(94).cornerRadius(4);
  const composition=pie<number>().sort(null)(counts);
  return <div data-testid="boundary-compass" className="mx-auto w-full max-w-[280px]">
    <svg viewBox="0 0 280 228" className="w-full" aria-label="Boundary Dial; composition arcs count human decisions">
      <g transform="translate(140 106)">
        <circle r="54" fill="#f6f9fb" stroke="#d8e2e9"/>
        {composition.map((segment,i)=><path key={i} d={arc<typeof segment>().innerRadius(43).outerRadius(50)(segment)??""} fill={["#176ca6","#b73742","#64748b","#e2e8f0"][i]}><title>{["Included","Excluded","Deferred","Undecided"][i]}: {counts[i]}</title></path>)}
        <OccurrenceHex radius={22} state={state??{membership:"undecided",teachingLabel:null}} selected/>
        {sectors.map((sector,i)=>{
          const start=-Math.PI/3+i*2*Math.PI/3,end=start+2*Math.PI/3-.08;
          const angle=(start+end)/2,x=Math.sin(angle)*79,y=-Math.cos(angle)*79;
          return <g key={sector.name} opacity={sector.disabled?.3:1} className={sector.disabled?"":"cursor-pointer"} onClick={event=>{if(!sector.disabled)sector.action(event.currentTarget.ownerSVGElement!.parentElement!);}}>
            <title>{sector.name==="Approve Scope"?"Preview and confirm proposed-inside undecided cases only":sector.name==="Mark selected as exception"?"Human exclusion only; does not add counterexample teaching":"Optional: inspect an informative teaching case"}</title>
            <path d={shape({startAngle:start,endAngle:end})??""} fill={sector.color} fillOpacity=".14" stroke={sector.color}/>
            <foreignObject x={x-22} y={y-22} width="44" height="44"><button type="button" aria-label={sector.name} disabled={sector.disabled} style={{color:sector.color}} className="grid h-full w-full place-items-center bg-transparent focus-visible:outline focus-visible:outline-2" onClick={event=>{event.stopPropagation();sector.action(event.currentTarget);}}>{sector.icon}</button></foreignObject>
          </g>;
        })}
        <text y="-100" textAnchor="middle" fontSize="10" fontWeight="700" fill="#477f91">Approve Scope</text>
        <text x="102" y="70" textAnchor="middle" fontSize="9" fontWeight="700" fill="#aa6770">Mark Exception</text>
        <text x="-102" y="70" textAnchor="middle" fontSize="9" fontWeight="700" fill="#9d875c">Teach Next</text>
      </g>
      <text x="140" y="220" textAnchor="middle" fontSize="9" fill="#597180">{label.slice(0,38)}</text>
    </svg>
  </div>;
}
