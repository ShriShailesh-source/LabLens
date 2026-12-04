export const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'
export type Summary = { total:number; passed:number; failed:number; pass_rate:number; by_category:Record<string,{total:number;passed:number;failed:number;pass_rate:number}> }
export type Run = {id:number; model_name:string; dataset_name:string; score:number; summary:Summary; results:CaseResult[]; created_at:string}
export type CaseResult = {case_id:string;category:string;severity:string;input:string;expected_output:string;response:string;passed:boolean;human_review_required:boolean;findings:{type:string;severity:string;message:string;evidence:unknown}[];method:string;limitations:string[]}
export async function api<T>(path:string):Promise<T>{const res=await fetch(`${API}${path}`); if(!res.ok) throw new Error(`API ${res.status}`); return res.json()}
