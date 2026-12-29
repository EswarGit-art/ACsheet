const configuredApiBaseUrl = import.meta.env.VITE_API_BASE_URL?.trim().replace(/\/+$/, '')
const API_BASE_URL = configuredApiBaseUrl || (import.meta.env.DEV ? 'http://127.0.0.1:8000' : '')
const ACCESS_TOKEN_KEY = 'roofverse_admin_token'
const REFRESH_TOKEN_KEY = 'roofverse_admin_refresh_token'

export type ApiError = Error & { status?: number; responseBody?: unknown }

export type SchemaDiagnostic = {
  tables: Record<string, boolean>
  columns: Record<string, { present: boolean; data_type: string | null }>
  migration_013: 'recorded' | 'not_recorded' | 'ledger_not_found' | 'ledger_unrecognized'
  missing_migrations: string[]
}

export function getAdminApiUrl(path: string): string {
  if (!API_BASE_URL) {
    throw new Error('Production admin API URL is missing. Set VITE_API_BASE_URL to the existing Render backend URL.')
  }
  return `${API_BASE_URL}${path}`
}

type AuthTokens = {
  access_token: string
  refresh_token?: string
  password_change_required?: boolean
}

export type AdminIdentity = {
  profile?: { full_name?: string; email?: string; role?: string }
  password_change_required?: boolean
}

function clearAdminSession() {
  sessionStorage.removeItem(ACCESS_TOKEN_KEY)
  sessionStorage.removeItem(REFRESH_TOKEN_KEY)
}

function saveAdminSession(session: AuthTokens) {
  sessionStorage.setItem(ACCESS_TOKEN_KEY, session.access_token)
  if (session.refresh_token) {
    sessionStorage.setItem(REFRESH_TOKEN_KEY, session.refresh_token)
  } else {
    sessionStorage.removeItem(REFRESH_TOKEN_KEY)
  }
}

async function fetchWithToken(path: string, options: RequestInit, token: string | null) {
  const headers = new Headers(options.headers)
  const isFormData = typeof FormData !== 'undefined' && options.body instanceof FormData
  if (options.body && !isFormData && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  if (token) headers.set('Authorization', `Bearer ${token}`)
  else headers.delete('Authorization')
  return fetch(getAdminApiUrl(path), {
    ...options,
    headers,
  })
}

async function refreshAdminSession(): Promise<{ accessToken?: string; unavailable?: boolean }> {
  const refreshToken = sessionStorage.getItem(REFRESH_TOKEN_KEY)
  if (!refreshToken) {
    clearAdminSession()
    return {}
  }
  const refreshUrl = getAdminApiUrl('/api/auth/refresh')
  try {
    const response = await fetch(refreshUrl, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refreshToken }),
    })
    if (response.status === 401 || response.status === 403) {
      clearAdminSession()
      return {}
    }
    if (!response.ok) return { unavailable: true }
    const session = await response.json() as AuthTokens
    if (!session.access_token) {
      clearAdminSession()
      return {}
    }
    saveAdminSession(session)
    return { accessToken: session.access_token }
  } catch {
    return { unavailable: true }
  }
}

async function request(path: string, options: RequestInit = {}) {
  let token = sessionStorage.getItem(ACCESS_TOKEN_KEY)
  let response = await fetchWithToken(path, options, token)
  if (response.status === 401 && path !== '/api/auth/login' && path !== '/api/auth/refresh') {
    const refreshed = await refreshAdminSession()
    token = refreshed.accessToken ?? null
    if (token) response = await fetchWithToken(path, options, token)
    else if (refreshed.unavailable) {
      const error = new Error('Admin session could not be refreshed because the authentication service is unavailable.') as ApiError
      error.status = 503
      throw error
    }
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const error = new Error(body?.detail ?? `Request failed with status ${response.status}`) as ApiError
    error.status = response.status
    error.responseBody = body
    throw error
  }
  return response.json()
}

export function resolveAssetUrl(url?: string | null): string {
  if (!url) return ''
  if (url.startsWith('/uploads/')) return getAdminApiUrl(url)
  return url
}

export async function loginAdmin(identifier: string, password: string) {
  clearAdminSession()
  const session = await request('/api/auth/login', {
    method: 'POST',
    body: JSON.stringify({ identifier, password }),
  }) as AuthTokens
  saveAdminSession(session)
  return session
}

export async function verifyAdminSession() {
  return request('/api/auth/me') as Promise<AdminIdentity>
}

export async function changeAdminPassword(currentPassword: string, newPassword: string) {
  return request('/api/auth/password/change', {
    method: 'POST',
    body: JSON.stringify({
      current_password: currentPassword,
      new_password: newPassword,
    }),
  })
}

export async function logoutAdmin() {
  try {
    await request('/api/auth/logout', { method: 'POST' })
  } finally {
    clearAdminSession()
  }
}

