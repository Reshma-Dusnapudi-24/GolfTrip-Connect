export interface User {
  id: string
  email: string
  first_name: string
  last_name: string
  phone: string | null
  time_zone: string
  is_active: boolean
  is_email_verified: boolean
  created_at: string
  updated_at: string
}

export interface LoginRequest {
  email: string
  password: string
}

export interface RegisterRequest {
  email: string
  password: string
  first_name: string
  last_name: string
  phone?: string | null
  time_zone: string
}

export interface LoginResponse {
  access_token: string
  token_type: string
  expires_in: number
  user: User
}
