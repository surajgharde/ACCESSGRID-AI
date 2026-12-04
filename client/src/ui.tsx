import { useEffect, useId, useRef, useState, type ReactNode, type FormEvent, type ButtonHTMLAttributes } from 'react'
import { Link, useSearchParams } from 'react-router'
import { AlertCircle, ArrowLeft, ArrowRight, Inbox, LoaderCircle } from 'lucide-react'
import { clsx } from 'clsx'
import { twMerge } from 'tailwind-merge'
import { ApiError } from './api'
import { announce, useFocusTrap } from './a11y'
import { profiles, severities, statuses, type Page } from './types'
export const cn=(...parts:Parameters<typeof clsx>)=>twMerge(clsx(...parts))
export const titleCase=(value:string)=>value.toLowerCase().replace(/[_-]+/g,' ').replace(/(^|\s)\S/g,letter=>letter.toUpperCase())
export function formatDate(value?:string|null){ const date=value?new Date(value):null;return date && !Number.isNaN(date.valueOf())?new Intl.DateTimeFormat('en-IN',{dateStyle:'medium',timeZone:'Asia/Kolkata'}).format(date):'Not available' }
export function relativeTime(value?:string|null,now=Date.now()){ const minutes=value?Math.round((new Date(value).valueOf()-now)/60000):NaN;if(!Number.isFinite(minutes))return 'Not available'; const unit=Math.abs(minutes)>=1440?'day':Math.abs(minutes)>=60?'hour':'minute';return new Intl.RelativeTimeFormat('en',{numeric:'auto'}).format(Math.round(minutes/(unit==='day'?1440:unit==='hour'?60:1)),unit) }
export function tone(value:string){if(['RESOLVED','LOW','PUBLISHED','VERIFIED_RESOLVED','CONNECTED'].includes(value))return 'good';if(['MEDIUM','HIGH','IN_PROGRESS','ACKNOWLEDGED','ASSIGNED','DEMO'].includes(value))return 'warm';if(['CRITICAL','REOPENED','REJECTED','AI_FAILED'].includes(value))return 'danger';if(['VERIFICATION_PENDING','RESOLUTION_SUBMITTED'].includes(value))return 'info';if(value.startsWith('PENDING') || value==='AI_PROCESSING')return 'review';return 'neutral'}
export function Badge({value}:{value:string}){return <span className={`badge ${tone(value)}`}>{['DEMO','AI','GPS'].includes(value)?value:titleCase(value)}</span>}
export function Demo(_props:{value?:boolean}){return null}
export function Button({className,variant='primary',type='button',...props}:ButtonHTMLAttributes<HTMLButtonElement>&{variant?:'primary'|'outline'|'ghost'|'danger'}){return <button type={type} className={cn('button',variant,className)} {...props}/>}
export function ActionLink({to,children,variant='outline'}:{to:string;children:ReactNode;variant?:'primary'|'outline'|'ghost'}){return <Link to={to} className={`button ${variant}`}>{children}</Link>}
export function Spinner({children='Loading…'}:{children?:ReactNode}){return <div className="spinner" role="status"><LoaderCircle aria-hidden="true" size={18}/>{children}</div>}
export function Empty({children='No records found.'}:{children?:ReactNode}){return <div className="empty"><Inbox aria-hidden="true" size={22}/><p>{children}</p></div>}
export function Feedback({error,retry,children}:{error?:unknown;retry?:()=>void;children?:ReactNode}){const failure=error instanceof Error?error.message:error?'An unexpected error occurred.':null;const apiError=error instanceof ApiError?error:null;return <div className={`feedback ${failure?'failure':''}`} role={failure?'alert':'status'}><AlertCircle aria-hidden="true" size={19}/><div><div>{failure || children}</div>{(apiError?.details!=null || apiError?.requestId) && <details><summary>Error details</summary><pre>{JSON.stringify({code:apiError.code,details:apiError.details,request_id:apiError.requestId},null,2)}</pre></details>}{retry && <Button variant="outline" onClick={retry}>Try again</Button>}</div></div>}
export function QueryState({query,children,empty}:{query:{isPending:boolean;error:unknown;refetch:()=>unknown};children:ReactNode;empty?:boolean}){if(query.isPending)return <Spinner/>;if(query.error)return <Feedback error={query.error} retry={()=>void query.refetch()}/>;return empty?<Empty/>:children}
export function PageTitle({tag,title,children,action}:{tag?:string;title:string;children?:ReactNode;action?:ReactNode}){return <header className="page-title"><div>{tag&&<span className="eyebrow">{tag}</span>}<h1>{title}</h1>{children&&<p>{children}</p>}</div>{action}</header>}
export type FieldSpec = {name:string; label:string; error?:string; type?:string; options?:{value:string;label:string}[]; required?:boolean; defaultValue?:string|number; min?:number; max?:number; step?:string; accept?:string; multiple?:boolean; pattern?:string; minLength?:number; autoComplete?:string; placeholder?:string; help?:string}
export const options=(values:readonly string[])=>values.map(value=>({value,label:titleCase(value)}))
export function Field({spec}:{spec:FieldSpec}){const id=useId();const {name,label,type='text',options,help,error,...attributes}=spec;const described=[help&&`${id}-help`,error&&`${id}-error`].filter(Boolean).join(' ')||undefined;const invalid=error?true:undefined;return <div className="field"><label htmlFor={id}>{label}{attributes.required&&<span aria-hidden="true"> *</span>}</label>{options?<select id={id} name={name} required={attributes.required} defaultValue={attributes.defaultValue ?? ''} aria-describedby={described} aria-invalid={invalid}><option value="">Select…</option>{options.map(option=><option key={option.value} value={option.value}>{option.label}</option>)}</select>:type==='textarea'?<textarea id={id} name={name} aria-describedby={described} aria-invalid={invalid} required={attributes.required} defaultValue={attributes.defaultValue} placeholder={attributes.placeholder} rows={4}/>:<input id={id} name={name} type={type} aria-describedby={described} aria-invalid={invalid} {...attributes}/>} {help&&<small id={`${id}-help`}>{help}</small>}{error&&<small id={`${id}-error`} className="field-error">{error}</small>}</div>}
export function Form({fields,submit,onSubmit,pending,error,children,disabled=false,variant='primary'}:{fields:FieldSpec[];submit:string;onSubmit:(data:FormData)=>void;pending?:boolean;error?:unknown;children?:ReactNode;disabled?:boolean;variant?:'primary'|'outline'|'ghost'|'danger'}){const alert=useRef<HTMLDivElement>(null);useEffect(()=>{if(error)alert.current?.focus()},[error]);return <form className="form" onSubmit={(e:FormEvent<HTMLFormElement>)=>{e.preventDefault();if(!pending&&!disabled)onSubmit(new FormData(e.currentTarget))}}>{fields.map(field=><Field key={field.name} spec={field}/>)}{children}{!!error&&<div ref={alert} tabIndex={-1} className="form-alert"><Feedback error={error}/></div>}<Button type="submit" variant={variant} disabled={pending||disabled}>{pending?'Working…':submit}</Button></form>}
export function formObject(data:FormData){return Object.fromEntries([...data].filter(([,value])=>typeof value!=='string'||value.trim()!==''))}
export const str=(data:FormData,name:string)=>String(data.get(name) || '').trim()
export const profileField:FieldSpec={name:'profile_type',label:'Mobility profile',options:options(profiles)}
export function Pagination({value}:{value?:Page<unknown>['pagination']}){const [params,set]=useSearchParams();if(!value || value.total_pages<2)return null;const total=value.total_pages;function page(number:number){const next=new URLSearchParams(params);next.set('page',String(number));set(next);announce(`Page ${number} of ${total}.`)}return <nav className="pagination" aria-label="Pagination"><Button variant="outline" disabled={value.page<=1} aria-label={`Previous page, page ${value.page-1} of ${total}`} onClick={()=>page(value.page-1)}><ArrowLeft aria-hidden="true" size={16}/> Previous</Button><span aria-current="page">Page {value.page} of {total}</span><Button variant="outline" disabled={!value.has_next} aria-label={`Next page, page ${value.page+1} of ${total}`} onClick={()=>page(value.page+1)}>Next <ArrowRight aria-hidden="true" size={16}/></Button></nav>}
export function Filters({staff=false,map=false,children}:{staff?:boolean;map?:boolean;children?:ReactNode}){const [params,set]=useSearchParams();const keys=['search','category','severity','status'];const apply=(data:FormData)=>{const next=new URLSearchParams(params);for(const key of [...keys,'assigned_to_me','sla_overdue',...(map?['include_resolved','cluster']:[])]){const value=str(data,key);if(value) next.set(key,value==='on'?'true':value);else next.delete(key)}next.delete('page');set(next)};const reset=()=>{set({})};return <form className="filters" key={params.toString()} onSubmit={event=>{event.preventDefault();apply(new FormData(event.currentTarget))}}><Field spec={{name:'search',label:'Search',type:'search',placeholder:'Search civic issues',defaultValue:params.get('search')||''}}/><Field spec={{name:'category',label:'Category',placeholder:'Any category',defaultValue:params.get('category')||''}}/><Field spec={{name:'severity',label:'Severity',options:options(severities),defaultValue:params.get('severity')||''}}/><Field spec={{name:'status',label:'Status',options:options(statuses),defaultValue:params.get('status')||''}}/>{staff&&<><label className="check"><input name="assigned_to_me" type="checkbox" defaultChecked={params.get('assigned_to_me')==='true'}/>Assigned to me</label><label className="check"><input name="sla_overdue" type="checkbox" defaultChecked={params.get('sla_overdue')==='true'}/>SLA overdue</label></>}{map&&<><label className="check"><input name="include_resolved" type="checkbox" defaultChecked={params.get('include_resolved')==='true'}/>Show resolved</label><label className="check"><input name="cluster" type="checkbox" defaultChecked={params.get('cluster')==='true'}/>Server clusters</label></>}{children}<div className="actions"><Button type="submit">Apply filters</Button><Button variant="ghost" onClick={reset}>Reset</Button></div></form>}
export function queryParams(params:URLSearchParams,fields:string[]){return Object.fromEntries(fields.map(key=>[key,params.get(key)]))}
export function list<T>(data:T[]|Page<T>|undefined|null):T[]{return Array.isArray(data)?data:Array.isArray(data?.items)?data.items:[]}
export function safeExternal(value?:string){if(!value)return undefined;try{const url=new URL(value,location.origin);return ['http:','https:'].includes(url.protocol)&&!url.username&&!url.password?url.href:undefined}catch{return undefined}}
export function safeInternal(value?:string){if(!value?.startsWith('/')||value.startsWith('//'))return undefined;try{const url=new URL(value,location.origin);return url.origin===location.origin?url.pathname+url.search+url.hash:undefined}catch{return undefined}}
export function RecordView({data}:{data:unknown}):ReactNode{if(data==null)return <span className="muted">Not available</span>;if(typeof data!=='object')return <span>{typeof data==='boolean'?(data?'Yes':'No'):String(data)}</span>;if(Array.isArray(data))return data.length?<ul className="record-list">{data.map((item,index)=><li key={index}><RecordView data={item}/></li>)}</ul>:<span className="muted">None reported</span>;return <dl className="record">{Object.entries(data).filter(([key])=>key!=='is_demo').map(([key,value])=><div key={key}><dt>{titleCase(key)}</dt><dd><RecordView data={value}/></dd></div>)}</dl>}
const confirmEvent='accessgrid:confirm'
type ConfirmRequest={message:string;action:()=>void}
export function confirmAction(message:string,action:()=>void){
  if(typeof window==='undefined'){action();return}
  window.dispatchEvent(new CustomEvent<ConfirmRequest>(confirmEvent,{detail:{message,action}}))
}
export function ConfirmHost(){
  const [request,setRequest]=useState<ConfirmRequest|null>(null)
  const [busy,setBusy]=useState(false)
  useEffect(()=>{
    const listener=(event:Event)=>setRequest((event as CustomEvent<ConfirmRequest>).detail)
    window.addEventListener(confirmEvent,listener)
    return()=>window.removeEventListener(confirmEvent,listener)
  },[])
  const surface=useRef<HTMLDivElement>(null)
  useFocusTrap(surface,!!request,()=>{if(!busy)setRequest(null)})
  if(!request)return null
  const confirm=()=>{
    setBusy(true)
    try{request.action()}finally{setBusy(false);setRequest(null)}
  }
  return <div className="confirm-backdrop" role="presentation" onClick={()=>!busy&&setRequest(null)}>
    <div ref={surface} className="confirm-modal" role="dialog" aria-modal="true" aria-labelledby="confirm-title" aria-describedby="confirm-message" onClick={event=>event.stopPropagation()}>
      <span className="eyebrow" aria-hidden="true">PLEASE CONFIRM</span>
      <h2 id="confirm-title">Confirm this action</h2>
      <p id="confirm-message">{request.message}</p>
      <div className="actions">
        <Button variant="outline" disabled={busy} onClick={()=>setRequest(null)}>Cancel</Button>
        <Button variant="danger" disabled={busy} onClick={confirm}>{busy?'Working…':'Confirm'}</Button>
      </div>
    </div>
  </div>
}
