import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'

export const apiBase = (import.meta.env.VITE_API_BASE || '/api/v1').replace(/\/+$/, '')
export const sessionExpired = 'accessgrid:session-expired'
export class ApiError extends Error {
  constructor(readonly status:number, readonly code:string, message:string, readonly details?:unknown, readonly requestId?:string) { super(message); this.name = 'ApiError' }
}
const messages:Record<number,string> = {401:'Sign in to continue.',403:'You don’t have permission for this action.',404:'This record was not found.',409:'This action conflicts with the current record state.',422:'Check the information you entered.',429:'Too many requests. Wait a moment and try again.',500:'The civic service could not respond. Try again later.',502:'The civic service is unavailable.',503:'The civic service is unavailable.'}
export function endpoint(path:string, params:Record<string,string|number|boolean|null|undefined> = {}) {
  const query = new URLSearchParams()
  for (const [key,value] of Object.entries(params)) if (value !== undefined && value !== null && value !== '') query.set(key,String(value))
  return query.size ? `${path}?${query}` : path
}
async function request<T>(path:string, options: {method?:string;body?:unknown;blob?:boolean;signal?:AbortSignal;csrf?:string;notify?:boolean} = {}):Promise<T> {
  const {method='GET',body,blob,signal,csrf,notify=true} = options
  const headers = new Headers({Accept:blob?'application/pdf':'application/json'})
  if (csrf) headers.set('X-CSRF-Token',csrf)
  if (body !== undefined && !(body instanceof FormData)) headers.set('Content-Type','application/json')
  let response:Response
  try { response = await fetch(`${apiBase}${path}`, {method,credentials:'include',headers,signal,body:body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body)}) }
  catch (error) { if (signal?.aborted) throw error; throw new ApiError(0,'NETWORK','The civic service could not be reached. Try again later.') }
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    if (response.status === 401 && notify) window.dispatchEvent(new Event(sessionExpired))
    const issue = payload?.error
    throw new ApiError(response.status,issue?.code || `HTTP_${response.status}`,issue?.message || messages[response.status] || `The request failed (${response.status}).`,issue?.details ?? payload?.detail,issue?.request_id)
  }
  if (response.status === 204) return undefined as T
  if (blob && /application\/pdf|application\/octet-stream/i.test(response.headers.get('content-type') || '')) return await response.blob() as T
  if (!blob && response.headers.get('content-type')?.includes('application/json')) return await response.json().catch(() => { throw new ApiError(response.status,'INVALID_RESPONSE','The civic service returned invalid data.') }) as T
  if (!blob && response.headers.get('content-length') === '0') return undefined as T
  throw new ApiError(response.status,'INVALID_RESPONSE','The civic service returned an unexpected response. Check the API connection.')
}
let unsafeQueue:Promise<unknown> = Promise.resolve()
export function api<T = unknown>(path:string, options: {method?:string;body?:unknown;blob?:boolean;signal?:AbortSignal;notify?:boolean} = {}):Promise<T> {
  const method = (options.method || 'GET').toUpperCase()
  options = { ...options, method }
  if (['GET','HEAD','OPTIONS'].includes(method)) return request<T>(path,options)
  const operation = unsafeQueue.then(async () => {
    const token = await request<{csrf_token:string}>('/auth/csrf',{signal:options.signal,notify:options.notify})
    if (!token?.csrf_token) throw new ApiError(0,'CSRF_MISSING','The service did not provide a security token. Please retry.')
    return request<T>(path,{...options,csrf:token.csrf_token})
  })
  unsafeQueue = operation.catch(() => undefined)
  return operation
}
export function useApi<T>(path:string, enabled=true, refetchInterval?:number) {
  return useQuery({queryKey:['api',path],queryFn:({signal})=>api<T>(path,{signal}),enabled,refetchInterval})
}
export function useAction<T=unknown>(refresh:string[] = []) {
  const client = useQueryClient()
  return useMutation({mutationFn:({path,method='POST',body,blob}:{path:string;method?:string;body?:unknown;blob?:boolean})=>api<T>(path,{method,body,blob}),onSuccess:()=>{ if(refresh.length) void client.invalidateQueries({predicate:query=>query.queryKey[0]==='api' && refresh.some(prefix=>String(query.queryKey[1]).startsWith(prefix))}) }})
}
