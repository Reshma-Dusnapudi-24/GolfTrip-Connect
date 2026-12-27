import { Flag } from 'lucide-react'

/** The product name in our own type with our own flag emblem. No company logo until an approved one is supplied. */
export default function Brand({ compact }: { compact?: boolean }) {
  return (
    <span className="flex items-center gap-3 font-display text-xl tracking-tight">
      <span aria-hidden className="grid size-10 shrink-0 place-items-center rounded-full border border-gold-light/70 bg-gradient-to-br from-navy-2 to-navy text-gold-light"><Flag size={18} /></span>
      <span className={compact ? 'sr-only md:not-sr-only' : ''}>GolfTrip Connect</span>
    </span>
  )
}
