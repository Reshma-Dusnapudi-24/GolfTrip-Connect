import { z } from 'zod'

export const loginSchema = z.object({
  email: z
    .string()
    .trim()
    .toLowerCase()
    .email('Enter a valid email address'),

  password: z
    .string()
    .min(1, 'Password is required')
    .max(128, 'Password is too long'),
})

export const registerSchema = z
  .object({
    first_name: z
      .string()
      .trim()
      .min(1, 'First name is required')
      .max(100)
      .regex(/\p{L}/u, 'First name needs at least one letter'),

    last_name: z
      .string()
      .trim()
      .min(1, 'Last name is required')
      .max(100)
      .regex(/\p{L}/u, 'Last name needs at least one letter'),

    email: z
      .string()
      .trim()
      .toLowerCase()
      .email('Enter a valid email address'),

    password: z
      .string()
      .min(
        15,
        'Password must contain at least 15 characters',
      )
      .max(128),

    confirm_password: z
      .string()
      .min(1, 'Confirm your password'),

    phone: z
      .string()
      .trim()
      .max(30)
      .refine((v) => !v || (/^\+?[0-9 ().-]+$/.test(v) && v.replace(/\D/g, '').length >= 7), 'Enter a phone number with at least 7 digits'),

    time_zone: z
      .string()
      .min(1, 'Time zone is required')
      .max(100),
  })
  .refine(
    (data) => data.password === data.confirm_password,
    {
      message: 'Passwords do not match',
      path: ['confirm_password'],
    },
  )

export type LoginFormData = z.infer<typeof loginSchema>

export type RegisterFormData = z.infer<
  typeof registerSchema
>
