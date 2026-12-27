export interface Item { key: string; value: string; suppressed: boolean }
export interface Profile { consent: boolean; share_with_golftrip: boolean; items: Item[] }

export const KEYS = [
  ['home_airport', 'Home airport'], ['budget', 'Usual budget'], ['room', 'Room'], ['course_quality', 'Course quality'], ['difficulty', 'Difficulty'],
  ['travel', 'Travel'], ['dining', 'Dining'], ['loyalty', 'Loyalty programs'], ['other', 'Other'],
] as const
