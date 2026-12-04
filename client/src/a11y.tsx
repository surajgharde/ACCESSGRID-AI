// Shared accessibility behaviour: page titles, live announcements and focus control.
// Cross-tree messaging uses a window event, matching the confirmAction pattern in ui.tsx.
import { useEffect, useRef, useState, type RefObject } from 'react'
import { useLocation } from 'react-router'

export const siteName = 'ACCESSGRID AI'
const announceEvent = 'accessgrid:announce'
type AnnounceRequest = { message: string; assertive: boolean }

/** Queue a screen-reader announcement. Use assertive only for failures that interrupt a task. */
export function announce(message: string, assertive = false) {
  if (typeof window === 'undefined' || !message) return
  window.dispatchEvent(new CustomEvent<AnnounceRequest>(announceEvent, { detail: { message, assertive } }))
}

function useChannel(assertive: boolean) {
  // The nonce re-keys the node so an identical repeated message is still announced.
  const [state, setState] = useState({ message: '', nonce: 0 })
  useEffect(() => {
    const listener = (event: Event) => {
      const detail = (event as CustomEvent<AnnounceRequest>).detail
      if (detail.assertive !== assertive) return
      setState(previous => ({ message: detail.message, nonce: previous.nonce + 1 }))
    }
    window.addEventListener(announceEvent, listener)
    return () => window.removeEventListener(announceEvent, listener)
  }, [assertive])
  return state
}

/** Mount once near the application root so announcements have somewhere to land. */
export function LiveRegionHost() {
  const polite = useChannel(false)
  const alert = useChannel(true)
  return <>
    <div className="sr-only" aria-live="polite" aria-atomic="true"><span key={polite.nonce}>{polite.message}</span></div>
    <div className="sr-only" role="alert" aria-atomic="true"><span key={alert.nonce}>{alert.message}</span></div>
  </>
}

// Titles mirror the visible h1 of each route, so the tab title and the heading agree.
const exactTitles: Record<string, string> = {
  '/': 'A city for every pedestrian',
  '/map': 'Live civic map',
  '/issues': 'Civic issues',
  '/routes': 'Accessible route planner',
  '/knowledge': 'Civic sources',
  '/login': 'Sign in',
  '/register': 'Create an account',
  '/report': 'Report a street barrier',
  '/dashboard': 'My dashboard',
  '/notifications': 'Notifications',
  '/authority': 'Authority operations',
  '/authority/optimization': 'Repair planning',
  '/analytics': 'Civic analytics',
  '/admin': 'Admin workspace',
}
const prefixTitles: [string, string][] = [
  ['/authority/issues/', 'Authority issue record'],
  ['/issues/', 'Issue record'],
]

/** The page name for a pathname. Falls back to the not-found title, matching the router. */
export function routeTitle(pathname: string) {
  const path = pathname.length > 1 ? pathname.replace(/\/+$/, '') : pathname
  if (exactTitles[path]) return exactTitles[path]
  for (const [prefix, title] of prefixTitles) if (path.startsWith(prefix)) return title
  return 'Page not found'
}

export const documentTitle = (pathname: string) => `${routeTitle(pathname)} — ${siteName}`

/**
 * Keeps the document title, the announcement and keyboard focus in step with the route.
 * Pages render their own heading behind Suspense, so focus waits for the heading to appear
 * instead of assuming it is already in the document.
 */
/**
 * Moves keyboard focus to a heading so a region that just replaced its contents is where
 * the keyboard lands. Returns false when the heading is not in the document yet.
 */
export function focusHeading(selector: string) {
  const heading = document.querySelector<HTMLElement>(selector)
  if (!heading) return false
  heading.setAttribute('tabindex', '-1')
  heading.setAttribute('data-route-heading', '')
  heading.focus()
  return true
}

/**
 * Sends focus to the main landmark. A bare fragment link moves only the sequential focus
 * starting point, which leaves document.activeElement on the body and strands anything that
 * reads focus; making the landmark programmatically focusable fixes that.
 */
export function focusMain() {
  const main = document.getElementById('main')
  if (!main) return false
  main.setAttribute('tabindex', '-1')
  main.setAttribute('data-route-heading', '')
  main.focus()
  return true
}

export function RouteAnnouncer() {
  const { pathname } = useLocation()
  const initial = useRef(true)
  useEffect(() => {
    document.title = documentTitle(pathname)
    if (initial.current) {
      initial.current = false
      return
    }
    const title = routeTitle(pathname)
    let done = false
    let timer = 0
    const stop = () => {
      observer.disconnect()
      window.clearTimeout(timer)
    }
    const settle = () => {
      if (done || !focusHeading('main h1')) return
      done = true
      announce(`${title}. Page loaded.`)
      stop()
    }
    const observer = new MutationObserver(settle)
    observer.observe(document.body, { childList: true, subtree: true })
    // Announce regardless if the heading never arrives, so the route change is not silent.
    timer = window.setTimeout(() => {
      stop()
      if (!done) announce(`${title}. Page loaded.`)
    }, 3_000)
    // Run after the timer exists: the heading is often already committed by this point.
    settle()
    return stop
  }, [pathname])
  return null
}

const focusableSelector = [
  'a[href]',
  'button:not([disabled])',
  'input:not([disabled]):not([type="hidden"])',
  'select:not([disabled])',
  'textarea:not([disabled])',
  'summary',
  '[tabindex]:not([tabindex="-1"])',
].join(',')

/** Focusable descendants in document order. Deliberately layout-free so it works under jsdom. */
export function focusableWithin(node: HTMLElement | null) {
  if (!node) return []
  return [...node.querySelectorAll<HTMLElement>(focusableSelector)].filter(
    element => !element.hasAttribute('hidden') && element.getAttribute('aria-hidden') !== 'true',
  )
}

/**
 * Confines Tab to a container while it is open, focuses its first control, closes on Escape
 * and returns focus to whatever was focused before. Required for aria-modal dialogs.
 */
export function useFocusTrap(ref: RefObject<HTMLElement | null>, active: boolean, onClose?: () => void) {
  const close = useRef(onClose)
  close.current = onClose
  useEffect(() => {
    if (!active) return
    const previous = document.activeElement as HTMLElement | null
    const node = ref.current
    const first = focusableWithin(node)[0]
    ;(first ?? node)?.focus()
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.stopPropagation()
        close.current?.()
        return
      }
      if (event.key !== 'Tab') return
      const items = focusableWithin(ref.current)
      if (!items.length) return
      const edge = event.shiftKey ? items[0] : items[items.length - 1]
      const target = event.shiftKey ? items[items.length - 1] : items[0]
      const current = document.activeElement
      if (current === edge || !ref.current?.contains(current)) {
        event.preventDefault()
        target.focus()
      }
    }
    document.addEventListener('keydown', onKeyDown, true)
    return () => {
      document.removeEventListener('keydown', onKeyDown, true)
      if (previous?.isConnected) previous.focus()
    }
  }, [active, ref])
}

/**
 * Returns focus to the trigger when a disclosure closes, so keyboard focus is never
 * dropped onto the body when the panel unmounts.
 */
export function useFocusReturn(trigger: RefObject<HTMLElement | null>, open: boolean) {
  const wasOpen = useRef(open)
  useEffect(() => {
    if (wasOpen.current && !open && !trigger.current?.contains(document.activeElement)) {
      const active = document.activeElement
      if (!active || active === document.body) trigger.current?.focus()
    }
    wasOpen.current = open
  }, [open, trigger])
}
