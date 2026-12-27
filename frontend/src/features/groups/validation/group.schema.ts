import { z } from 'zod'

// The same rule as group_name in backend/app/core/validation.py; keep the two together.
// Letters in any script (with their accents and vowel signs), numbers and spaces.
const ALLOWED = /^(?:(?![\u115f\u1160\u3164\uffa0])\p{L}(?:(?!\p{Variation_Selector})[\p{Mn}\p{Mc}])*|\p{Nd}| )*$/u
const LETTER = /(?![\u115f\u1160\u3164\uffa0])\p{L}/u

export const groupCreateSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, 'Group name is required.')
    .max(150, 'Group name cannot exceed 150 characters.')
    .superRefine((name, context) => {
      if (!name) return
      const message = !ALLOWED.test(name) ? 'Use only letters, numbers and spaces.'
        : !LETTER.test(name) ? 'Include at least one letter.' : null
      if (message) context.addIssue({ code: 'custom', message })
    }),

  description: z
    .string()
    .trim()
    .max(2000, 'Description cannot exceed 2000 characters.'),
})

export type GroupCreateFormValues = z.infer<
  typeof groupCreateSchema
>
