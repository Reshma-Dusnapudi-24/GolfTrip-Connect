import { z } from 'zod'

export const addMemberSchema = z.object({
  email: z.string()
    .trim()
    .toLowerCase()
    .email('Enter a valid registered email address.'),

  role: z.enum([
    'organizer',
    'co_organizer',
    'player',
  ]),
})

export type AddMemberFormValues =
  z.infer<typeof addMemberSchema>
