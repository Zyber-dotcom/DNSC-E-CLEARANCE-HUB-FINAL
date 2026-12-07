import { describe, it, expect } from 'vitest'
import { maskId, displayName, firstName, initials, deadlineBadge, splitReasons, pct, countCleared, STUDENT_ID_RE } from './format.js'

describe('format helpers', () => {
  it('masks student numbers like the Hub reports (2026-12345 -> 2026-***45)', () => {
    expect(maskId('2026-12345')).toBe('2026-***45')
    expect(maskId('bad')).toBe('****')
  })
  it('turns "Last, First M." into a readable name', () => {
    expect(displayName('Navarro, Mark D.')).toBe('Mark D. Navarro')
    expect(displayName('Dela Cruz, Ana')).toBe('Ana Dela Cruz')
    expect(displayName('Plain Name')).toBe('Plain Name')
    expect(firstName('Navarro, Mark D.')).toBe('Mark')
    expect(initials('Navarro, Mark D.')).toBe('MN')
    expect(initials('staff_library')).toBe('SL')
  })
  it('checks the student number format', () => {
    expect(STUDENT_ID_RE.test('2026-29417')).toBe(true)
    expect(STUDENT_ID_RE.test("2026-1' OR 1=1")).toBe(false)
  })
  it('describes the deadline like the Hub pages do', () => {
    expect(deadlineBadge({ status: 'OPEN', working_days_remaining: 8 })).toEqual({ text: '8 working days left', tone: 'ok' })
    expect(deadlineBadge({ status: 'OPEN', working_days_remaining: 3 }).tone).toBe('warn')
    expect(deadlineBadge({ status: 'OPEN', working_days_remaining: 1 }).text).toBe('1 working day left')
    expect(deadlineBadge({ status: 'DUE_TODAY' })).toEqual({ text: 'Due today', tone: 'hold' })
    expect(deadlineBadge({ status: 'PAST_DUE', working_days_overdue: 2 }).text).toBe('Past due by 2 working days')
  })
  it('splits importer reject reasons into codes', () => {
    expect(splitReasons('DUPLICATE_STUDENT: already imported; NEGATIVE_FINE: fine -5.00 is negative')).toEqual([
      { code: 'DUPLICATE_STUDENT', text: 'already imported' }, { code: 'NEGATIVE_FINE', text: 'fine -5.00 is negative' }])
  })
  it('counts', () => {
    expect(countCleared([{ status: 'CLEARED' }, { status: 'HOLD' }])).toBe(1)
    expect(pct(11, 40)).toBe(28)
  })
})
