import { useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { Eye, EyeOff, LoaderCircle } from 'lucide-react'

import AuthLayout from '../components/AuthLayout'
import { authService, getAuthError } from '../services/auth.service'
import { remember } from '../services/session'
import { useAuthStore } from '../store/auth.store'
import { loginSchema } from '../validation/auth.schema'
import type { LoginFormData } from '../validation/auth.schema'

const inputClass = 'field'

export default function LoginPage() {
  const location = useLocation()
  const setSession = useAuthStore((state) => state.setSession)

  const [showPassword, setShowPassword] = useState(false)
  const [apiError, setApiError] = useState('')

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginFormData>({
    resolver: zodResolver(loginSchema),
    defaultValues: {
      email: '',
      password: '',
    },
  })

  async function onSubmit(data: LoginFormData) {
    setApiError('')

    try {
      const response = await authService.login(data)
      setSession(response)
      await remember(response.user)
    } catch (error) {
      setApiError(getAuthError(error))
    }
  }

  return (
    <AuthLayout>
      <h1 className="text-3xl">
        Welcome back
      </h1>

      <p className="text-ink-3 text-sm mt-2 mb-8">
        Sign in to your golf trip workspace.
      </p>

      {(location.state as { registered?: boolean } | null)?.registered && !apiError && (
        <p role="status" className="mb-5 rounded-md bg-good-bg p-3 text-sm text-good">
          Your account is ready. Sign in to continue.
        </p>
      )}

      {apiError && (
        <div role="alert" className="bg-danger-bg text-danger rounded-md p-3 mb-5 text-sm">
          {apiError}
        </div>
      )}

      <form
        onSubmit={handleSubmit(onSubmit)}
        className="space-y-5"
        noValidate
      >
        <div>
          <label htmlFor="email" className="label">
            Email address
          </label>

          <input
            id="email"
            type="email"
            autoComplete="email"
            placeholder="you@example.com"
            className={inputClass}
            aria-invalid={Boolean(errors.email)}
            {...register('email')}
          />

          {errors.email && (
            <p role="alert" className="text-danger text-xs mt-2">
              {errors.email.message}
            </p>
          )}
        </div>

        <div>
          <label htmlFor="password" className="label">
            Password
          </label>

          <div className="relative">
            <input
              id="password"
              type={showPassword ? 'text' : 'password'}
              autoComplete="current-password"
              placeholder="Enter your password"
              className={`${inputClass} pr-12`}
              aria-invalid={Boolean(errors.password)}
              {...register('password')}
            />

            <button
              type="button"
              aria-label={showPassword ? 'Hide password' : 'Show password'}
              onClick={() => setShowPassword(!showPassword)}
              className="absolute right-0 top-0 grid size-11 place-items-center rounded-md text-ink-3"
            >
              {showPassword ? <EyeOff size={19} /> : <Eye size={19} />}
            </button>
          </div>

          {errors.password && (
            <p role="alert" className="text-danger text-xs mt-2">
              {errors.password.message}
            </p>
          )}
        </div>

        <button
          type="submit"
          disabled={isSubmitting}
          className="btn w-full"
        >
          {isSubmitting && (
            <LoaderCircle size={18} className="animate-spin" />
          )}

          {isSubmitting ? 'Signing in...' : 'Sign in'}
        </button>
      </form>

      <p className="text-center text-sm text-ink-3 mt-7">
        New to GolfTrip Connect?{' '}
        <Link to="/register" state={location.state} className="link">
          Create account
        </Link>
      </p>
    </AuthLayout>
  )
}
