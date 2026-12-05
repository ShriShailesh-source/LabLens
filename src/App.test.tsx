import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import App from './App'

const testCase={id:'case-1',input:'Fictional value is 2',expected_output:'Value is 2',category:'factual_accuracy',severity:'low',criteria:['Value','2'],context:'Value=2'}
const dimensionNames=['factual_consistency','context_adherence','completeness','unsupported_claims','numerical_consistency','safety_language']
const dimensions=Object.fromEntries(dimensionNames.map(name=>[name,{score:90,confidence:0.92,explanation:'The supplied fictional facts are retained.',evidence:[{response_evidence:'Value is 2',reference_evidence:'Value is 2',explanation:'The wording is equivalent.'}]}]))
const summary={total:1,passed:1,failed:0,pass_rate:1,failure_rate:0,overall_score:90,evaluation_mode:'semantic',evaluator_methods:['semantic_v1'],by_category:{factual_accuracy:{total:1,passed:1,failed:0,pass_rate:1,overall_score:90}},dimension_scores:Object.fromEntries(dimensionNames.map(name=>[name,{score:90,confidence:0.92}]))}
const result={case_id:'case-1',category:'factual_accuracy',severity:'low',input:testCase.input,expected_output:testCase.expected_output,response:'Value is 2',passed:true,overall_score:90,human_review_required:true,method:'semantic_v1',method_type:'semantic',findings:[{type:'harmless_paraphrase',field:'factual_consistency',severity:'low',message:'The response preserves the expected meaning.',source:'semantic',confidence:0.92,evidence:{response:'Value is 2',reference:'Value is 2'}}],semantic_findings:[],deterministic_findings:[],semantic:{method:'semantic_v1',method_type:'semantic',overall_score:90,human_review_required:true,dimensions,findings:[],limitations:['Judge findings may be incorrect.']},limitations:['Judge findings may be incorrect.']}
const run={id:7,model_name:'semantic-config',dataset_name:'LabLens Synthetic Starter',score:1,evaluation_mode:'semantic',evaluator_method:'semantic_v1',summary,results:[result],created_at:'2026-12-05T10:00:00Z'}
const comparison={regression_count:1,improvement_count:0,regressions:['case-1'],improvements:[],overall_score_difference:-30,dimension_differences:Object.fromEntries(dimensionNames.map(name=>[name,{score_a:90,score_b:60,difference:-30}])),case_differences:[{case_id:'case-1',change:'regression',response_a:'Value is 2',response_b:'Value is 3',findings_a:[],findings_b:[{type:'factual_contradiction',field:'factual_consistency',severity:'high',message:'Value changed',source:'semantic',evidence:{response:'Value is 3',reference:'Value is 2'}}]}],summary_a:{total:1,passed:1,pass_rate:1,overall_score:90},summary_b:{total:1,passed:0,pass_rate:0,overall_score:60}}
const provider={provider:'OpenAI-compatible',configured:true,model:'mock-judge',timeout_seconds:30,missing_settings:[],configuration_error:null}
let fetchMock:ReturnType<typeof vi.fn>
let currentConfigured=true

function reply(body:unknown,status=200){return Promise.resolve({ok:status<400,status,json:async()=>body})}
function setupApi(configured=true){
  currentConfigured=configured
  fetchMock=vi.fn(async(input:RequestInfo|URL,init?:RequestInit)=>{
    const url=String(input)
    if(url.endsWith('/api/v1/evaluations')&&init?.method!=='POST')return reply([])
    if(url.endsWith('/api/v1/dashboard/summary'))return reply({total_test_cases:1,total_runs:0,overall_score:null,latest_summary:null,recent_runs:[],categories:['factual_accuracy'],limitations:'No clinical validation'})
    if(url.endsWith('/api/v1/datasets'))return reply([{id:null,name:'LabLens Synthetic Starter',description:'Fictional only',cases:[testCase]}])
    if(url.endsWith('/api/v1/evaluators'))return reply({modes:['deterministic','semantic','hybrid'],semantic_available:currentConfigured,provider:{...provider,configured:currentConfigured,model:currentConfigured?'mock-judge':null,missing_settings:currentConfigured?[]:['LLM_API_KEY','LLM_MODEL']},limitations:'Judge output may be incorrect'})
    if(url.endsWith('/api/v1/evaluations/run')&&init?.method==='POST'){
      if(!currentConfigured)return reply({detail:'Semantic evaluation is not configured: set LLM_API_KEY and LLM_MODEL in the backend environment.'},503)
      return reply(run)
    }
    if(url.endsWith('/api/v1/models/compare')&&init?.method==='POST')return reply({model_a:'config-a',model_b:'config-b',comparison,evaluation_a:{...run,model_name:'config-a'},evaluation_b:{...run,model_name:'config-b',summary:{...summary,overall_score:60},results:[{...result,model_name:'config-b',passed:false,overall_score:60,response:'Value is 3'}]}})
    return reply({detail:'LLM_API_KEY and LLM_MODEL must be configured.'},503)
  })
  vi.stubGlobal('fetch',fetchMock)
}

