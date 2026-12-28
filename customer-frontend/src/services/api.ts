const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000'

const CUSTOMER_ACCESS_KEY = 'roofverse_customer_token'
const CUSTOMER_REFRESH_KEY = 'roofverse_customer_refresh_token'

export type ApiError = Error & { status?: number }

export type Category = {
  id: string
  name: string
  slug: string
  description?: string | null
  image_url?: string | null
  display_order?: number
}

export type ProductImage = {
  id: string
  image_url: string
  alt_text?: string | null
  sort_order: number
  is_primary: boolean
}

export type Product = {
  id: string
  category_id?: string | null
  product_name: string
  slug: string
  sku?: string | null
  unit?: string | null
  brand?: string | null
  thickness?: number | null
  length?: number | null
  width?: number | null
  colour?: string | null
  price?: number | null
  description?: string | null
  image_url?: string | null
  stock_quantity?: number
  is_available?: boolean
  is_purchasable?: boolean
  category_name?: string | null
  category_slug?: string | null
  variants?: {
    colours?: string[]
    thicknesses?: string[]
    lengths?: string[]
  }
  images?: ProductImage[]
  related_products?: Product[]
}

export type PaginatedProducts = {
  items: Product[]
  total: number
  page: number
  page_size: number
  total_pages: number
}

export type Brand = {
  id: string
  name: string
  slug: string
  description?: string | null
  logo_url?: string | null
}

export type CustomerProfile = {
  id: string
  auth_user_id?: string
  full_name: string
  phone?: string | null
  email?: string | null
  address?: string | null
  city?: string | null
}

export type CustomerAddress = {
  id: string
  full_name: string
  phone: string
  house_building: string
  street: string
  area?: string | null
  city: string
  state: string
  pin_code: string
  delivery_instructions?: string | null
  is_default: boolean
}

export type CartItem = {
  id: string
  product_id: string
  quantity: number
  selected_options: Record<string, string>
  product_name: string
  slug: string
  brand?: string | null
  image_url?: string | null
  unit?: string | null
  unit_price: number | null
  line_total: number | null
  stock_quantity: number
  is_available: boolean
  is_purchasable: boolean
  can_checkout: boolean
  issue?: string | null
  category_name?: string | null
}

export type CartState = {
  items: CartItem[]
  item_count: number
  subtotal: number
  tax_enabled: boolean
  tax_label: string
  tax_rate_percent: number
  tax_amount: number
  delivery_enabled: boolean
  delivery_charge: number | null
  estimated_total: number
  warnings: string[]
  skipped_products?: string[]
}

export type DeliveryOption = {
  id: string
  label: string
  description: string
  charge: number
  free_above?: number | null
  charge_confirmed: boolean
  serviceability?: string
  eligible: boolean
}

export type PaymentOption = {
  id: string
  group?: 'online' | 'offline'
  label: string
  provider: string
  configured: boolean
  eligible: boolean
  status_label: string
  description: string
  qr_image_url?: string
  upi_id?: string
  mobile?: string
  receiver_name?: string
  instructions?: string
}

export type CheckoutConfig = {
  delivery_options: DeliveryOption[]
  payment_options: PaymentOption[]
  serviceability: { status: string; note: string }
  tax: { enabled: boolean; label: string; rate_percent: number }
  discount: { enabled: boolean; percent: number }
  razorpay_configured: boolean
}

export type CheckoutPreview = {
  items: Array<{
    product_id: string
    product_name: string
    brand?: string | null
    image_url?: string | null
    quantity: number
    unit_price: number
    total_price: number
    selected_options: Record<string, string>
  }>
  address: Record<string, unknown> | null
  totals: {
    subtotal: number
    discount_amount: number
    delivery_charge: number
    delivery_charge_confirmed: boolean
    tax_enabled: boolean
    tax_label: string
    tax_rate_percent: number
    tax_amount: number
    total_amount: number
  }
  delivery_options: DeliveryOption[]
  payment_options: PaymentOption[]
}

export type OrderSummary = {
  id: string
  order_number: string
  order_date: string
  subtotal: number
  delivery_charge: number
  tax_amount: number
  discount_amount: number
  total_amount: number
  status: string
  status_label: string
  payment_status: string
  payment_method: string | null
  delivery_method: string
  customer_name?: string | null
  customer_email?: string | null
  customer_phone?: string | null
  created_at: string
  item_count?: number
  requires_online_payment?: boolean
  access_token?: string
  email_sent?: boolean
  email_status?: string
}

