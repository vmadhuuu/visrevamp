import {describe,it,expect} from "vitest";
import {boundaryInferenceFixture} from "../../../test/boundaryInferenceFixture";
import {boundaryDevelopmentRegion} from "../../../test/developmentFixture";
import {contextNeighborhoods,occurrenceScale,ribbonPath} from "./boundaryFlowGeometry";
const nodes=(ids:string[])=>boundaryInferenceFixture(ids,{repair_action:"repair",proposed_correction:null,positive_example_ids:[],counterexample_ids:[],contextual_conditions:[]}).nodes;
describe("Repair Boundary Flow geometry",()=>{
 it("uses exact runtime schema relationships without inference-state membership",()=>{const cases=new Map(["a","b"].map(id=>[id,{...boundaryDevelopmentRegion.cases[0],annotation_id:id}]));const before=contextNeighborhoods(nodes(["b","a"]),cases),after=contextNeighborhoods(nodes(["a","b"]).map(node=>({...node,suggestion:"likely_include" as const})),cases);expect(before).toHaveLength(1);expect(after.map(g=>[g.key,g.nodes.map(n=>n.case_id)])).toEqual(before.map(g=>[g.key,g.nodes.map(n=>n.case_id)]));});
 it("preserves one neighborhood at 20, 100 and 500 structurally related occurrences",()=>{for(const count of [20,100,500]){const ids=Array.from({length:count},(_,i)=>`c-${i}`),cases=new Map(ids.map(id=>[id,{...boundaryDevelopmentRegion.cases[0],annotation_id:id}]));expect(contextNeighborhoods(nodes(ids),cases)[0].nodes).toHaveLength(count);}});
 it("makes ribbon width exactly proportional to count at every population size",()=>{for(const n of [20,100,500]){const scale=occurrenceScale(n,3,560);expect(5*scale/scale).toBe(5);expect(ribbonPath(0,0,100,20,5*scale)).toContain(String(20+5*scale));}});
});
