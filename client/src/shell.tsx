import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router'
import { Accessibility, Bell, BookOpen, CircleHelp, Grid2X2, List, Map, Menu, Moon, Sun, X } from 'lucide-react'
import { focusMain, useFocusReturn } from './a11y'
import { useAuth } from './auth'
import { useApi } from './api'
import { Demo, Feedback } from './ui'
import { admins, staff } from './types'

const links=[{to:'/map',label:'Live map',icon:Map},{to:'/issues',label:'Issues',icon:List},{to:'/routes',label:'Accessible routes',icon:Accessibility},{to:'/knowledge',label:'Civic sources',icon:BookOpen}]
export function Brand(){return <Link className="brand" to="/" aria-label="ACCESSGRID AI home"><span className="brand-icon"><Grid2X2 size={20} strokeWidth={2.7}/></span><span>ACCESSGRID<span className="brand-ai"> AI</span></span></Link>}
export function Shell(){
  const {user,hasRole,logout}=useAuth();const [theme,setTheme]=useState<'light'|'dark'|null>(null);const [system,setSystem]=useState(false);const [menu,setMenu]=useState(false);const [loggingOut,setLoggingOut]=useState(false);const [error,setError]=useState<unknown>();const {pathname}=useLocation();const navigate=useNavigate();const menuButton=useRef<HTMLButtonElement>(null);const menuPanel=useRef<HTMLElement>(null)
  const unread=useApi<{unread?:number}>('/notifications/unread-count',!!user,30000); const count=unread.data?.unread
  useEffect(()=>{const media=matchMedia('(prefers-color-scheme: dark)');const sync=()=>setSystem(media.matches);sync();media.addEventListener('change',sync);return()=>media.removeEventListener('change',sync)},[])
  useEffect(()=>{if(theme)document.documentElement.dataset.theme=theme;else delete document.documentElement.dataset.theme},[theme])
  useEffect(()=>{setMenu(false);window.scrollTo(0,0)},[pathname])
  useFocusReturn(menuButton,menu)
  useEffect(()=>{
    if(!menu)return
    const dismiss=(event:PointerEvent)=>{
      const target=event.target as Node|null
      if(!target||menuPanel.current?.contains(target)||menuButton.current?.contains(target))return
      setMenu(false)
    }
    document.addEventListener('pointerdown',dismiss)
    return()=>document.removeEventListener('pointerdown',dismiss)
  },[menu])
  const dark=theme?theme==='dark':system
  async function signOut(){setLoggingOut(true);setError(null);try{await logout();navigate('/')}catch(caught){setError(caught)}finally{setLoggingOut(false)}}
  return <><a className="skip" href="#main" onClick={()=>{window.requestAnimationFrame(focusMain)}}>Skip to content</a><header className="site-head"><div className="head-inner"><Brand/><nav aria-label="Main navigation" className="desktop-nav">{links.map(({to,label})=><NavLink key={to} to={to}>{label}</NavLink>)}</nav><div className="head-actions"><button className="icon-button" aria-label={`Switch to ${dark?'light':'dark'} mode`} onClick={()=>setTheme(dark?'light':'dark')}>{dark?<Sun size={19}/>:<Moon size={18}/>}</button>{user?<><Link className="icon-button bell" aria-label={`Notifications${count?`, ${count} unread`:''}`} to="/notifications"><Bell size={19}/>{!!count&&<span>{count}</span>}</Link><Link to="/dashboard" className="user-chip">{user.full_name}<Demo value={user.is_demo}/></Link></>:<div className="desktop-account"><Link className="sign-in" to="/login">Sign in</Link><Link className="button primary join" to="/register">Join now</Link></div>}<button ref={menuButton} className={`icon-button menu-button ${user?'account-menu':''}`} onClick={()=>setMenu(!menu)} onKeyDown={e=>{if(e.key==='Escape')setMenu(false)}} aria-expanded={menu} aria-controls="site-menu" aria-label={menu?'Close navigation':'Open navigation'}>{menu?<X size={21}/>:<Menu size={21}/>}</button></div></div>{menu&&<nav ref={menuPanel} id="site-menu" className="mobile-nav" aria-label="More navigation" onKeyDown={e=>{if(e.key==='Escape'){setMenu(false);menuButton.current?.focus()}}}>{links.map(({to,label,icon:Icon})=><NavLink key={to} to={to}><Icon size={17}/>{label}</NavLink>)}{user?<><NavLink to="/report">Report an issue</NavLink><NavLink to="/dashboard">My dashboard</NavLink>{hasRole(...staff)&&<NavLink to="/authority">Authority</NavLink>}{hasRole(...admins)&&<><NavLink to="/authority/optimization">Repair planning</NavLink><NavLink to="/analytics">Analytics</NavLink></>}{hasRole(...admins)&&<NavLink to="/admin">Admin</NavLink>}<button className="button outline" disabled={loggingOut} onClick={()=>void signOut()}>{loggingOut?'Signing out…':'Sign out'}</button></>:<><NavLink to="/login">Sign in</NavLink><NavLink to="/register">Join now</NavLink></>}</nav>}</header>{!!error&&<div className="page"><Feedback error={error}/></div>}<div className="site-body"><Outlet/></div><footer className="site-footer"><div className="footer-inner"><div><Brand/><p>A civic accessibility prototype for Pune and Pimpri-Chinchwad.</p></div><div><p><CircleHelp size={16}/> This workspace includes fictional records and illustrative locations, not verified municipal activity.</p><a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">© OpenStreetMap contributors</a></div></div></footer></>
}
