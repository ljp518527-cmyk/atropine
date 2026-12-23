import axios from 'axios'
import type { ApiEnvelope } from '@/types/api'

export const http = axios.create({
  baseURL: '/api/v1',
  timeout: 30000
})

export async function apiGet<T>(url: string, params?: Record<string, unknown>, mode?: 'live' | 'demo'): Promise<T> {
  const headers: Record<string, string> = {}
  if (mode) headers['X-Atropine-Mode'] = mode
  const res = await http.get<ApiEnvelope<T>>(url, { params, headers })
  if (!res.data.success) {
    throw new Error(res.data.error?.message || 'API Request Failed')
  }
  return res.data.data
}

export async function apiPost<T>(url: string, body?: unknown, mode?: 'live' | 'demo'): Promise<T> {
  const headers: Record<string, string> = {}
  if (mode) headers['X-Atropine-Mode'] = mode
  const res = await http.post<ApiEnvelope<T>>(url, body ?? {}, { headers })
  if (!res.data.success) {
    throw new Error(res.data.error?.message || 'API Request Failed')
  }
  return res.data.data
}

export async function apiPut<T>(url: string, body?: unknown): Promise<T> {
  const res = await http.put<ApiEnvelope<T>>(url, body ?? {})
  if (!res.data.success) {
    throw new Error(res.data.error?.message || 'API Request Failed')
  }
  return res.data.data
}

export async function apiDelete<T>(url: string, body?: unknown): Promise<T> {
  const res = await http.delete<ApiEnvelope<T>>(url, { data: body ?? {} })
  if (!res.data.success) {
    throw new Error(res.data.error?.message || 'API Request Failed')
  }
  return res.data.data
}

export function formatBytes(bytes: number | null | undefined, decimals = 1): string {
  if (bytes === null || bytes === undefined || Number.isNaN(bytes)) return 'N/A'
  if (bytes === 0) return '0 B'
  const k = 1024
  const sizes = ['B', 'KB', 'MB', 'GB', 'TB']
  const i = Math.floor(Math.log(bytes) / Math.log(k))
  return `${(bytes / Math.pow(k, i)).toFixed(decimals)} ${sizes[i]}`
}

export function formatMetric(val: number | null | undefined, unit = '', decimals = 1): string {
  if (val === null || val === undefined || Number.isNaN(val)) return 'N/A'
  return `${val.toFixed(decimals)}${unit ? ' ' + unit : ''}`
}
