import { apiClient } from './client'

export interface BackendHealth {
  status: string
  service: string
  version: string
}

export interface DatabaseHealth {
  status: string
  database: string
  connected: boolean
}

export interface AIHealth {
  connected: boolean
  configured_model: string
  model_available: boolean
  available_models: string[]
}

export const healthService = {
  async backend(): Promise<BackendHealth> {
    const response =
      await apiClient.get<BackendHealth>('/api/health')

    return response.data
  },

  async database(): Promise<DatabaseHealth> {
    const response =
      await apiClient.get<DatabaseHealth>('/api/db/health')

    return response.data
  },

  async ai(): Promise<AIHealth> {
    const response =
      await apiClient.get<AIHealth>('/api/ai/health')

    return response.data
  },
}
