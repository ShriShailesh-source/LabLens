export const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'
export type EvaluationMode='deterministic'|'semantic'|'hybrid'
export type Finding = {type:string;field?:string;severity:string;message:string;evidence:unknown;source?:string;sources?:string[];confidence?:number;semantic_corroboration?:Finding}
export type SemanticEvidence = {response_evidence:string;reference_evidence:string;explanation:string}
export type SemanticDimension = {score:number;confidence:number;explanation:string;evidence:SemanticEvidence[]}
export type SemanticAssessment = {
  method:string;method_type:'semantic';overall_score:number;human_review_required:boolean
  dimensions:Record<string,SemanticDimension>;findings:Finding[];limitations:string[]
}
export type CaseResult = {
  case_id:string;category:string;severity:string;input:string;expected_output:string;response:string
  passed:boolean;overall_score:number;human_review_required:boolean;findings:Finding[];method:string;method_type?:string
  deterministic_findings?:Finding[];semantic_findings?:Finding[];semantic?:SemanticAssessment;score_formula?:string;limitations:string[]
}
export type Summary = {
  total:number;passed:number;failed:number;pass_rate:number;failure_rate:number;overall_score:number
  evaluation_mode?:EvaluationMode;evaluator_methods?:string[]
  by_category:Record<string,{total:number;passed:number;failed:number;pass_rate:number;overall_score?:number}>
  dimension_scores?:Record<string,{score:number;confidence:number}>
}
export type Run = {id:number;model_name:string;dataset_name:string;score:number;evaluation_mode:EvaluationMode;evaluator_method:string;summary:Summary;results:CaseResult[];created_at:string}
export type TestCase = {id:string;input:string;expected_output:string;category:string;severity:string;criteria:string[];context?:string}
export type Dataset = {id:number|null;name:string;description:string;cases:TestCase[]}
export type Comparison = {
  regression_count:number;improvement_count:number;regressions:string[];improvements:string[];overall_score_difference:number
  dimension_differences:Record<string,{score_a:number;score_b:number;difference:number}>
  case_differences:{case_id:string;change:string;response_a:string|null;response_b:string|null;findings_a:Finding[];findings_b:Finding[]}[]
  summary_a:{total:number;passed:number;pass_rate:number;overall_score:number};summary_b:{total:number;passed:number;pass_rate:number;overall_score:number}
}
export type CompareResponse = {model_a:string;model_b:string;comparison:Comparison;evaluation_a:Run;evaluation_b:Run}
export type EvaluatorStatus = {modes:EvaluationMode[];semantic_available:boolean;provider:{provider:string;configured:boolean;model:string|null;timeout_seconds:number;missing_settings:string[];configuration_error:string|null};limitations:string}
export type DashboardSummary = {
  total_test_cases:number;total_runs:number;overall_score:number|null;latest_summary:Summary|null
  recent_runs:Run[];categories:string[];limitations:string
}
export type BenchmarkMetrics = {
  overall:{accuracy:number;precision:number;recall:number;f1:number;false_positive_rate:number;false_negative_rate:number;confusion_matrix:Record<string,number>;count:number}
  per_category:Record<string,{accuracy:number;precision:number;recall:number;f1:number;false_positive_rate:number;false_negative_rate:number;confusion_matrix:Record<string,number>;count:number;finding_agreement:{matched:number;label_decisions:number;agreement_rate:number}}>
  macro_category_average:Record<string,number>;micro_finding_average:BenchmarkMetrics['overall']
  finding_agreement:{matched:number;label_decisions:number;agreement_rate:number}
}
export type BenchmarkInfo={version:string;title:string;case_count:number;categories:{id:string;description:string}[];labeling_methodology:string;evaluation_modes:EvaluationMode[];clinical_validity:string}
export type BenchmarkRun={id:number;dataset_version:string;evaluator_version:string;provider:string;provider_model:string;mode:EvaluationMode;repeat_count:number;run_timestamp:string;metrics:BenchmarkMetrics;results:unknown[];consistency:{repeat_count:number;mean_score:number;score_stddev_mean:number;score_min:number;score_max:number;finding_agreement_mean:number;pass_consistency_mean:number;cases:unknown[];interpretation:string}}

export async function api<T>(path:string,init?:RequestInit):Promise<T>{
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
