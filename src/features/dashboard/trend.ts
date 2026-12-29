import { dateOnly } from './actions.ts'
import { difference, money, percentageChange } from './money.ts'

type Period = { start: string | null; end: string | null }
type Observation = { month: string; amount: string | null }
type Change = { subject: string; date: string | null; change: string | null }

const day = 86_400_000
const startOf = (month: string) => Date.parse(month + '-01T00:00:00Z')
function following(start: number) {
  const date = new Date(start)
  date.setUTCMonth(date.getUTCMonth() + 1)
  return date.getTime()
}

export function spendingTrend(observed: Observation[], coverage: Period[], through: string | null, changes: Change[]) {
  const [previous, latest] = [...observed].sort((a,b) => a.month.localeCompare(b.month)).slice(-2)
  if (!previous || !latest || !through || !dateOnly(through) ||
    !dateOnly(previous.month + '-01') || !dateOnly(latest.month + '-01'))
    return null
  const start = startOf(previous.month), latestStart = startOf(latest.month), end = following(latestStart)
  if (following(start) !== latestStart || Date.parse(through) < end - day) return null
  const periods = coverage.flatMap(period => {
    const start = dateOnly(period.start), end = dateOnly(period.end)
    return start && end ? [{ start: Date.parse(start), end: Date.parse(end) }] : []
  })
  for (let date = start; date < end; date += day) {
    if (!periods.some(period => period.start <= date && date <= period.end)) return null
  }
  const before = money(previous.amount), after = money(latest.amount)
  if (before === null || after === null || before.startsWith('-') || after.startsWith('-')) return null
  const amount = difference(after, before)!
  const direction = amount === '0.00' ? 'unchanged' : amount.startsWith('-') ? 'decreased' : 'increased'
  const contributors = direction === 'unchanged' ? [] : changes.filter(change =>
    change.date?.startsWith(latest.month + '-') && change.change !== null && change.change !== '0.00' &&
    change.change.startsWith('-') === (direction === 'decreased'))
  return {
    previous: previous.month, latest: latest.month, direction,
    amount: amount.replace(/^-/, ''), percent: percentageChange(after, before)?.replace(/^-/, '') ?? null,
    observations: contributors.map(change => ({ subject: change.subject, amount: change.change!.replace(/^-/, '') })),
  }
}