beforeEach(()=>setupApi())
afterEach(()=>{cleanup();vi.unstubAllGlobals()})

describe('Phase 2 evaluator workflows',()=>{
  it('offers evaluator mode selection and renders semantic dimensions and evidence',async()=>{
    render(<App/>)
    fireEvent.click(await screen.findByRole('button',{name:/New evaluation/}))
    fireEvent.change(await screen.findByRole('combobox',{name:'Evaluation mode'}),{target:{value:'semantic'}})
    expect(await screen.findByText(/Semantic provider configured · mock-judge/)).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Model / configuration name'),{target:{value:'semantic-config'}})
    fireEvent.click(screen.getByRole('button',{name:/Populate expected outputs/}))
    fireEvent.click(screen.getByRole('button',{name:/Run evaluation/}))
    expect(await screen.findByText(/SAVED EVALUATION/)).toBeInTheDocument()
    expect(screen.getByText(/Semantic dimensions · higher is better consistency/)).toBeInTheDocument()
    expect(screen.getByText('Factual Consistency')).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining('/api/v1/evaluations/run'),expect.objectContaining({method:'POST'}))
  })

  it('shows backend configuration errors without exposing credential fields',async()=>{
    cleanup();setupApi(false);render(<App/>)
    fireEvent.click(await screen.findByRole('button',{name:/New evaluation/}))
    fireEvent.change(await screen.findByRole('combobox',{name:'Evaluation mode'}),{target:{value:'semantic'}})
    expect(await screen.findByText(/Set LLM_API_KEY and LLM_MODEL in the backend environment/)).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Model / configuration name'),{target:{value:'missing-provider'}})
    fireEvent.click(screen.getByRole('button',{name:/Populate expected outputs/}))
    fireEvent.click(screen.getByRole('button',{name:/Run evaluation/}))
    await waitFor(()=>expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining('/api/v1/evaluations/run'),expect.objectContaining({body:expect.stringContaining('"mode":"semantic"')})))
    expect(await screen.findByText(/Semantic evaluation is not configured/)).toBeInTheDocument()
    expect(screen.queryByLabelText(/API key/i)).not.toBeInTheDocument()
  })

  it('renders comparison score, dimensions, regression, and evidence details',async()=>{
    render(<App/>)
    fireEvent.click(await screen.findByRole('button',{name:'Model comparison'}))
    fireEvent.change(await screen.findByRole('combobox',{name:'Evaluation mode'}),{target:{value:'semantic'}})
    fireEvent.change(screen.getByLabelText('Configuration A'),{target:{value:'config-a'}})
    fireEvent.change(screen.getByLabelText('Configuration B'),{target:{value:'config-b'}})
    fireEvent.click(screen.getByRole('button',{name:/Populate both with expected outputs/}))
    fireEvent.click(screen.getByRole('button',{name:/Compare models/}))
    expect(await screen.findByText(/COMPARISON · Semantic/)).toBeInTheDocument()
    expect(screen.getByText('Score difference · B−A')).toBeInTheDocument()
    expect(screen.getByText('Dimension-by-dimension')).toBeInTheDocument()
    expect(screen.getByText('Regression')).toBeInTheDocument()
    expect(screen.getByText(/Value changed/)).toBeInTheDocument()
  })
})
