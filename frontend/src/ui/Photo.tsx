import type { ReactNode } from 'react'

import type { Scene } from './photos'

/** A decorative picture that fills its parent. Offline or missing, the colour behind it shows instead. */
export function Photo({ scene, className = '', eager, later, sizes = '100vw' }: { scene: Scene; className?: string; eager?: boolean; later?: boolean; sizes?: string }) {
  return (
    <img src={scene.src} srcSet={`${scene.small} 720w, ${scene.src} ${scene.width}w`} sizes={sizes} alt="" aria-hidden
      loading={eager ? 'eager' : 'lazy'} fetchPriority={later ? 'low' : 'auto'} decoding="async" className={`absolute inset-0 size-full object-cover ${className}`} />
  )
}

/** The navy banner at the top of a page: photograph, shade for readability, then the words. */
export function Hero({ scene, children, className = '' }: { scene: Scene; children: ReactNode; className?: string }) {
  return (
    <div className={`on-navy relative isolate overflow-hidden bg-navy text-canvas ${className}`}>
      {/* Low priority: on a slow connection the trip's data comes first. */}
      <Photo scene={scene} eager later className="kenburns -z-20" />
      <div aria-hidden className="shade absolute inset-0 -z-10" />
      {children}
    </div>
  )
}

export function PageHero({ scene, eyebrow, title, children }: { scene: Scene; eyebrow: string; title: string; children?: ReactNode }) {
  return (
    <Hero scene={scene}>
      <div className="rise mx-auto max-w-[1280px] px-4 py-10 sm:px-8 sm:py-14">
        <p className="text-xs font-semibold uppercase tracking-[0.1em] text-gold-light">{eyebrow}</p>
        <h1 className="mt-2 text-4xl sm:text-5xl">{title}</h1>
        {children && <p className="mt-3 max-w-xl text-canvas/90">{children}</p>}
      </div>
    </Hero>
  )
}
