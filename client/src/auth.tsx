import { createContext, useContext, useEffect, type ReactNode } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Navigate, Outlet, useLocation } from 'react-router'
import { api, ApiError, sessionExpired } from './api'
import { Feedback, Spinner } from './ui'
import type { Role, User, MobilityProfile } from './types'

type Registration = {email:string;password:string;full_name:string;mobility_profile?:MobilityProfile}
type Auth = {user:User|null;loading:boolean;error:unknown;login:(data:{email:string;password:string})=>Promise<void>;register:(data:Registration)=>Promise<void>;logout:()=>Promise<void>;refresh:()=>Promise<unknown>;hasRole:(...roles:Role[])=>boolean}
const Context = createContext<Auth|null>(null)
export function useAuth(){ const value=useContext(Context); if(!value) throw new Error('Missing AuthProvider'); return value }
const authKey = ['auth','me']
export function AuthProvider({children}:{children:ReactNode}) {
  const client=useQueryClient()
  const session=useQuery({queryKey:authKey,queryFn:async ({signal})=>{try{return await api<User>('/auth/me',{signal,notify:false})}catch(error){if(error instanceof ApiError && error.status===401) return null; throw error}},retry:false})
  function clear(){ client.removeQueries({queryKey:['api']}); client.setQueryData(authKey,null) }
  useEffect(()=>{window.addEventListener(sessionExpired,clear);return()=>window.removeEventListener(sessionExpired,clear)},[client])
  const user=session.data ?? null
  async function authenticate(path:string,body:Registration|{email:string;password:string}){ await api(path,{method:'POST',body,notify:false}); const account=await api<User>('/auth/me',{notify:false}); clear(); client.setQueryData(authKey,account) }
  return <Context.Provider value={{user,loading:session.isPending,error:session.error,login:body=>authenticate('/auth/login',body),register:body=>authenticate('/auth/register',body),logout:async()=>{await api('/auth/logout',{method:'POST'});clear()},refresh:session.refetch,hasRole:(...roles)=>!!user?.roles?.some(role=>roles.includes(role))}}>{children}</Context.Provider>
}
export function Guard({roles}:{roles?:Role[]}) {
  const {user,loading,error,refresh,hasRole}=useAuth(); const location=useLocation()
  if(loading) return <main id="main" className="page"><Spinner>Checking your session…</Spinner></main>
  if(error && !user) return <main id="main" className="page"><Feedback error={error} retry={()=>void refresh()}/></main>
  if(!user) return <Navigate to="/login" state={{from:location.pathname+location.search}} replace/>
  if(roles && !hasRole(...roles)) return <main id="main" className="page"><h1>Access restricted</h1><p>Your account does not have access to this workspace.</p></main>
  return <Outlet/>
}
