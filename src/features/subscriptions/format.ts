import type { Analysis, Choices } from './types'

const grouping = new Intl.NumberFormat('en-IN')
export function inr(value?: string | null) {
  if (!value || !/^-?\d+(\.\d{1,2})?$/.test(value)) return '—'
  const [whole, fraction = ''] = value.replace('-', '').split('.')
  return (value.startsWith('-') ? '−' : '') + '₹' + grouping.format(BigInt(whole)) + '.' + fraction.padEnd(2, '0')
}

export function displayDate(value?: string | null) {
  return value ? new Date(value + 'T00:00:00').toLocaleDateString('en-IN', {
    day: 'numeric', month: 'short', year: 'numeric',
  }) : '—'
}

export function safeText(value: string) {
  return value.replace(/(?:https?:\/\/|www\.)\S+|(?:bearer\s+|(?:token|secret|authorization|api[_ -]?key|signature|credential|resume_job_id)\s*[:=]\s*(?:bearer\s+)?)\S+/gi, '[hidden]')
}

export function merchant(id: string) {
  const name = id.slice(id.indexOf(':') + 1)
  return name === 'icloud' ? 'iCloud' : safeText(name).replace(/\b\w/g, c => c.toUpperCase())
}

export const eligible = (a: Analysis) => a.candidates.filter(c =>
  c.confidence === 'strong' && c.annual_projection != null && !a.excluded_ids.includes(c.subscription_id)
  && !['uncertain', 'non_subscription'].includes(c.merchant.category))

export const protectedId = (choices: Choices, id: string) =>
  choices[id] === 'protected' || choices[id] === 'essential'
