import axios from 'axios'
import { apiClient } from '../../../api/client'

import type {
  User,
  LoginRequest,
  LoginResponse,
  RegisterRequest,
} from '../types/auth.types'

export const authService = {
  async register(data: RegisterRequest): Promise<User> {
    const response = await apiClient.post<User>(
      '/api/auth/register',
      data,
    )

    return response.data
  },

  async login(data: LoginRequest): Promise<LoginResponse> {
    const response = await apiClient.post<
      Omit<LoginResponse, 'user'>
    >('/api/auth/login', data)

    const user = await this.me(
      response.data.access_token,
    )

    return {
      ...response.data,
      user,
    }
  },

  async me(token: string): Promise<User> {
    const response = await apiClient.get<User>(
      '/api/auth/me',
      {
        headers: {
          Authorization: `Bearer ${token}`,
        },
      },
    )

    return response.data
  },
}

export function getAuthError(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const status = error.response?.status

    if (status === 401) {
      return 'Invalid email or password.'
    }

    if (status === 403) {
      return 'Access denied. Please contact support.'
    }

    if (status === 409) {
      return 'An account with this email already exists.'
    }

    if (status === 422) {
      return 'Please check the information you entered.'
    }

    if (status === 429) {
      return 'Too many requests. Please try again later.'
    }

    if (!error.response) {
      return 'Unable to connect to the server.'
    }
  }

  return 'Something went wrong. Please try again.'
}
