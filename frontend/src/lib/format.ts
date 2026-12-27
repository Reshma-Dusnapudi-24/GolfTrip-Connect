// Building a formatter costs far more than using one, and a money screen formats hundreds of values.
const made = new Map<string, Intl.NumberFormat | Intl.DateTimeFormat>()
function formatter<T extends Intl.NumberFormat | Intl.DateTimeFormat>(key: string, make: () => T): T {
  let found = made.get(key)
  if (!found) made.set(key, found = make())
  return found as T
}

export const money = (value: string | number | null | undefined, currency = 'USD') =>
  value === null || value === undefined
    ? 'Unknown'
    : formatter(currency, () => new Intl.NumberFormat('en-US', { style: 'currency', currency })).format(Number(value))

/** Sums are done in whole cents, never in fractions of a dollar. */
export const cents = (value: string) => Math.round(Number(value) * 100)
export const dollars = (value: number) => (value / 100).toFixed(2)

/** Calendar dates have no time zone, so they are never shifted. */
export const day = (value: string | null | undefined) =>
  value
    ? formatter('day', () => new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' })).format(new Date(value.slice(0, 10)))
    : 'Not set'

/** Server sentences carry plain ISO dates; show them the way every other date is shown. */
export const withDates = (sentence: string) => sentence.replace(/\b\d{4}-\d{2}-\d{2}\b/g, (d) => day(d))

export const moment = (value: string, timeZone?: string) =>
  formatter(`moment ${timeZone ?? ''}`, () => new Intl.DateTimeFormat('en-US', {
    weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit', timeZone, timeZoneName: timeZone ? 'short' : undefined,
  })).format(new Date(value))

export const words = (value: string) => {
  const text = value.replaceAll('_', ' ')
  return text.charAt(0).toUpperCase() + text.slice(1)
}

export const today = () => {
  const now = new Date()
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
}

export const myZone = Intl.DateTimeFormat().resolvedOptions().timeZone

/** Turns "2027-05-01T08:00" as read on a clock in `zone` into an exact moment. */
export function zonedToIso(local: string, zone: string): string {
  const asUtc = Date.parse(`${local}Z`)
  const offset = (at: number) => {
    const parts = Object.fromEntries(
      new Intl.DateTimeFormat('en-US', {
        timeZone: zone, hourCycle: 'h23', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit',
      }).formatToParts(new Date(at)).map((p) => [p.type, p.value]),
    )
    return Date.parse(`${parts.year}-${parts.month}-${parts.day}T${parts.hour}:${parts.minute}:${parts.second}Z`) - at
  }
  const first = asUtc - offset(asUtc)
  return new Date(asUtc - offset(first)).toISOString() // second pass settles daylight-saving changes
}

export const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`

/** Reading form fields. */
export const text = (data: FormData, key: string) => String(data.get(key) ?? '').trim()
export const optional = (data: FormData, key: string) => text(data, key) || null
