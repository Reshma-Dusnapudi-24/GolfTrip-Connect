import { useEffect, useId, useRef } from 'react'
import type { ComponentProps, CSSProperties, ReactNode } from 'react'
import { AlertTriangle, CheckCircle2, Flag, Info, LoaderCircle, X } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'

import { errorText, fieldProblems } from '../lib/api'

type Tone = 'plain' | 'good' | 'warn' | 'danger' | 'gold'

const TONES: Record<Tone, string> = {
  plain: 'bg-stone text-ink-2',
  good: 'bg-good-bg text-good',
  warn: 'bg-warn-bg text-warn',
  danger: 'bg-danger-bg text-danger',
  gold: 'bg-stone text-gold-deep',
}

export function Badge({ tone = 'plain', children }: { tone?: Tone; children: ReactNode }) {
  return <span className={`badge inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-semibold ${TONES[tone]}`}>{children}</span>
}

export function Notice({ tone = 'plain', children, title }: { tone?: Tone; title?: string; children?: ReactNode }) {
  const Icon = tone === 'good' ? CheckCircle2 : tone === 'plain' || tone === 'gold' ? Info : AlertTriangle
  return (
    <div role={tone === 'danger' ? 'alert' : 'status'} className={`flex gap-3 rounded-lg p-4 text-sm ${tone === 'good' ? 'rise' : ''} ${TONES[tone]}`}>
      <Icon size={18} aria-hidden className="mt-0.5 shrink-0" />
      <div className="min-w-0">
        {title && <p className="font-semibold">{title}</p>}
        {children}
      </div>
    </div>
  )
}

export const Problem = ({ error }: { error: unknown }) => (error ? <Notice tone="danger">{errorText(error)}</Notice> : null)

export function Loading({ label = 'Loading' }: { label?: string }) {
  return (
    <div role="status" className="mx-auto w-full max-w-md space-y-3 px-4 py-12 text-ink-3">
      <p className="flex items-center justify-center gap-3"><LoaderCircle size={20} aria-hidden className="animate-spin" /> {label}…</p>
      <div aria-hidden className="space-y-3">
        <div className="skeleton h-4 w-3/4" />
        <div className="skeleton h-4" />
        <div className="skeleton h-4 w-5/6" />
      </div>
    </div>
  )
}

interface QueryLike<T> { data: T | undefined; isPending: boolean; error: unknown; refetch: () => unknown }

/** One loading, error and retry treatment for every read. */
export function Load<T>({ query, children }: { query: QueryLike<T>; children: (data: T) => ReactNode }) {
  if (query.data !== undefined) return <>{children(query.data)}</>
  if (query.isPending) return <Loading />
  return (
    <div className="space-y-3">
      <Problem error={query.error} />
      <button type="button" className="btn-quiet" onClick={() => void query.refetch()}>Try again</button>
    </div>
  )
}

export function Empty({ title, children, icon: Icon = Flag }: { title: string; children?: ReactNode; icon?: LucideIcon }) {
  return (
    <div className="rounded-2xl border border-line bg-gradient-to-b from-paper to-stone/60 px-6 py-10 text-center">
      <span aria-hidden className="mx-auto mb-4 grid size-16 place-items-center rounded-full border border-gold-light bg-paper text-gold shadow-card"><Icon size={28} /></span>
      <p className="font-display text-xl">{title}</p>
      {children && <div className="mx-auto mt-2 max-w-md text-ink-3">{children}</div>}
    </div>
  )
}

export function Section({ title, action, children, note, icon: Icon }: { title: string; note?: ReactNode; action?: ReactNode; children: ReactNode; icon?: LucideIcon }) {
  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          {Icon && <span aria-hidden className="grid size-11 shrink-0 place-items-center rounded-xl bg-navy text-gold-light shadow-card"><Icon size={20} /></span>}
          <div>
            <h2 className="text-2xl">{title}</h2>
            {note && <p className="hint mt-0.5">{note}</p>}
          </div>
        </div>
        {action}
      </div>
      {children}
    </section>
  )
}

export function Field({ label, hint, children }: { label: string; hint?: ReactNode; children: (props: { id: string; 'aria-describedby'?: string }) => ReactNode }) {
  const id = useId()
  return (
    <div>
      <label htmlFor={id} className="label">{label}</label>
      {children({ id, 'aria-describedby': hint ? `${id}-hint` : undefined })}
      {hint && <p id={`${id}-hint`} className="hint mt-1">{hint}</p>}
    </div>
  )
}

type InputProps = Omit<ComponentProps<'input'>, 'id'> & { label: string; hint?: ReactNode; error?: string }

export function Input({ label, hint, error, className = '', ...rest }: InputProps) {
  const shown = error ? <><span role="alert" className="block font-semibold text-danger">{error}</span>{hint}</> : hint
  return <Field label={label} hint={shown}>{(p) => <input className={`field ${error ? '!border-danger' : ''} ${className}`} aria-invalid={Boolean(error)} {...p} {...rest} />}</Field>
}

export function TextArea({ label, hint, ...rest }: Omit<ComponentProps<'textarea'>, 'id'> & { label: string; hint?: ReactNode }) {
  return <Field label={label} hint={hint}>{(p) => <textarea rows={3} className="field" {...p} {...rest} />}</Field>
}

