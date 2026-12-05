import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import Benchmarking from './Benchmarking'

const overall={accuracy:.8,precision:.75,recall:.6,f1:.6667,false_positive_rate:.2,false_negative_rate:.4,confusion_matrix:{true_positive:3,false_positive:1,false_negative:2,true_negative:4},count:10}
const category={...overall,count:10,finding_agreement:{matched:6,label_decisions:8,agreement_rate:.75}}
const run={id:1,dataset_version:'2.1.0',evaluator_version:'lablens-evaluators-2.1.0',provider:'local',provider_model:'none',mode:'deterministic',repeat_count:2,run_timestamp:'2026-12-05T00:00:00Z',metrics:{overall,per_category:{correct_factual_response:category},macro_category_average:{accuracy:.8,precision:.75,recall:.6,f1:.6667,false_positive_rate:.2,false_negative_rate:.4},micro_finding_average:overall,finding_agreement:{matched:6,label_decisions:8,agreement_rate:.75},dataset_size:120,evaluated_cases:120},results:[],consistency:{repeat_count:2,mean_score:84,score_stddev_mean:0,score_min:70,score_max:100,finding_agreement_mean:1,pass_consistency_mean:1,cases:[],interpretation:'Stability only.'}}
let fetchMock:ReturnType<typeof vi.fn>

function setup(){
 fetchMock=vi.fn(async(input:RequestInfo|URL,init?:RequestInit)=>{
   const url=String(input);let body:unknown={}
   if(url.endsWith('/api/v1/benchmarks'))body={version:'2.1.0',title:'Synthetic benchmark',case_count:120,categories:[{id:'correct_factual_response',description:'Fictional cases'}],labeling_methodology:'Human-assigned fixture labels.',evaluation_modes:['deterministic','semantic','hybrid'],clinical_validity:'not_assessed'}
   else if(url.endsWith('/api/v1/benchmarks/runs')&&init?.method==='POST')body=run
   else if(url.endsWith('/api/v1/benchmarks/runs'))body=[run]
   return {ok:true,status:200,json:async()=>body}
 });vi.stubGlobal('fetch',fetchMock)
}
afterEach(()=>{cleanup();vi.unstubAllGlobals()})

describe('benchmark dashboard',()=>{
 it('shows benchmark versions, metrics, confusion counts, and repeat consistency',async()=>{
   setup();render(<Benchmarking/>)
   expect(await screen.findByText('v2.1.0')).toBeInTheDocument()
   expect(screen.getByText('120')).toBeInTheDocument()
   expect(screen.getByText('False positives')).toBeInTheDocument()
   expect(screen.getByText('Modes tested')).toBeInTheDocument()
   expect(screen.getByText('Repeated-run consistency')).toBeInTheDocument()
   expect(screen.getByText(/not assessed/i)).toBeInTheDocument()
 })
 it('submits the selected mode and configurable repeat count',async()=>{
   setup();render(<Benchmarking/>)
   fireEvent.change(await screen.findByLabelText('Evaluator mode'),{target:{value:'hybrid'}})
   fireEvent.change(screen.getByLabelText('Repeat count'),{target:{value:'3'}})
   fireEvent.change(screen.getByLabelText('Case IDs (optional, comma separated)'),{target:{value:'B21-01-01'}})
   fireEvent.click(screen.getByRole('button',{name:/Run benchmark/}))
   await waitFor(()=>expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining('/api/v1/benchmarks/runs'),expect.objectContaining({method:'POST',body:JSON.stringify({mode:'hybrid',repeat_count:3,case_ids:['B21-01-01']})})))
 })
})