export const adminApi = {
  dashboard: () => request('/api/admin/dashboard'),
  schemaDiagnostic: () => request('/api/admin/diagnostics/schema') as Promise<SchemaDiagnostic>,
  categories: () => request('/api/admin/categories'),
  createCategory: (payload: unknown) => request('/api/admin/categories', { method: 'POST', body: JSON.stringify(payload) }),
  updateCategory: (id: string, payload: unknown) => request(`/api/admin/categories/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteCategory: (id: string) => request(`/api/admin/categories/${id}`, { method: 'DELETE' }),
  brands: () => request('/api/admin/brands'),
  createBrand: (payload: unknown) => request('/api/admin/brands', { method: 'POST', body: JSON.stringify(payload) }),
  updateBrand: (id: string, payload: unknown) => request(`/api/admin/brands/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteBrand: (id: string) => request(`/api/admin/brands/${id}`, { method: 'DELETE' }),
  enquiries: () => request('/api/admin/enquiries'),
  updateEnquiryStatus: (id: string, status: string) => request(`/api/admin/enquiries/${id}/status`, { method: 'PATCH', body: JSON.stringify({ status }) }),
  products: () => request('/api/admin/products'),
  createProduct: (payload: unknown) => request('/api/admin/products', { method: 'POST', body: JSON.stringify(payload) }),
  updateProduct: (id: string, payload: unknown) => request(`/api/admin/products/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteProduct: (id: string) => request(`/api/admin/products/${id}`, { method: 'DELETE' }),
  uploadImage: (file: File) => {
    const formData = new FormData()
    formData.append('file', file)
    return request('/api/admin/uploads/image', { method: 'POST', body: formData }) as Promise<{ url: string; storage_mode: string }>
  },
  uploadCategoryImage: (file: File) => {
    const formData = new FormData()
    formData.append('file', file)
    return request('/api/admin/uploads/category-image', { method: 'POST', body: formData }) as Promise<{ url: string; storage_mode: string }>
  },
  uploadPaymentQr: (file: File) => {
    const formData = new FormData()
    formData.append('file', file)
    return request('/api/admin/uploads/payment-qr', { method: 'POST', body: formData }) as Promise<{ url: string; storage_mode: string }>
  },
  productImages: (productId: string) => request(`/api/admin/products/${productId}/images`),
  addProductImage: (productId: string, payload: unknown) => request(`/api/admin/products/${productId}/images`, { method: 'POST', body: JSON.stringify(payload) }),
  setPrimaryProductImage: (productId: string, imageId: string) => request(`/api/admin/products/${productId}/images/${imageId}/primary`, { method: 'PATCH' }),
  deleteProductImage: (productId: string, imageId: string) => request(`/api/admin/products/${productId}/images/${imageId}`, { method: 'DELETE' }),
  customers: () => request('/api/admin/customers'),
  customerDetail: (id: string) => request(`/api/admin/customers/${id}`),
  inventory: () => request('/api/admin/inventory'),
  addInventoryMovement: (payload: unknown) => request('/api/admin/inventory/movements', { method: 'POST', body: JSON.stringify(payload) }),
  quotations: () => request('/api/admin/quotations'),
  updateQuotationStatus: (id: string, status: string) => request(`/api/admin/quotations/${id}/status`, { method: 'PATCH', body: JSON.stringify({ status }) }),
  convertQuotationToOrder: (id: string) => request(`/api/admin/quotations/${id}/convert-to-order`, { method: 'POST' }) as Promise<{ already_converted: boolean; order: { id: string; order_number: string } }>,
  orders: () => request('/api/admin/orders'),
  orderDetail: (id: string) => request(`/api/admin/orders/${id}`),
  updateOrderStatus: (id: string, status: string, payment_status?: string, note?: string) =>
    request(`/api/admin/orders/${id}/status`, { method: 'PATCH', body: JSON.stringify({ status, payment_status, note }) }),
  collectCod: (id: string, payload?: { amount_collected?: number; collection_method?: string; note?: string }) =>
    request(`/api/admin/orders/${id}/cod-collect`, { method: 'POST', body: JSON.stringify(payload ?? {}) }),
  payments: () => request('/api/admin/payments'),
  reviewManualPayment: (paymentId: string, decision: 'verified' | 'rejected', note?: string) =>
    request(`/api/admin/payments/${paymentId}/manual-review`, {
      method: 'POST',
      body: JSON.stringify({ decision, note }),
    }) as Promise<{ manual_verification_status: string; order_payment_status: string }>,
  businessSettings: () => request('/api/admin/business-settings'),
  updateBusinessSettings: (payload: unknown) => request('/api/admin/business-settings', { method: 'PUT', body: JSON.stringify(payload) }),
  aiStatus: () => request('/api/admin/ai/status'),
  aiTest: () => request('/api/admin/ai/test', { method: 'POST' }),
  aiConfig: () => request('/api/admin/ai/status'),
}

export async function getHealth(): Promise<{ status: string }> {
  const response = await fetch(getAdminApiUrl('/health'))
  if (!response.ok) {
    throw new Error(`Health check failed with status ${response.status}`)
  }
  return response.json()
}
