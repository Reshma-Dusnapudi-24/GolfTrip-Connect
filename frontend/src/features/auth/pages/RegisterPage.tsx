import { useState } from 'react'
import { Link, useNavigate, useLocation } from 'react-router-dom'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { LoaderCircle } from 'lucide-react'

import AuthLayout from '../components/AuthLayout'
import { authService, getAuthError } from '../services/auth.service'
import { registerSchema } from '../validation/auth.schema'
import type { RegisterFormData } from '../validation/auth.schema'

const inputClass = 'field'

const fields = [
  { name: 'first_name', label: 'First name', type: 'text', autoComplete: 'given-name' },
  { name: 'last_name', label: 'Last name', type: 'text', autoComplete: 'family-name' },
  { name: 'email', label: 'Email address', type: 'email', autoComplete: 'email' },
  { name: 'phone', label: 'Phone (optional)', type: 'tel', autoComplete: 'tel' },
  { name: 'password', label: 'Password', type: 'password', autoComplete: 'new-password' },
  { name: 'confirm_password', label: 'Confirm password', type: 'password', autoComplete: 'new-password' },
] as const

export default function RegisterPage() {
  const navigate = useNavigate()
  const location = useLocation()
  const [apiError, setApiError] = useState('')

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<RegisterFormData>({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      first_name: '',
      last_name: '',
      email: '',
      phone: '',
      password: '',
      confirm_password: '',
      time_zone:
        Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC',
    },
  })

  async function onSubmit(data: RegisterFormData) {
    setApiError('')

    try {
      await authService.register({
        first_name: data.first_name,
        last_name: data.last_name,
        email: data.email,
        phone: data.phone || null,
        password: data.password,
        time_zone: data.time_zone,
      })

      navigate('/login', {
        replace: true,
        state: { ...(location.state as object | null), registered: true },
      })
    } catch (error) {
      setApiError(getAuthError(error))
    }
  }

  return (
    <AuthLayout>
      <h1 className="text-3xl">
        Create your account
      </h1>

      <p className="text-ink-3 text-sm mt-2 mb-6">
        Start planning your next golf adventure.
      </p>

      {apiError && (
        <div role="alert" className="bg-danger-bg text-danger rounded-md p-3 mb-5 text-sm">
          {apiError}
        </div>
      )}

      <form
        onSubmit={handleSubmit(onSubmit)}
        className="space-y-4"
        noValidate
      >
        {fields.map((field) => (
          <div key={field.name}>
            <label
              htmlFor={field.name}
              className="label"
            >
              {field.label}
            </label>

            <input
              id={field.name}
              type={field.type}
              autoComplete={field.autoComplete}
              className={inputClass}
              aria-invalid={Boolean(errors[field.name])}
              {...register(field.name)}
            />

            {errors[field.name] && (
              <p role="alert" className="text-danger text-xs mt-1">
                {errors[field.name]?.message}
              </p>
            )}
          </div>
        ))}

        <div>
          <label htmlFor="time_zone" className="label">
            Time zone
          </label>

          <input
            id="time_zone"
            className={inputClass}
            aria-invalid={Boolean(errors.time_zone)}
            {...register('time_zone')}
          />

          {errors.time_zone && (
            <p role="alert" className="text-danger text-xs mt-1">
              {errors.time_zone.message}
            </p>
          )}
        </div>

        <p className="text-xs text-ink-3">
          Use a password containing at least 15 characters.
        </p>

        <button
          type="submit"
          disabled={isSubmitting}
          className="btn w-full"
        >
          {isSubmitting && (
            <LoaderCircle size={18} className="animate-spin" />
          )}

          {isSubmitting ? 'Creating account...' : 'Create account'}
        </button>
      </form>

      <p className="text-center text-sm text-ink-3 mt-6">
        Already have an account?{' '}
        <Link to="/login" state={location.state} className="link">
          Sign in
        </Link>
      </p>
    </AuthLayout>
  )
}
