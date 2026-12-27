import type { ReactNode } from 'react'

import Brand from '../../../ui/Brand'
import { Photo } from '../../../ui/Photo'
import { SCENES } from '../../../ui/photos'

const STAGES = [
  ['Decide', 'Compare real options and vote with your reasons.'],
  ['Commit and pay', 'Everyone sees exactly what they owe, and why.'],
  ['Play', 'Score every round, with or without signal.'],
  ['Remember', 'Close the books and keep the story.'],
]

export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="on-navy relative isolate min-h-screen bg-navy text-canvas">
      {/* Fixed, so the picture always covers the screen however tall the form grows. */}
      <div aria-hidden className="fixed inset-0 -z-10 overflow-hidden">
        <Photo scene={SCENES.sunrise} eager className="kenburns" />
        <div className="absolute inset-0 bg-gradient-to-b from-navy/75 via-navy/50 to-navy/70 lg:bg-gradient-to-r lg:from-navy/90 lg:via-navy/55 lg:to-navy/10" />
      </div>
      <div className="mx-auto grid min-h-screen max-w-[1280px] content-center items-center gap-10 px-4 py-10 sm:px-8 lg:grid-cols-[1.15fr_1fr] lg:gap-16">
        <section className="rise">
          <Brand />
          <p className="mt-8 max-w-xl font-display text-4xl leading-tight tracking-tight sm:text-6xl">The golf trip everyone agrees on.</p>
          <ol className="mt-10 hidden max-w-xl gap-x-8 gap-y-6 sm:grid sm:grid-cols-2">
            {STAGES.map(([title, body]) => (
              <li key={title} className="border-t border-gold-light/60 pt-3">
                <p className="font-semibold text-gold-light">{title}</p>
                <p className="mt-1 text-sm text-canvas/85">{body}</p>
              </li>
            ))}
          </ol>
        </section>
        <main className="rise w-full max-w-md justify-self-center rounded-2xl border border-line bg-paper/95 p-6 text-ink shadow-2xl backdrop-blur-sm [animation-delay:120ms] sm:p-9 lg:justify-self-end [&_:focus-visible]:!outline-gold">
          {children}
        </main>
      </div>
    </div>
  )
}
