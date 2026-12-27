import axios from 'axios'

/**
 * Same origin on purpose: Vite (or the production proxy) forwards /api to the backend, which
 * lets the session cookie stay HttpOnly and SameSite=Strict.
 */
export const API_BASE_URL = window.location.origin

export const apiClient = axios.create({ baseURL: API_BASE_URL, timeout: 15000 })
