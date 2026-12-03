import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { afterEach, expect, it, vi } from 'vitest'
import { api } from './api'
import { AuthProvider, useAuth } from './auth'

vi.mock('./api', async importOriginal => ({ ...await importOriginal<typeof import('./api')>(), api: vi.fn() }))
afterEach(() => { cleanup(); vi.clearAllMocks() })

function AccountSwitch() {
  const auth = useAuth()
  return <><span>{auth.user?.email}</span><button onClick={() => void auth.login({email:'second@example.com',password:'test'})}>Switch account</button></>
}

it('removes previous account API data when signing in as another user', async () => {
  const cache = new QueryClient({defaultOptions:{queries:{retry:false}}})
  cache.setQueryData(['api','/authority/issues'], {private:'first account'})
  vi.mocked(api).mockResolvedValueOnce({email:'first@example.com',roles:['CITIZEN']})
    .mockResolvedValueOnce({}).mockResolvedValueOnce({email:'second@example.com',roles:['CITIZEN']})
  render(<QueryClientProvider client={cache}><AuthProvider><AccountSwitch /></AuthProvider></QueryClientProvider>)
  await screen.findByText('first@example.com')
  fireEvent.click(screen.getByRole('button', {name:'Switch account'}))
  await screen.findByText('second@example.com')
  await waitFor(() => expect(cache.getQueryData(['api','/authority/issues'])).toBeUndefined())
})