export type OrderDetail = OrderSummary & {
  delivery_address_snapshot?: Record<string, unknown> | null
  notes?: string | null
  cancellation_reason?: string | null
  cancelled_at?: string | null
  expected_delivery_date?: string | null
  delivery_information?: string | null
  can_cancel: boolean
  items: Array<{
    id: string
    product_id?: string | null
    product_name: string
    sku?: string | null
    quantity: number
    unit_price: number
    total_price: number
    selected_options?: Record<string, string>
    image_url?: string | null
  }>
  status_history: Array<{
    id: string
    status: string
    status_label: string
    note?: string | null
    actor_type: string
    created_at: string
  }>
  payments: Array<{
    id: string
    provider: string
    payment_method: string
    gateway_order_id?: string | null
    gateway_payment_id?: string | null
    amount: number
    currency: string
    status: string
    utr_reference?: string | null
    manual_verification_status?: 'not_applicable' | 'pending' | 'verified' | 'rejected'
    manual_reviewed_at?: string | null
    refund_status: string
    refund_reference?: string | null
    collected_at?: string | null
    created_at: string
  }>
}

export type PublicBusinessInfo = {
  shop_name: string
  owner_name?: string | null
  contact_number?: string | null
  whatsapp_number?: string | null
  address?: string | null
  opening_hours?: string | null
  delivery_information?: string | null
  payment_information?: string | null
  maps_url?: string | null
  installation_policy?: string | null
  warranty_policy?: string | null
  tax_enabled: boolean
  tax_label: string
  tax_rate_percent: number
  gst_number?: string | null
  delivery_enabled: boolean
  pickup_enabled: boolean
  cod_enabled: boolean
  razorpay_configured: boolean
}

export function normalizePhoneInput(raw: string): string {
  let cleaned = raw.replace(/[\s\-()]+/g, '')
  if (cleaned.startsWith('+91')) cleaned = cleaned.slice(3)
  else if (cleaned.startsWith('91') && cleaned.length === 12) cleaned = cleaned.slice(2)
  else if (cleaned.startsWith('0') && cleaned.length === 11) cleaned = cleaned.slice(1)
  return cleaned
}

export function resolveAssetUrl(url?: string | null): string {
  if (!url) return ''
  if (url.startsWith('/uploads/')) return `${API_BASE_URL}${url}`
  return url
}

export function getStoredCustomerToken(): string | null {
  return localStorage.getItem(CUSTOMER_ACCESS_KEY)
}

export function saveCustomerSession(accessToken: string, refreshToken?: string | null) {
  localStorage.setItem(CUSTOMER_ACCESS_KEY, accessToken)
  if (refreshToken) {
    localStorage.setItem(CUSTOMER_REFRESH_KEY, refreshToken)
  }
}

export function clearCustomerSession() {
  localStorage.removeItem(CUSTOMER_ACCESS_KEY)
  localStorage.removeItem(CUSTOMER_REFRESH_KEY)
}

