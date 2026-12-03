import { useState } from 'react'
import { useSearchParams } from 'react-router'
import { endpoint, useApi } from './api'
import { useAuth } from './auth'
import { ActionLink, Button, Feedback, Form, PageTitle, Pagination, QueryState, RecordView, confirmAction, list, options, queryParams, str } from './ui'
import { MutationForm, requiredText, type ReadResult } from './municipal'
import type { Department, Page } from './types'

const roles=['CITIZEN','MUNICIPAL_OFFICER','MUNICIPAL_ADMIN','PLATFORM_ADMIN']
const panels=[['users','Users'],['officers','Officers'],['sources','Civic sources'],['audit','Audit log'],['system','System']] as const
const knowledge='/admin/knowledge/documents'

function AdminList({path,filters}:{path:string;filters?:'users'|'audit'}){
  const [params,set]=useSearchParams()
  const keys=filters==='users'?['role']:filters==='audit'?['action','entity_type','actor_user_id']:[]
  const query=useApi<Page<ReadResult>|ReadResult[]>(endpoint(path,{page:params.get('page')||1,page_size:12,...queryParams(params,keys)}))
  return <div className="stack">{filters&&<Form key={params.toString()} fields={filters==='users'?[{name:'role',label:'Role',options:options(roles),defaultValue:params.get('role')||''}]:keys.map((key,index)=>({name:key,label:['Action','Entity type','Actor user ID'][index],defaultValue:params.get(key)||''}))} submit="Apply filters" onSubmit={data=>{const next=new URLSearchParams({tab:filters});for(const key of keys)if(str(data,key))next.set(key,str(data,key));set(next)}}/>}<QueryState query={query} empty={!list(query.data).length}><div className="cards">{list(query.data).map((record,index)=><article key={String(record.id??index)} className="panel"><RecordView data={record}/></article>)}</div><Pagination value={query.data&&!Array.isArray(query.data)?query.data.pagination:undefined}/></QueryState></div>
}

function System(){
  const query=useApi<ReadResult>('/ai/status')
  const [probe,setProbe]=useState(false)
  const inspection=useApi<ReadResult>('/ai/status?probe=true',false)
  return <section className="panel stack"><h2>AI configuration</h2><QueryState query={query}><RecordView data={query.data}/></QueryState><div><Button disabled={inspection.isFetching} onClick={()=>confirmAction('Run a live diagnostic request using the configured AI service?',()=>{setProbe(true);void inspection.refetch()})}>{inspection.isFetching?'Running probe…':'Run live probe'}</Button></div>{probe&&<QueryState query={inspection}><RecordView data={inspection.data}/></QueryState>}</section>
}