export function Select({ label, hint, options, ...rest }: Omit<ComponentProps<'select'>, 'id' | 'children'> & { label: string; hint?: ReactNode; options: readonly (readonly [string, string])[] }) {
  return (
    <Field label={label} hint={hint}>
      {(p) => (
        <select className="field" {...p} {...rest}>
          {options.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
        </select>
      )}
    </Field>
  )
}

export function Check({ label, hint, ...rest }: Omit<ComponentProps<'input'>, 'id' | 'type'> & { label: ReactNode; hint?: ReactNode }) {
  return (
    <label className="flex min-h-11 items-start gap-3 py-2">
      <input type="checkbox" className="mt-0.5 size-5 shrink-0 accent-gold" {...rest} />
      <span>{label}{hint && <span className="hint block">{hint}</span>}</span>
    </label>
  )
}

/** Native dialog: focus trap, Escape and inert background come from the browser. */
export function Dialog({ title, onClose, children, wide }: { title: string; onClose: () => void; children: ReactNode; wide?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null)
  const id = useId()
  useEffect(() => {
    const node = ref.current
    const opener = document.activeElement as HTMLElement | null
    node?.showModal()
    return () => { node?.close(); opener?.focus?.() }
  }, [])
  return (
    <dialog
      ref={ref} aria-labelledby={id} onCancel={(e) => { e.preventDefault(); onClose() }}
      className={`m-auto max-h-[90dvh] w-[calc(100vw-2rem)] overflow-y-auto rounded-xl border border-line bg-paper p-0 text-ink shadow-xl backdrop:bg-navy/60 ${wide ? 'max-w-3xl' : 'max-w-lg'}`}
    >
      <div className="sticky top-0 z-10 flex items-start justify-between gap-4 border-b border-line bg-paper px-5 py-4 sm:px-6">
        <h2 id={id} className="text-2xl">{title}</h2>
        <button type="button" onClick={onClose} aria-label="Close" className="-mr-2 grid size-11 shrink-0 place-items-center rounded-md hover:bg-stone"><X size={20} aria-hidden /></button>
      </div>
      <div className="space-y-5 px-5 py-5 sm:px-6">{children}</div>
    </dialog>
  )
}

interface MutationLike { isPending: boolean; error: unknown }

/** Standard form footer: shows the problem and blocks double submits. */
export function Submit({ action, children, disabled }: { action: MutationLike; children: ReactNode; disabled?: boolean }) {
  const footer = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const form = footer.current?.closest('form')
    const marked = fieldProblems(action.error).flatMap(({ field }) => {
      const name = field.split('.').pop()
      return name ? [...(form?.querySelectorAll<HTMLElement>(`[name="${CSS.escape(name)}"]`) ?? [])] : []
    })
    const clear = (event: Event) => (event.target as HTMLElement).removeAttribute('aria-invalid')
    marked.forEach((box) => { box.setAttribute('aria-invalid', 'true'); box.addEventListener('input', clear, { once: true }) })
    marked[0]?.focus()
    return () => marked.forEach((box) => { box.removeAttribute('aria-invalid'); box.removeEventListener('input', clear) })
  }, [action.error])
  return (
    <div ref={footer} className="space-y-3">
      <Problem error={action.error} />
      <button type="submit" className="btn w-full sm:w-auto" disabled={disabled || action.isPending}>
        {action.isPending && <LoaderCircle size={18} aria-hidden className="animate-spin" />}
        {children}
      </button>
    </div>
  )
}

export function Form({ onSubmit, children }: { onSubmit: (data: FormData) => void; children: ReactNode }) {
  return <form className="space-y-5" onSubmit={(e) => { e.preventDefault(); onSubmit(new FormData(e.currentTarget)) }}>{children}</form>
}


export function Stat({ label, value, tone, hint, icon: Icon, oneLine }: { label: string; value: ReactNode; tone?: 'danger' | 'warn' | 'good'; hint?: string; icon?: LucideIcon; oneLine?: boolean }) {
  const colour = tone === 'danger' ? 'text-danger' : tone === 'warn' ? 'text-warn' : tone === 'good' ? 'text-good' : ''
  const chip = tone === 'danger' ? 'bg-danger-bg text-danger' : tone === 'warn' ? 'bg-warn-bg text-warn' : tone === 'good' ? 'bg-good-bg text-good' : 'bg-gold-light/25 text-gold-deep'
  // An amount is never broken: a long one is set just small enough to fit the width of its own card.
  const fit = oneLine && typeof value === 'string' ? ({ '--fit': `${170 / value.length}cqi` } as CSSProperties) : undefined
  return (
    <div className="card @container relative min-w-0 !p-3.5 transition-shadow hover:shadow-lift sm:!p-5">
      <dt className={`text-xs font-semibold uppercase tracking-[0.08em] text-ink-3 ${Icon ? 'sm:pr-12' : ''}`}>{label}</dt>
      {Icon && <span aria-hidden className={`absolute hidden place-items-center sm:grid ${fit ? 'right-3 top-3 size-8 rounded-lg' : 'right-4 top-4 size-10 rounded-xl'} ${chip}`}><Icon size={19} /></span>}
      <dd style={fit} className={`money mt-2 font-display sm:mt-3 ${fit ? 'whitespace-nowrap text-[length:min(1.5rem,var(--fit))] sm:text-[length:min(1.875rem,var(--fit))]' : 'break-words text-2xl sm:text-3xl'} ${colour}`}>{value}</dd>
      {hint && <dd className="hint mt-1">{hint}</dd>}
    </div>
  )
}