async function refreshCustomerToken(): Promise<string | null> {
  const refresh = localStorage.getItem(CUSTOMER_REFRESH_KEY)
  if (!refresh) {
    clearCustomerSession()
    return null
  }
  try {
    const resp = await fetch(`${API_BASE_URL}/api/customer/auth/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refresh }),
    })
    if (!resp.ok) {
      clearCustomerSession()
      return null
    }
    const data = await resp.json() as { access_token?: string; refresh_token?: string }
    if (!data.access_token) {
      clearCustomerSession()
      return null
    }
    saveCustomerSession(data.access_token, data.refresh_token)
    return data.access_token
  } catch {
    return null
  }
}

async function authRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  let token = getStoredCustomerToken()
  const doFetch = async (tk: string | null) => {
    const headers = new Headers(options.headers)
    if (options.body && !headers.has('Content-Type')) {
      headers.set('Content-Type', 'application/json')
    }
    if (tk) headers.set('Authorization', `Bearer ${tk}`)
    return fetch(`${API_BASE_URL}${path}`, { ...options, headers })
  }

  let response = await doFetch(token)
  if (response.status === 401 && token) {
    const nextToken = await refreshCustomerToken()
    if (nextToken) {
      response = await doFetch(nextToken)
    }
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const err = new Error(body?.detail ?? `Request failed (${response.status})`) as ApiError
    err.status = response.status
    throw err
  }
  return response.json() as Promise<T>
}

export async function getHealth(): Promise<{ status: string }> {
  try {
    const response = await fetch(`${API_BASE_URL}/health`)
    if (!response.ok) throw new Error(`Health check failed (${response.status})`)
    return response.json()
  } catch {
    return { status: 'unavailable' }
  }
}

export async function getPublicBusiness(): Promise<PublicBusinessInfo> {
  const response = await fetch(`${API_BASE_URL}/api/business/public`)
  if (!response.ok) throw new Error(`Business info unavailable (${response.status})`)
  return response.json()
}

export async function getCategories(): Promise<Category[]> {
  const response = await fetch(`${API_BASE_URL}/api/categories`)
  if (!response.ok) throw new Error(`Categories request failed with status ${response.status}`)
  return response.json()
}

export async function getBrands(): Promise<Brand[]> {
  const response = await fetch(`${API_BASE_URL}/api/brands`)
  if (!response.ok) throw new Error(`Brands request failed with status ${response.status}`)
  return response.json()
}

export async function getProducts(search = '', category = '', brand = ''): Promise<Product[]> {
  const params = new URLSearchParams()
  if (search) params.set('search', search)
  if (category) params.set('category', category)
  if (brand) params.set('brand', brand)
  const response = await fetch(`${API_BASE_URL}/api/products${params.size ? `?${params}` : ''}`)
  if (!response.ok) throw new Error(`Products request failed with status ${response.status}`)
  return response.json()
}

export async function getPaginatedProducts(opts: {
  search?: string
  category?: string
  brand?: string
  sort?: string
  availability?: string
  purchasableOnly?: boolean
  page?: number
  pageSize?: number
}): Promise<PaginatedProducts> {
  const params = new URLSearchParams()
  params.set('paginated', 'true')
  if (opts.search) params.set('search', opts.search)
  if (opts.category) params.set('category', opts.category)
  if (opts.brand) params.set('brand', opts.brand)
  if (opts.sort) params.set('sort', opts.sort)
  if (opts.availability && opts.availability !== 'all') params.set('availability', opts.availability)
  if (opts.purchasableOnly) params.set('purchasable_only', 'true')
  params.set('page', String(opts.page ?? 1))
  params.set('page_size', String(opts.pageSize ?? 12))
  const response = await fetch(`${API_BASE_URL}/api/products?${params}`)
  if (!response.ok) throw new Error(`Products request failed with status ${response.status}`)
  return response.json()
}

export async function getProduct(productId: string): Promise<Product> {
  const response = await fetch(`${API_BASE_URL}/api/products/${productId}`)
  if (!response.ok) throw new Error(`Product request failed with status ${response.status}`)
  return response.json()
}

// Customer Auth
export async function registerCustomer(payload: {
  full_name: string
  email: string
  phone: string
  password: string
}) {
  const resp = await fetch(`${API_BASE_URL}/api/customer/auth/register`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  const data = await resp.json().catch(() => null)
  if (!resp.ok) throw new Error(data?.detail ?? 'Registration failed.')
  if (data?.access_token) saveCustomerSession(data.access_token, data.refresh_token)
  return data as {
    access_token?: string
    refresh_token?: string
    confirmation_required?: boolean
    customer?: CustomerProfile
  }
}

export async function loginCustomer(email: string, password: string) {
  const resp = await fetch(`${API_BASE_URL}/api/customer/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  })
  const data = await resp.json().catch(() => null)
  if (!resp.ok) throw new Error(data?.detail ?? 'Invalid email or password.')
  saveCustomerSession(data.access_token, data.refresh_token)
  return data as { access_token: string; refresh_token?: string; customer: CustomerProfile }
}

export async function logoutCustomer() {
  const token = getStoredCustomerToken()
  try {
    if (token) {
      await fetch(`${API_BASE_URL}/api/customer/auth/logout`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
      })
    }
  } finally {
    clearCustomerSession()
  }
}

export function getCustomerProfile() {
  return authRequest<CustomerProfile>('/api/customer/me')
}

