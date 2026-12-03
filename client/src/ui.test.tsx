import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { Badge, Form, cn, formatDate, relativeTime, titleCase, tone } from './ui'

const now = Date.parse('2025-01-02T00:00:00Z')

describe('display helpers', () => {
  it('formats dates in the Pune timezone and handles missing dates', () => {
    expect(formatDate('2025-01-01T20:00:00Z')).toMatch(/2 Jan 2025/)
    expect(formatDate('invalid')).toBe('Not available')
  })
  it('formats relative time', () => expect(relativeTime('2025-01-01T22:00:00Z', now)).toBe('2 hours ago'))
  it('humanizes API enums and merges conflicting classes', () => {
    expect(titleCase('VERIFICATION_PENDING')).toBe('Verification Pending')
    expect(cn('p-2 text-sm', false && 'm-4', 'p-4')).toBe('text-sm p-4')
  })
  it('maps statuses and severities to semantic tones', () => {
    expect(['RESOLVED','IN_PROGRESS','CRITICAL','VERIFICATION_PENDING','PENDING_REVIEW','UNKNOWN'].map(tone)).toEqual(['good','warm','danger','info','review','neutral'])
  })
})

it('labels fields, submits their values, and keeps badge text visible', () => {
  const onSubmit = vi.fn()
  render(<><Badge value="DEMO"/><Form fields={[{name:'email',label:'Email',type:'email',required:true}]} submit="Sign in" onSubmit={onSubmit}/></>)
  const email = screen.getByRole('textbox', { name: /email/i })
  fireEvent.change(email, { target: { value: 'citizen@example.test' } })
  fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
  expect(email).toBeRequired()
  expect(onSubmit.mock.calls[0][0].get('email')).toBe('citizen@example.test')
  expect(screen.getByText('DEMO')).toBeVisible()
})
