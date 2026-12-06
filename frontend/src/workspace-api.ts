export type Org = {id: string; name: string; slug: string; industry: string; cloud_allowed: boolean}
export type User = {id: string; email: string; display_name: string}
export type Member = {id: string; user: User; role: string; active: boolean}
export type Me = {user: User; csrf_token: string; expires_at: number; memberships: {id: string; role: string; organization: Org}[]}
export type Employee = {id: string; name: string; job_title: string; user_id?: string; office_id: string | null; shared: Record<string,string>; private?: Record<string,string>}
export type Profile = {organization: Org; version: number; shared: Record<string,string>; private?: Record<string,string>; can_manage: boolean;
  employees: Employee[]; offices: {id: string; label: string; official_address: string}[]; registration_evidence: {id: string; status: string}[]}
export type Party = {id: string; side: string; organization: Org; accepted: boolean; can_manage: boolean; cloud_allowed: boolean;
  assignments: {id: string; user_id: string; role: string; display_name: string}[]}
export type Contract = {id: string; title: string; category: string; project_site: string; avatar_id: string; avatar_color: string; state: string; cloud_allowed: boolean; parties: Party[]}

let csrf = ''
export const setCsrf = (value: string) => { csrf = value }
export async function uploadRegistration(orgId: string, file: File): Promise<void> {
  const response = await fetch(`/api/v1/organizations/${orgId}/registration-evidence?filename=${encodeURIComponent(file.name)}`, {
    method: 'POST', credentials: 'same-origin', headers: {'X-CSRF-Token': csrf, 'Content-Type': 'application/octet-stream'}, body: file})
  if (!response.ok) {const body = await response.json().catch(() => null); throw new WorkspaceError(response.status,body?.error?.message || 'Upload failed.')}
}
export function uploadSource<T>(contractId:string, params:Record<string,string>, file:File, key:string, progress:(loaded:number,total:number)=>void):Promise<T> {
  return new Promise((resolve,reject) => {
    const xhr=new XMLHttpRequest()
    xhr.open('POST',`/api/v1/contracts/${contractId}/documents?${new URLSearchParams(params)}`)
    xhr.setRequestHeader('X-CSRF-Token',csrf)
    xhr.setRequestHeader('Idempotency-Key',key)
    xhr.setRequestHeader('Content-Type','application/octet-stream')
    xhr.upload.onprogress=e=>{if(e.lengthComputable)progress(e.loaded,e.total)}
    xhr.timeout=120000
    xhr.ontimeout=()=>reject(new Error('Upload timed out. Retry to check whether the original was saved.'))
    xhr.onabort=()=>reject(new Error('Upload was cancelled.'))
    xhr.onerror=()=>reject(new Error('Upload connection failed. Retry with the same file.'))
    xhr.onload=()=>{let body;try{body=JSON.parse(xhr.responseText)}catch{reject(new Error('Unreadable upload response.'));return}
      if(xhr.status>=200 && xhr.status<300)resolve(body as T)
      else{if(xhr.status===401)window.dispatchEvent(new Event('pg-session-expired'));reject(new WorkspaceError(xhr.status,body?.error?.message || 'Upload failed.'))}}
    xhr.send(file)
  })
}
export class WorkspaceError extends Error { constructor(public status: number, message: string) { super(message) } }
export async function call<T>(path: string, method = 'GET', data?: unknown, signal?: AbortSignal): Promise<T> {
  let response: Response
  try { response = await fetch('/api/v1' + path, {method, credentials: 'same-origin', signal,
    headers: {'Content-Type': 'application/json', ...(method !== 'GET' ? {'X-CSRF-Token': csrf} : {})},
    ...(data === undefined ? {} : {body: JSON.stringify(data)})}) }
  catch (error) { if (signal?.aborted) throw error; throw new WorkspaceError(0, 'Cannot reach the local server. Please retry.') }
  const body = await response.json().catch(() => null)
  if (!response.ok) {
    if (response.status === 401 && path !== '/auth/login') window.dispatchEvent(new Event('pg-session-expired'))
    throw new WorkspaceError(response.status, body?.error?.message || 'Request failed. Please retry.')
  }
  return body as T
}