export function updateCustomerProfile(payload: {
  full_name: string
  phone: string
  city?: string | null
  address?: string | null
}) {
  return authRequest<CustomerProfile>('/api/customer/me', {
    method: 'PATCH',
    body: JSON.stringify(payload),
  })
}

// Addresses
export function getAddresses() {
  return authRequest<CustomerAddress[]>('/api/customer/addresses')
}

export function createAddress(payload: Omit<CustomerAddress, 'id'>) {
  return authRequest<CustomerAddress>('/api/customer/addresses', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function updateAddress(id: string, payload: Omit<CustomerAddress, 'id'>) {
  return authRequest<CustomerAddress>(`/api/customer/addresses/${id}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  })
}

export function setDefaultAddress(id: string) {
  return authRequest<{ id: string; is_default: boolean }>(`/api/customer/addresses/${id}/default`, {
    method: 'PATCH',
  })
}

export function deleteAddress(id: string) {
  return authRequest<{ status: string }>(`/api/customer/addresses/${id}`, {
    method: 'DELETE',
  })
}

// Cart
export function getServerCart() {
  return authRequest<CartState>('/api/cart')
}

export function addServerCartItem(product_id: string, quantity: number, selected_options: Record<string, string> = {}) {
  return authRequest<CartState>('/api/cart/items', {
    method: 'POST',
    body: JSON.stringify({ product_id, quantity, selected_options }),
  })
}

export function updateServerCartItem(itemId: string, quantity: number) {
  return authRequest<CartState>(`/api/cart/items/${itemId}`, {
    method: 'PATCH',
    body: JSON.stringify({ quantity }),
  })
}

export function removeServerCartItem(itemId: string) {
  return authRequest<CartState>(`/api/cart/items/${itemId}`, {
    method: 'DELETE',
  })
}

export function mergeGuestCart(items: Array<{ product_id: string; quantity: number; selected_options: Record<string, string> }>) {
  return authRequest<CartState>('/api/cart/merge', {
    method: 'POST',
    body: JSON.stringify({ items }),
  })
}

// Guest Cart Validation
export async function validateGuestCart(
  items: Array<{ product_id: string; quantity: number; selected_options: Record<string, string> }>,
): Promise<{
  items: Array<{
    product_id: string
    product_name: string
    slug: string
    brand?: string | null
    image_url?: string | null
    unit?: string | null
    category_name?: string | null
    quantity: number
    selected_options: Record<string, string>
    unit_price: number | null
    line_total: number | null
    stock_quantity: number
    is_purchasable: boolean
    can_checkout: boolean
    issue?: string | null
  }>
  warnings: string[]
  subtotal: number
  tax_enabled: boolean
  tax_label: string
  tax_rate_percent: number
  tax_amount: number
  estimated_total: number
}> {
  const resp = await fetch(`${API_BASE_URL}/api/guest/cart/validate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ items }),
  })
  if (!resp.ok) throw new Error(`Cart validation failed (${resp.status})`)
  return resp.json()
}

// Guest Checkout & Orders
export async function getCheckoutConfig(pinCode?: string, deliveryMethod?: string, subtotal = 0): Promise<CheckoutConfig> {
  const params = new URLSearchParams()
  if (pinCode) params.set('pin_code', pinCode)
  if (deliveryMethod) params.set('delivery_method', deliveryMethod)
  params.set('subtotal', String(subtotal))
  const resp = await fetch(`${API_BASE_URL}/api/checkout/config?${params}`)
  if (!resp.ok) throw new Error(`Checkout configuration unavailable (${resp.status})`)
  return resp.json()
}

export async function previewCheckout(payload: {
  items: Array<{ product_id: string; quantity: number; selected_options: Record<string, string> }>
  delivery_method: string
  pin_code?: string | null
}): Promise<CheckoutPreview> {
  const resp = await fetch(`${API_BASE_URL}/api/checkout/preview`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!resp.ok) {
    const body = await resp.json().catch(() => null)
    throw new Error(body?.detail ?? `Checkout preview failed (${resp.status})`)
  }
  return resp.json()
}

