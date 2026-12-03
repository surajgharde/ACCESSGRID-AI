import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, apiBase, endpoint, sessionExpired } from './api'

const json=(data:unknown,status=200)=>new Response(JSON.stringify(data),{status,headers:{'Content-Type':'application/json'}})
afterEach(()=>vi.unstubAllGlobals())

describe('FastAPI transport',()=>{
  it('includes session cookies and CSRF on multipart mutations without overwriting the multipart content type',async()=>{
    const http=vi.fn().mockResolvedValueOnce(json({csrf_token:'signed-test-token'})).mockResolvedValueOnce(json({id:'test-media'}))
    vi.stubGlobal('fetch',http)
    const body=new FormData();body.append('file',new File(['test'],'street.jpg',{type:'image/jpeg'}))
    await expect(api('/reports/test/media',{method:'POST',body})).resolves.toEqual({id:'test-media'})
    expect(http.mock.calls[0][0]).toBe(`${apiBase}/auth/csrf`)
    expect(http.mock.calls[1][1]).toMatchObject({method:'POST',credentials:'include',body})
    const headers:Headers=http.mock.calls[1][1].headers
    expect(headers.get('X-CSRF-Token')).toBe('signed-test-token')
    expect(headers.has('Content-Type')).toBe(false)
  })
  it('notifies the session provider and retains the server error envelope on a 401',async()=>{
    vi.stubGlobal('fetch',vi.fn().mockResolvedValue(json({error:{code:'EXPIRED',message:'Session expired',details:{scope:'citizen'},request_id:'test-request'}},401)))
    const expire=vi.fn();window.addEventListener(sessionExpired,expire,{once:true})
    await expect(api('/reports/me')).rejects.toMatchObject({status:401,code:'EXPIRED',details:{scope:'citizen'},requestId:'test-request'})
    expect(expire).toHaveBeenCalledOnce()
    window.removeEventListener(sessionExpired,expire)
  })
  it('does not confuse the frontend fallback with API success',async()=>{
    vi.stubGlobal('fetch',vi.fn().mockResolvedValue(new Response('<!doctype html>',{headers:{'Content-Type':'text/html'}})))
    await expect(api('/issues')).rejects.toMatchObject({code:'INVALID_RESPONSE'})
  })
  it('preserves explicit false and zero in URL filters',()=>{
    expect(endpoint('/map/issues',{include_resolved:false,page:0,category:'',search:'foot path'})).toBe('/map/issues?include_resolved=false&page=0&search=foot+path')
  })
})


it('normalizes lowercase HTTP methods before sending mutations', async () => {
  const http = vi.fn().mockResolvedValueOnce(json({csrf_token:'token'})).mockResolvedValueOnce(json({ok:true}))
  vi.stubGlobal('fetch', http)
  await api('/notifications/read-all', {method:'post'})
  expect(http.mock.calls[1][1].method).toBe('POST')
})
