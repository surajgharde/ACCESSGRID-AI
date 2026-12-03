import { useState } from 'react'
import { useAction, useApi } from './api'
import { ActionLink, Badge, Button, Demo, Feedback, Form, PageTitle, QueryState, RecordView, confirmAction, list, options, str, titleCase } from './ui'
import { MutationForm, requiredText, type ReadResult } from './municipal'
import { profiles, type AuthorityIssue, type Candidate, type Page } from './types'

type Plan = ReadResult & {id:string; name?:string;status?:string;is_demo?:boolean}
const candidatePath='/authority/repair-candidates'
const simulationPath='/authority/simulations'
const planPath='/authority/repair-plans'
const costFormat=new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR',maximumFractionDigits:2})

function History({path,title}:{path:string;title:string}) {
  const history=useApi<Page<Plan>|Plan[]>(path)
  const [current,setCurrent]=useState('')
  const detail=useApi<Plan>(`${path}/${encodeURIComponent(current)}`,!!current)
  const approval=useAction([path])
  return <section className="panel stack"><h2>{title}</h2><QueryState query={history} empty={!list(history.data).length}><div className="stack">{list(history.data).map(record=><Button key={record.id} variant="outline" aria-expanded={current===record.id} onClick={()=>setCurrent(current===record.id?'':record.id)}>{record.name||record.id}<Demo value={record.is_demo}/></Button>)}</div></QueryState>{current&&<QueryState query={detail}><RecordView data={detail.data}/>{path===planPath&&detail.data?.status&&['DRAFT','READY','PENDING_APPROVAL','PROPOSED','GENERATED'].includes(detail.data.status)&&<div><Button disabled={approval.isPending} onClick={()=>confirmAction('Approve this internal repair plan? This does not execute repairs or modify the graph.',()=>approval.mutate({path:`${path}/${encodeURIComponent(current)}/approve`}))}>Approve plan</Button></div>}{approval.error&&<Feedback error={approval.error}/>}</QueryState>}</section>
}

export default function Planning(){
  const issues=useApi<Page<AuthorityIssue>>('/authority/issues?page=1&page_size=100')
  const candidates=useApi<Page<Candidate>|Candidate[]>(candidatePath)
  const [checked,setChecked]=useState<string[]>([])
  const [selectedProfiles,setProfiles]=useState<string[]>(['GENERAL'])
  const simulation=useAction([simulationPath])
  const plan=useAction([planPath])
  const picked=list(candidates.data).filter(item=>checked.includes(item.id))
  const costs=picked.filter(item=>typeof item.estimated_cost==='number')
  const total=costs.reduce((sum,item)=>sum+(item.estimated_cost??0),0)
  const payload={candidate_ids:picked.map(item=>item.id),profiles:selectedProfiles}
  return <main id="main" className="page"><PageTitle tag="MUNICIPAL WORKSPACE" title="Repair planning" action={<ActionLink to="/authority">Authority operations</ActionLink>}>Evaluate and budget repair candidates against the pedestrian network.</PageTitle><Feedback>Simulated results do not modify the operational graph. Repair costs are user-provided estimates. Mobility models are not population counts.</Feedback>
    <div className="split"><section className="panel stack"><h2>Create a repair candidate</h2><QueryState query={issues} empty={!list(issues.data).length}><MutationForm path={candidatePath} refresh={[candidatePath]} label="Create candidate" fields={[{name:'issue_id',label:'Authority issue',required:true,options:list(issues.data).map(item=>({value:item.id,label:`${item.public_reference} · ${item.title}${item.is_demo?' [DEMO]':''}`}))},requiredText('action','Proposed repair'),{name:'estimated_cost',label:'Estimated cost (INR)',type:'number',min:0,step:'0.01'}, {name:'cost_source',label:'Cost source',options:options(['OFFICER_ESTIMATE','CITIZEN_ESTIMATE','CONTRACTOR_QUOTE','DEMO'])}]} transform={data=>({issue_id:str(data,'issue_id'),action:str(data,'action'),estimated_cost:str(data,'estimated_cost')===''?undefined:Number(str(data,'estimated_cost')),cost_source:str(data,'cost_source')||undefined})}/></QueryState></section>
    <section className="panel stack"><h2>Candidate selection</h2><QueryState query={candidates} empty={!list(candidates.data).length}><fieldset className="stack"><legend>Select repairs</legend>{list(candidates.data).map(item=><label className="check" key={item.id}><input type="checkbox" checked={checked.includes(item.id)} onChange={event=>setChecked(previous=>event.target.checked?[...previous,item.id]:previous.filter(id=>id!==item.id))}/><span>{item.issue_title||item.title||item.issue_reference||item.action} · {item.estimated_cost==null?'Cost not provided':costFormat.format(item.estimated_cost)} {item.cost_source&&`· ${item.cost_source}`} <Demo value={item.is_demo}/></span></label>)}</fieldset></QueryState><p>{picked.length} selected · {costs.length?`${costFormat.format(total)} in known estimates`:'No known estimates'}{picked.length>costs.length?` · ${picked.length-costs.length} without cost`:''}</p><fieldset className="stack"><legend>Mobility profiles</legend>{profiles.map(value=><label key={value} className="check"><input type="checkbox" checked={selectedProfiles.includes(value)} onChange={event=>setProfiles(previous=>event.target.checked?[...previous,value]:previous.filter(item=>item!==value))}/>{titleCase(value)}</label>)}</fieldset></section></div>
    <div className="split"><section className="panel stack"><h2>Run simulation</h2><Form fields={[requiredText('name','Simulation name')]} submit="Run simulation" disabled={!picked.length||!selectedProfiles.length} pending={simulation.isPending} error={simulation.error} onSubmit={data=>simulation.mutate({path:simulationPath,body:{name:str(data,'name'),...payload}})}/>{simulation.isSuccess&&<><div><Badge value="SIMULATED"/></div><RecordView data={simulation.data}/></>}</section><section className="panel stack"><h2>Generate budget plan</h2><Form fields={[requiredText('name','Plan name'),{name:'budget',label:'Budget (INR)',type:'number',required:true,min:0,step:'0.01'}]} submit="Generate plan" disabled={!picked.length||!selectedProfiles.length} pending={plan.isPending} error={plan.error} onSubmit={data=>plan.mutate({path:planPath,body:{name:str(data,'name'),budget:Number(str(data,'budget')),...payload}})}/>{plan.isSuccess&&<RecordView data={plan.data}/>}</section></div>
    <div className="split"><History title="Recent simulations" path={simulationPath}/><History title="Recent repair plans" path={planPath}/></div></main>
}