export async function placeOrder(payload: {
  customer: { full_name: string; email: string; phone: string }
  address?: {
    house_building: string
    street: string
    area?: string | null
    city: string
    district?: string | null
    state: string
    pin_code: string
    delivery_instructions?: string | null
  } | null
  items: Array<{ product_id: string; quantity: number; selected_options: Record<string, string> }>
  delivery_method: string
  payment_method: string
  utr_reference?: string | null
  notes?: string | null
  idempotency_key: string
}): Promise<OrderSummary> {
  const resp = await fetch(`${API_BASE_URL}/api/orders`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!resp.ok) {
    const body = await resp.json().catch(() => null)
    throw new Error(body?.detail ?? `Order placement failed (${resp.status})`)
  }
  return resp.json()
}

export async function createRazorpayOrder(order_id: string, access_token: string) {
  const resp = await fetch(`${API_BASE_URL}/api/payments/razorpay/order`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ order_id, access_token }),
  })
  if (!resp.ok) {
    const body = await resp.json().catch(() => null)
    throw new Error(body?.detail ?? `Payment order creation failed (${resp.status})`)
  }
  return resp.json() as Promise<{
    razorpay_order_id: string
    amount: number
    currency: string
    key_id: string
    order_number: string
  }>
}

export async function verifyRazorpayPayment(payload: {
  order_id: string
  access_token: string
  razorpay_order_id: string
  razorpay_payment_id: string
  razorpay_signature: string
}) {
  const resp = await fetch(`${API_BASE_URL}/api/payments/razorpay/verify`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!resp.ok) {
    const body = await resp.json().catch(() => null)
    throw new Error(body?.detail ?? `Payment verification failed (${resp.status})`)
  }
  return resp.json() as Promise<{ status: string; order_id: string; payment_status: string }>
}

export async function getGuestOrderDetail(orderId: string, token: string): Promise<OrderDetail> {
  const resp = await fetch(`${API_BASE_URL}/api/guest/orders/${orderId}?token=${encodeURIComponent(token)}`)
  if (!resp.ok) {
    const body = await resp.json().catch(() => null)
    throw new Error(body?.detail ?? `Order lookup failed (${resp.status})`)
  }
  return resp.json()
}

export async function lookupGuestOrder(order_number: string, contact: string): Promise<OrderDetail & { access_token?: string }> {
  const resp = await fetch(`${API_BASE_URL}/api/guest/orders/lookup`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ order_number, contact }),
  })
  if (!resp.ok) {
    const body = await resp.json().catch(() => null)
    throw new Error(body?.detail ?? `Order not found (${resp.status})`)
  }
  return resp.json()
}

export async function cancelGuestOrder(orderId: string, token: string, reason?: string) {
  const resp = await fetch(`${API_BASE_URL}/api/guest/orders/${orderId}/cancel?token=${encodeURIComponent(token)}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ reason }),
  })
  if (!resp.ok) {
    const body = await resp.json().catch(() => null)
    throw new Error(body?.detail ?? `Order cancellation failed (${resp.status})`)
  }
  return resp.json() as Promise<{ status: string; order_id: string; order_number: string }>
}

// AI, Quotations & Enquiries
export async function sendAIMessage(message: string, history: Array<{ role: string; content: string }> = []): Promise<{ message: string }> {
  try {
    const response = await fetch(`${API_BASE_URL}/api/ai/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message, history }),
    })
    if (!response.ok) {
      const body = await response.json().catch(() => null)
      throw new Error(body?.detail ?? `AI request failed with status ${response.status}`)
    }
    return response.json()
  } catch (issue) {
    if (issue instanceof Error) throw issue
    throw new Error('The AI assistant is temporarily unavailable.')
  }
}

export async function sendAIProductExplanation(productId: string): Promise<{ message: string }> {
  const response = await fetch(`${API_BASE_URL}/api/ai/product-explanation`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ product_id: productId }),
  })
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new Error(body?.detail ?? `Product assistant request failed with status ${response.status}`)
  }
  return response.json()
}

export async function createQuotation(payload: unknown): Promise<{ quotation_number: string; total_amount: number }> {
  const response = await fetch(`${API_BASE_URL}/api/quotations`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new Error(body?.detail ?? `Quotation request failed with status ${response.status}`)
  }
  return response.json()
}

export async function createEnquiry(payload: unknown): Promise<{
  status: string
  reference: string
  email_sent: boolean
  email_status: string
}> {
  const response = await fetch(`${API_BASE_URL}/api/enquiries`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new Error(body?.detail ?? `Enquiry request failed with status ${response.status}`)
  }
  return response.json()
}
