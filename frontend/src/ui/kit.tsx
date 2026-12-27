/* Visual building blocks. They only draw values they are given: nothing here works out money or scores. */
import type { ReactNode } from 'react'
import type { LucideIcon } from 'lucide-react'

const AVATARS = ['bg-navy text-canvas', 'bg-gold text-canvas', 'bg-good text-canvas', 'bg-navy-2 text-gold-light', 'bg-gold-light text-navy', 'bg-ink-2 text-canvas']
const initials = (name: string) => name.trim().split(/\s+/).map((w) => w[0]).filter(Boolean).slice(0, 2).join('').toUpperCase()
const shade = (name: string) => AVATARS[[...name].reduce((n, c) => n + c.charCodeAt(0), 0) % AVATARS.length]
const SIZES = { sm: 'size-7 text-[0.65rem]', md: 'size-10 text-sm', lg: 'size-14 text-lg' }

/** Initials in a circle. The name is always written next to it, so it is hidden from screen readers. */
export function Avatar({ name, size = 'md', className = '' }: { name: string; size?: keyof typeof SIZES; className?: string }) {
  return <span aria-hidden data-initials={initials(name)} className={`avatar grid shrink-0 place-items-center rounded-full font-semibold ${SIZES[size]} ${shade(name)} ${className}`} />
}

export function AvatarStack({ names, max = 5, size = 'sm' }: { names: string[]; max?: number; size?: keyof typeof SIZES }) {
  if (!names.length) return null
  return (
    <span aria-hidden className="flex items-center">
      {names.slice(0, max).map((n, i) => <Avatar key={`${n}${i}`} name={n} size={size} className="-ml-2 ring-2 ring-paper first:ml-0" />)}
      {names.length > max && <span data-initials={`+${names.length - max}`} className={`avatar -ml-2 grid place-items-center rounded-full bg-stone font-semibold text-ink ring-2 ring-paper ${SIZES[size]}`} />}
    </span>
  )
}

export function IconChip({ icon: Icon, tone = 'gold', size = 'md' }: { icon: LucideIcon; tone?: 'gold' | 'navy' | 'good' | 'warn' | 'danger'; size?: 'sm' | 'md' }) {
  const tones = { gold: 'bg-gold-light/25 text-gold-deep', navy: 'bg-navy text-gold-light', good: 'bg-good-bg text-good', warn: 'bg-warn-bg text-warn', danger: 'bg-danger-bg text-danger' }
  return <span aria-hidden className={`grid shrink-0 place-items-center rounded-xl ${size === 'sm' ? 'size-9' : 'size-11'} ${tones[tone]}`}><Icon size={size === 'sm' ? 18 : 21} /></span>
}

const share = (value: number, max: number) => (max > 0 ? Math.min(100, Math.max(0, (100 * value) / max)) : 0)

export function Meter({ value, max, tone = 'gold', className = '' }: { value: number; max: number; tone?: 'gold' | 'good' | 'danger'; className?: string }) {
  const tones = { gold: 'bg-gradient-to-r from-gold to-gold-light', good: 'bg-good', danger: 'bg-danger' }
  return <span aria-hidden className={`block h-2 overflow-hidden rounded-full bg-stone ${className}`}><span className={`bar block h-full rounded-full ${tones[tone]}`} style={{ width: `${share(value, max)}%` }} /></span>
}

export function Ring({ value, max, caption, dark }: { value: number; max: number; caption: string; dark?: boolean }) {
  const percent = Math.round(share(value, max))
  return (
    <div role="img" aria-label={`${percent}% ${caption}`} className="relative grid size-36 shrink-0 place-items-center">
      <svg viewBox="0 0 120 120" aria-hidden className="absolute inset-0 -rotate-90">
        <circle cx="60" cy="60" r="52" fill="none" strokeWidth="11" className={dark ? 'stroke-canvas/15' : 'stroke-stone'} />
        <circle cx="60" cy="60" r="52" fill="none" strokeWidth="11" strokeLinecap="round" pathLength="100" strokeDasharray={`${percent} 100`} className="ring-fill stroke-gold-light" />
      </svg>
      <span aria-hidden className="text-center"><span className="money block font-display text-3xl">{percent}%</span><span className={`block text-xs ${dark ? 'text-canvas/80' : 'text-ink-3'}`}>{caption}</span></span>
    </div>
  )
}

const SLICES = ['#0b1035', '#d6b46e', '#2c5f45', '#8c6b24', '#6b73a8', '#cfc7b6']

/** A ring of parts with its own legend, so no colour has to be told apart to read it. */
export function Donut({ slices, centre, label }: { slices: { key: string; label: string; value: number; text: string }[]; centre: ReactNode; label: string }) {
  const total = slices.reduce((n, s) => n + s.value, 0)
  const starts = slices.map((_, i) => share(slices.slice(0, i).reduce((n, s) => n + s.value, 0), total))
  return (
    <div className="flex flex-wrap items-center gap-6">
      <div role="img" aria-label={label} className="relative mx-auto grid size-44 shrink-0 place-items-center">
        <svg viewBox="0 0 120 120" aria-hidden className="absolute inset-0 -rotate-90">
          {slices.map((s, i) => <circle key={s.key} cx="60" cy="60" r="48" fill="none" strokeWidth="18" stroke={SLICES[i % SLICES.length]} pathLength="100"
            strokeDasharray={`${Math.max(share(s.value, total) - 0.8, 0)} 100`} strokeDashoffset={-starts[i]} />)}
        </svg>
        <span className="px-5 text-center">{centre}</span>
      </div>
      <ul className="min-w-0 flex-1 basis-44 space-y-2.5 text-sm">
        {slices.map((s, i) => (
          <li key={s.key} className="flex items-center gap-3">
            <span aria-hidden className="size-3 shrink-0 rounded-full" style={{ background: SLICES[i % SLICES.length] }} />
            <span className="min-w-0 flex-1">{s.label}</span><span className="money whitespace-nowrap font-semibold">{s.text}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}
