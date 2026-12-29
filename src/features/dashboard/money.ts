import { inr, paise } from '../subscriptions/format.ts'

function units(value: unknown) {
  if (typeof value !== 'string' || !/^-?\d+(\.\d{1,2})?$/.test(value)) return null
  const magnitude = paise(value.replace(/^-/, ''))
  return magnitude === null ? null : value.startsWith('-') ? -magnitude : magnitude
}

function decimal(n: bigint | null) {
  if (n === null) return null
  const digits = (n < 0n ? -n : n).toString().padStart(3, '0')
  return (n < 0n ? '-' : '') + digits.slice(0, -2) + '.' + digits.slice(-2)
}

export const money = (value: unknown) => decimal(units(value))
// Display totals must never present a malformed negative amount as a real figure.
export const nonNegative = (value: unknown) => {
  const amount = money(value)
  return amount === null || amount.startsWith('-') ? null : amount
}
export const positive = (value: unknown) => (units(value) ?? 0n) > 0n
export function formatINR(value: unknown) {
  const valid = money(value)
  return valid === null ? null : inr(valid)
}

export function difference(a: unknown, b: unknown) {
  const left = units(a), right = units(b)
  return left === null || right === null ? null : decimal(left - right)
}

export function percentageChange(current: unknown, previous: unknown) {
  const next = units(current), base = units(previous)
  if (next === null || next < 0n || base === null || base <= 0n) return null
  const change = next - base
  const absolute = change < 0n ? -change : change
  const rounded = (absolute * 10000n * 2n + base) / (base * 2n)
  return decimal(change < 0n ? -rounded : rounded)
}

export function sumCosts(values: unknown[]) {
  let total = 0n
  for (const value of values) {
    const n = units(value)
    if (n === null || n < 0n) return null
    total += n
  }
  return values.length ? decimal(total) : null
}