export function Admin(){
  const [params,set]=useSearchParams()
  const {hasRole}=useAuth()
  const platform=hasRole('PLATFORM_ADMIN')
  const available=platform?panels:panels.filter(([id])=>id==='officers')
  const tab=available.find(([id])=>id===params.get('tab'))?.[0]||available[0][0]
  const departments=useApi<Department[]>('/departments',tab==='officers')
  return <main id="main" className="page"><PageTitle tag={platform?'PLATFORM ADMINISTRATION':'MUNICIPAL ADMINISTRATION'} title="Admin workspace" action={<ActionLink to="/authority?status=PENDING_REVIEW">Moderate pending issues</ActionLink>}>{platform?'Manage accounts, verified civic sources, and platform operations.':'Provision and manage municipal officers in your city.'}</PageTitle><nav className="actions" aria-label="Administration sections">{available.map(([id,title])=><Button key={id} aria-current={id===tab?'page':undefined} variant={id===tab?'primary':'outline'} onClick={()=>set(id==='users'?{}:{tab:id})}>{title}</Button>)}</nav>
  {tab==='users'&&platform&&<section className="stack"><h2>Users</h2><AdminList path="/admin/users" filters="users"/></section>}
  {tab==='officers'&&<><section className="panel stack"><h2>Provision an officer</h2><QueryState query={departments} empty={!list(departments.data).length}><MutationForm path="/admin/officers" refresh={['/admin/officers','/authority/officers']} label="Create officer" fields={[requiredText('full_name','Full name'),requiredText('email','Email','email'),{...requiredText('temporary_password','Temporary password','password'),minLength:10,autoComplete:'new-password',pattern:'(?=.*[A-Z])(?=.*[a-z])(?=.*[0-9]).{10,}',help:'At least 10 characters with uppercase, lowercase, and a number.'},{name:'department_id',label:'Department',required:true,options:list(departments.data).map(item=>({value:item.id,label:item.name}))},{name:'jurisdiction_id',label:'Jurisdiction ID (optional)'},{name:'role',label:'Municipal role',options:platform?options(['MUNICIPAL_OFFICER','MUNICIPAL_ADMIN']):options(['MUNICIPAL_OFFICER']),required:true}]} confirm="Create a staff account with these permissions?" result={false}/></QueryState></section><AdminList path="/admin/officers"/></>}
  {tab==='sources'&&platform&&<><section className="panel stack"><h2>Ingest a civic source</h2><MutationForm path={knowledge} refresh={[knowledge]} label="Upload source" fields={[requiredText('title','Document title'),requiredText('publisher','Publisher'),{...requiredText('source_url','Source URL','url')}, {name:'provenance',label:'Provenance',required:true,options:options(['OFFICIAL','VERIFIED','SYNTHETIC_DEMO'])},{...requiredText('file','PDF or plain text','file'),accept:'.pdf,.txt,application/pdf,text/plain'}]} transform={data=>{data.set('is_demo',String(data.get('is_demo')==='on'||data.get('provenance')==='SYNTHETIC_DEMO'));return data}}><label className="check"><input type="checkbox" name="is_demo"/>Mark this record as synthetic demo data</label></MutationForm></section><AdminList path={knowledge}/></>}
  {tab==='audit'&&platform&&<section className="stack"><h2>Audit log</h2><AdminList path="/admin/audit-logs" filters="audit"/></section>}{tab==='system'&&platform&&<System/>}</main>
}

const metrics=[['summary','Summary'],['categories','Categories'],['jurisdictions','Jurisdictions'],['departments','Departments'],['resolution-times','Resolution times'],['hotspots','Hotspots'],['budget-utilization','Budget utilization'],['accessibility-improvements','Accessibility improvements']]
function Metric({name,title,includeDemo}:{name:string;title:string;includeDemo:boolean}){
  const records=useApi<unknown>(endpoint(`/analytics/${name}`,{include_demo:false}))
  const combined=useApi<unknown>(endpoint(`/analytics/${name}`,{include_demo:true}),includeDemo)
  return <section className="panel stack"><h2>{title}</h2><h3>Demo records excluded</h3><QueryState query={records} empty={records.data==null}><RecordView data={records.data}/></QueryState>{includeDemo&&<details open><summary>Demo-inclusive comparison</summary><Feedback>Includes synthetic records. This is not a demo-only total.</Feedback><QueryState query={combined} empty={combined.data==null}><RecordView data={combined.data}/></QueryState></details>}</section>
}
export function Analytics(){
  const [params,set]=useSearchParams();const includeDemo=params.get('include_demo')==='true'
  return <main id="main" className="page"><PageTitle tag="MUNICIPAL WORKSPACE" title="Civic analytics">Explore operational records and compare them with demo-inclusive results.</PageTitle><div className="panel"><label className="check"><input type="checkbox" checked={includeDemo} onChange={event=>set(event.target.checked?{include_demo:'true'}:{})}/>Show demo-inclusive comparisons</label></div><Feedback>Mobility and accessibility improvements may be modelled, not measured population counts. SLA targets are internal and are not legal deadlines.</Feedback><details className="panel"><summary>Metric definitions</summary><RecordView data={{reopened_rate:'The share of issues reopened after resolution.',verified_resolution_rate:'The share of issues with a verified resolution.',average_resolution_hours:'Average time between reporting and verified resolution for resolved records in the selected scope.'}}/></details><div className="split">{metrics.map(([name,title])=><Metric key={name} name={name} title={title} includeDemo={includeDemo}/>)}</div></main>
}
