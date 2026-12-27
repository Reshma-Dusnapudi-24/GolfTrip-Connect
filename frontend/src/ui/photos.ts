/* CC0 golf photography, stored with the app. Sources: assets/photos/CREDITS.md */
import coast from '../assets/photos/coast.webp'
import coastSm from '../assets/photos/coast-sm.webp'
import dawn from '../assets/photos/dawn.webp'
import dawnSm from '../assets/photos/dawn-sm.webp'
import desert from '../assets/photos/desert.webp'
import desertSm from '../assets/photos/desert-sm.webp'
import evening from '../assets/photos/evening.webp'
import eveningSm from '../assets/photos/evening-sm.webp'
import flag from '../assets/photos/flag.webp'
import flagSm from '../assets/photos/flag-sm.webp'
import links from '../assets/photos/links.webp'
import linksSm from '../assets/photos/links-sm.webp'
import resort from '../assets/photos/resort.webp'
import resortSm from '../assets/photos/resort-sm.webp'
import sunrise from '../assets/photos/sunrise.webp'
import sunriseSm from '../assets/photos/sunrise-sm.webp'

export interface Scene { src: string; small: string; width: number }

export const SCENES = {
  sunrise: { src: sunrise, small: sunriseSm, width: 1024 },
  coast: { src: coast, small: coastSm, width: 1600 },
  links: { src: links, small: linksSm, width: 1024 },
  desert: { src: desert, small: desertSm, width: 1600 },
  resort: { src: resort, small: resortSm, width: 1600 },
  evening: { src: evening, small: eveningSm, width: 1600 },
  dawn: { src: dawn, small: dawnSm, width: 1600 },
  flag: { src: flag, small: flagSm, width: 1024 },
} satisfies Record<string, Scene>

const COVERS: Scene[] = Object.values(SCENES)

/** Words that say what kind of country a place is. The picture shows that kind of scenery, never the place itself. */
const SCENERY: [RegExp, Scene][] = [
  [/desert|scottsdale|arizona|phoenix|palm|vegas|mesa|cactus/i, SCENES.desert],
  [/coast|beach|ocean|island|bay|harbou?r|sea|links|myrtle|bandon|pebble|kiawah|ireland|scotland/i, SCENES.coast],
  [/lake|river|water|pond|creek|falls|marlowe/i, SCENES.sunrise],
  [/mountain|hill|highland|ridge|valley|alp|colorado/i, SCENES.links],
  [/sand|pine|dune|forest|wood|carolina/i, SCENES.dawn],
  [/resort|lodge|villa|casita|spa|cabin|inn|hotel/i, SCENES.resort],
]

/** A steady picture for a trip, option or group: scenery that suits its words, or one chosen by its id. */
export const coverFor = (id: string, words?: string | null): Scene =>
  SCENERY.find(([pattern]) => words && pattern.test(words))?.[1]
  ?? COVERS[[...id].reduce((sum, c) => (sum * 31 + c.charCodeAt(0)) >>> 0, 0) % COVERS.length]
