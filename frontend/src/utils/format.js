// Office codes and wording come from the Hub API (app/clearance.py): three offices, upper case.
export const OFFICES = ['LIBRARY', 'ACCOUNTING', 'STUDENT_AFFAIRS']
export const OFFICE_LABELS = {
  LIBRARY: 'Library',
  ACCOUNTING: 'Accounting / Cashier',
  STUDENT_AFFAIRS: 'Student Affairs',
}
export const OFFICE_HINTS = {
  LIBRARY: 'Borrowed books and fines',
  ACCOUNTING: 'Tuition and fee balance',
  STUDENT_AFFAIRS: 'Org membership and equipment',
}
// What a student should do about a hold. General wording only: no rooms or hours are invented.
export const OFFICE_NEXT_STEP = {
  LIBRARY: 'Return the book(s) and pay any fine at the Library. Ask the Library staff to update your record.',
  ACCOUNTING: 'Pay your balance at the Cashier and keep the receipt. Ask the Cashier to update your record.',
  STUDENT_AFFAIRS: 'Settle your organization or equipment obligation at the Student Affairs office.',
}

export const STUDENT_ID_RE = /^\d{4}-\d{5}$/

/** 2026-12345 -> 2026-***45 (same rule as the Hub's report masking, R16). */
export function maskId(id = '') {
  const m = /^(\d{4})-(\d+)$/.exec(id)
  if (!m || m[2].length < 2) return '****'
  return `${m[1]}-${'*'.repeat(m[2].length - 2)}${m[2].slice(-2)}`
}

/** The API sends "Navarro, Mark D." -> "Mark D. Navarro". Anything else is shown as it is. */
export function displayName(name = '') {
  const i = name.indexOf(',')
  if (i < 1) return name
  const last = name.slice(0, i).trim()
  const first = name.slice(i + 1).trim()
  return first ? `${first} ${last}` : last
}
export function firstName(name = '') {
  const i = name.indexOf(',')
  if (i < 1) return name
  return name.slice(i + 1).trim().split(/\s+/)[0] || name
}
export function initials(name = '') {
  const i = name.indexOf(',')
  const parts = i > 0 ? [name.slice(i + 1).trim().split(/\s+/)[0], name.slice(0, i).trim()] : name.split(/[\s._]+/)
  return parts.filter(Boolean).slice(0, 2).map((p) => p[0].toUpperCase()).join('')
}

/** '2026-12-09' (a calendar day) -> 'Wed, Dec 9, 2026'. Built from the parts so the time zone cannot shift the day. */
export function fmtDay(iso, opts = { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' }) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(iso || ''))
  if (!m) return iso ? String(iso) : '-'
  return new Date(+m[1], +m[2] - 1, +m[3]).toLocaleDateString('en-PH', opts)
}
/** '2026-11-25T04:19:47Z' (a moment in time) -> the reader's local date and time. */
export function fmtDateTime(iso) {
  if (!iso) return '-'
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? String(iso) : d.toLocaleString('en-PH', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })
}

export const statusLabel = (s) => (s === 'CLEARED' ? 'Cleared' : s === 'HOLD' ? 'On hold' : String(s))
export const countCleared = (offices = []) => offices.filter((o) => o.status === 'CLEARED').length
export const pct = (part, whole) => (whole ? Math.round((part / whole) * 100) : 0)
export const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`

/** Text and tone for the deadline badge, from GET /api/deadline. Yellow at 3 working days or fewer. */
export function deadlineBadge(d) {
  if (!d) return { text: '', tone: 'unknown' }
  if (d.status === 'OPEN') return { text: `${plural(d.working_days_remaining, 'working day')} left`, tone: d.working_days_remaining <= 3 ? 'warn' : 'ok' }
  if (d.status === 'DUE_TODAY') return { text: 'Due today', tone: 'hold' }
  if (d.status === 'PAST_DUE') return { text: `Past due by ${plural(d.working_days_overdue, 'working day')}`, tone: 'hold' }
  return { text: `Opens ${fmtDay(d.start_date, { month: 'short', day: 'numeric' })}`, tone: 'unknown' }
}

/** "DUPLICATE_STUDENT: text; NEGATIVE_FINE: text" -> [{code, text}] for the reject log. */
export function splitReasons(reason = '') {
  return reason.split('; ').filter(Boolean).map((part) => {
    const m = /^([A-Z_]+): (.*)$/.exec(part)
    return m ? { code: m[1], text: m[2] } : { code: '', text: part }
  })
}

export function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 2000)
}
