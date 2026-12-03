import type { ReactNode } from 'react'
import { useAction, useApi } from './api'
import { Feedback, Form, QueryState, RecordView, confirmAction, formObject, list, type FieldSpec } from './ui'
import type { Page } from './types'

export const requiredText = (name: string, label: string, type = 'text'): FieldSpec => ({name,label,type,required:true})
export const reason = requiredText('reason','Reason','textarea')
export const notes = requiredText('notes','Human verifier notes','textarea')
export type ReadResult = Record<string, unknown>

export function MutationForm({path,method,refresh,fields,label,transform=formObject,confirm,children,result=true}:{path:string;method?:string;refresh?:string[];fields:FieldSpec[];label:string;transform?:(form:FormData)=>unknown;confirm?:string;children?:ReactNode;result?:boolean}) {
  const action=useAction(refresh)
  return <div className="stack"><Form fields={fields} submit={label} pending={action.isPending} error={action.error} onSubmit={data=>{
    const run=()=>action.mutate({path,method,body:transform(data)})
    if(confirm)confirmAction(confirm,run);else run()
  }}>{children}</Form>{action.isSuccess&&<Feedback>{label}: saved by the civic service.</Feedback>}{result&&action.isSuccess&&action.data!=null&&<details><summary>Service response</summary><RecordView data={action.data}/></details>}</div>
}

export function Records({path}:{path:string}) {
  const query=useApi<ReadResult[]|Page<ReadResult>>(path)
  return <QueryState query={query} empty={!list(query.data).length}><RecordView data={list(query.data)}/></QueryState>
}
