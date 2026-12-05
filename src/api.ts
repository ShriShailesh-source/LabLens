export const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

export type Finding = { type:string; field?:string; severity:string; message:string; evidence:unknown }
export type CaseResult = {
  case_id:string; category:string; severity:string; input:string; expected_output:string; response:string
  passed:boolean; human_review_required:boolean; findings:Finding[]; method:string; method_type?:string; limitations:string[]
}
export type Summary = {
  total:number; passed:number; failed:number; pass_rate:number; failure_rate:number
  by_category:Record<string,{total:number;passed:number;failed:number;pass_rate:number}>
}
export type Run = {id:number; model_name:string; dataset_name:string; score:number; summary:Summary; results:CaseResult[]; created_at:string}
export type TestCase = {id:string;input:string;expected_output:string;category:string;severity:string;criteria:string[];context?:string}
export type Dataset = {id:number|null;name:string;description:string;cases:TestCase[]}
export type Comparison = {
  regression_count:number;improvement_count:number;regressions:string[];improvements:string[]
  case_differences:{case_id:string;change:string;response_a:string|null;response_b:string|null;findings_a:Finding[];findings_b:Finding[]}[]
  summary_a:{total:number;passed:number;pass_rate:number};summary_b:{total:number;passed:number;pass_rate:number}
}
export type CompareResponse = {model_a:string;model_b:string;comparison:Comparison;evaluation_a:Run;evaluation_b:Run}
export type DashboardSummary = {
  total_test_cases:number;total_runs:number;overall_score:number|null;latest_summary:Summary|null
  recent_runs:Run[];categories:string[];limitations:string
}

export async function api<T>(path:string, init?:RequestInit):Promise<T>{
  const response=await fetch(`${API}${path}`,{
    ...init,
    headers:{...(init?.body?{'Content-Type':'application/json'}:{}),...init?.headers},
  })
  if(!response.ok){
    let message=`API request failed (${response.status})`
    try{const detail=await response.json();message=typeof detail.detail==='string'?detail.detail:JSON.stringify(detail.detail??detail)}catch{/* keep status fallback */}
    throw new Error(message)
  }
  return response.json()
}
