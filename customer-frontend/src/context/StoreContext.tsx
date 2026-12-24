import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { StoreContext, type BuyNowSelection, type RecentGuestOrder } from './storeContextDef'
import {
  getPublicBusiness,
  validateGuestCart,
  type CartItem,
  type CartState,
  type Product,
  type PublicBusinessInfo,
} from '../services/api'

const GUEST_CART_KEY = 'roofverse_guest_cart_v1'
const RECENT_ORDERS_KEY = 'roofverse_recent_guest_orders_v1'

export type GuestCartEntry = {
  id: string
  product_id: string
  quantity: number
  selected_options: Record<string, string>
  product_name: string
  slug: string
  brand?: string | null
  image_url?: string | null
  unit?: string | null
  unit_price: number
  stock_quantity: number
  category_name?: string | null
}

const EMPTY_CART: CartState = {
  items: [],
  item_count: 0,
  subtotal: 0,
  tax_enabled: false,
  tax_label: 'GST',
  tax_rate_percent: 0,
  tax_amount: 0,
  delivery_enabled: false,
  delivery_charge: null,
  estimated_total: 0,
  warnings: [],
}

function optionSignature(options: Record<string, string>): string {
  const entries = Object.entries(options)
    .filter(([, v]) => v.trim().length > 0)
    .sort(([a], [b]) => a.localeCompare(b))
  return JSON.stringify(Object.fromEntries(entries))
}

function readGuestCart(): GuestCartEntry[] {
  try {
    const raw = localStorage.getItem(GUEST_CART_KEY)
    if (!raw) return []
    const parsed = JSON.parse(raw)
    return Array.isArray(parsed) ? parsed : []
  } catch {
    return []
  }
}

function writeGuestCart(entries: GuestCartEntry[]) {
  localStorage.setItem(GUEST_CART_KEY, JSON.stringify(entries))
}

function readRecentOrders(): RecentGuestOrder[] {
  try {
    const raw = localStorage.getItem(RECENT_ORDERS_KEY)
    if (!raw) return []
    const parsed = JSON.parse(raw)
    return Array.isArray(parsed) ? parsed : []
  } catch {
    return []
  }
}

function buildGuestCartState(entries: GuestCartEntry[], business: PublicBusinessInfo | null): CartState {
  let subtotal = 0
  let count = 0
  const items: CartItem[] = entries.map((e) => {
    const lineTotal = Number((e.unit_price * e.quantity).toFixed(2))
    subtotal += lineTotal
    count += e.quantity
    return {
      id: e.id,
      product_id: e.product_id,
      quantity: e.quantity,
      selected_options: e.selected_options,
      product_name: e.product_name,
      slug: e.slug,
      brand: e.brand,
      image_url: e.image_url,
      unit: e.unit,
      unit_price: e.unit_price,
      line_total: lineTotal,
      stock_quantity: e.stock_quantity,
      is_available: true,
      is_purchasable: true,
      can_checkout: e.stock_quantity >= e.quantity,
      category_name: e.category_name,
    }
  })
  const taxRate = business?.tax_enabled ? Number(business.tax_rate_percent || 0) : 0
  const taxAmount = Number(((subtotal * taxRate) / 100).toFixed(2))
  return {
    items,
    item_count: count,
    subtotal: Number(subtotal.toFixed(2)),
    tax_enabled: Boolean(business?.tax_enabled),
    tax_label: business?.tax_label || 'GST',
    tax_rate_percent: taxRate,
    tax_amount: taxAmount,
    delivery_enabled: Boolean(business?.delivery_enabled),
    delivery_charge: null,
    estimated_total: Number((subtotal + taxAmount).toFixed(2)),
    warnings: [],
  }
}

export function StoreProvider({ children }: { children: ReactNode }) {
  const [business, setBusiness] = useState<PublicBusinessInfo | null>(null)
  const [cart, setCart] = useState<CartState>(() => buildGuestCartState(readGuestCart(), null))
  const [cartLoading, setCartLoading] = useState(false)
  const [cartValidationError, setCartValidationError] = useState(() =>
    readGuestCart().length > 0 ? 'Cart prices and stock have not been verified yet.' : '',
  )
  const [buyNowSelection, setBuyNowSelection] = useState<BuyNowSelection | null>(null)
  const [recentOrders, setRecentOrders] = useState<RecentGuestOrder[]>(() => readRecentOrders())
  const [toast, setToast] = useState('')

  const showToast = useCallback((msg: string) => {
    setToast(msg)
    window.setTimeout(() => {
      setToast((current) => (current === msg ? '' : current))
    }, 3500)
  }, [])

  const saveRecentOrder = useCallback((order: RecentGuestOrder) => {
    setRecentOrders((prev) => {
      const next = [order, ...prev.filter((o) => o.id !== order.id)].slice(0, 10)
      localStorage.setItem(RECENT_ORDERS_KEY, JSON.stringify(next))
      return next
    })
  }, [])

  const refreshCart = useCallback(async () => {
    const entries = readGuestCart()
    if (entries.length === 0) {
      setCart(buildGuestCartState([], business))
      setCartValidationError('')
      return
    }
    setCartLoading(true)
    try {
      const validated = await validateGuestCart(
        entries.map((e) => ({
          product_id: e.product_id,
          quantity: e.quantity,
          selected_options: e.selected_options,
        })),
      )
      const syncedEntries: GuestCartEntry[] = validated.items.map((vi) => ({
        id: `${vi.product_id}:${optionSignature(vi.selected_options)}`,
        product_id: vi.product_id,
        quantity: vi.quantity,
        selected_options: vi.selected_options,
        product_name: vi.product_name,
        slug: vi.slug,
        brand: vi.brand,
        image_url: vi.image_url,
        unit: vi.unit,
        unit_price: vi.unit_price ?? 0,
        stock_quantity: vi.stock_quantity,
        category_name: vi.category_name,
      }))
      writeGuestCart(syncedEntries)
      const count = syncedEntries.reduce((acc, i) => acc + i.quantity, 0)
      setCart({
        items: validated.items.map((vi) => ({
          id: `${vi.product_id}:${optionSignature(vi.selected_options)}`,
          product_id: vi.product_id,
          quantity: vi.quantity,
          selected_options: vi.selected_options,
          product_name: vi.product_name,
          slug: vi.slug,
          brand: vi.brand,
          image_url: vi.image_url,
          unit: vi.unit,
          unit_price: vi.unit_price,
          line_total: vi.line_total,
          stock_quantity: vi.stock_quantity,
          is_available: true,
          is_purchasable: vi.is_purchasable,
          can_checkout: vi.can_checkout,
          issue: vi.issue,
          category_name: vi.category_name,
        })),
        item_count: count,
        subtotal: validated.subtotal,
        tax_enabled: validated.tax_enabled,
        tax_label: validated.tax_label,
        tax_rate_percent: validated.tax_rate_percent,
        tax_amount: validated.tax_amount,
        delivery_enabled: Boolean(business?.delivery_enabled),
        delivery_charge: null,
        estimated_total: validated.estimated_total,
        warnings: validated.warnings,
      })
      setCartValidationError('')
    } catch (issue) {
      setCartValidationError(
        issue instanceof Error
          ? `Cart prices and stock could not be verified. ${issue.message}`
          : 'Cart prices and stock could not be verified. Please retry.',
      )
    } finally {
      setCartLoading(false)
    }
  }, [business])

  useEffect(() => {
    let active = true
    getPublicBusiness()
      .then((info) => {
        if (!active) return
        setBusiness(info)
        setCart(buildGuestCartState(readGuestCart(), info))
      })
      .catch(() => null)
    return () => { active = false }
  }, [])

  const addToCart = useCallback(async (product: Product, quantity: number, selectedOptions: Record<string, string> = {}) => {
    if (!product.is_purchasable || product.price == null) {
      throw new Error('This product is Price on Request. Please submit a quotation request.')
    }
    if ((product.stock_quantity ?? 0) < quantity) {
      throw new Error(`Only ${product.stock_quantity ?? 0} units currently available in stock.`)
    }

    const entries = readGuestCart()
    const sig = optionSignature(selectedOptions)
    const idx = entries.findIndex((e) => e.product_id === product.id && optionSignature(e.selected_options) === sig)
    if (idx >= 0) {
      const nextQty = entries[idx].quantity + quantity
      if (nextQty > (product.stock_quantity ?? 0)) {
        throw new Error(`Only ${product.stock_quantity ?? 0} units available in stock.`)
      }
      entries[idx] = { ...entries[idx], quantity: nextQty, unit_price: Number(product.price), stock_quantity: product.stock_quantity ?? 0 }
    } else {
      entries.push({
        id: `${product.id}:${sig}`,
        product_id: product.id,
        quantity,
        selected_options: selectedOptions,
        product_name: product.product_name,
        slug: product.slug,
        brand: product.brand,
        image_url: product.image_url,
        unit: product.unit,
        unit_price: Number(product.price),
        stock_quantity: product.stock_quantity ?? 0,
        category_name: product.category_name,
      })
    }
    writeGuestCart(entries)
    setCart(buildGuestCartState(entries, business))
    showToast(`${product.product_name} added to cart.`)
  }, [business, showToast])

  const updateCartQuantity = useCallback(async (itemId: string, quantity: number) => {
    const entries = readGuestCart()
    const next = quantity <= 0
      ? entries.filter((e) => e.id !== itemId)
      : entries.map((e) => (e.id === itemId ? { ...e, quantity: Math.min(quantity, Math.max(1, e.stock_quantity)) } : e))
    writeGuestCart(next)
    setCart(buildGuestCartState(next, business))
  }, [business])

  const removeCartItem = useCallback(async (itemId: string) => {
    const next = readGuestCart().filter((e) => e.id !== itemId)
    writeGuestCart(next)
    setCart(buildGuestCartState(next, business))
  }, [business])

  const clearLocalCart = useCallback(() => {
    localStorage.removeItem(GUEST_CART_KEY)
    setCart(EMPTY_CART)
    setCartValidationError('')
  }, [])

  return (
    <StoreContext.Provider
      value={{
        business,
        cart,
        cartLoading,
        cartValidationError,
        buyNowSelection,
        setBuyNowSelection,
        recentOrders,
        saveRecentOrder,
        addToCart,
        updateCartQuantity,
        removeCartItem,
        clearLocalCart,
        refreshCart,
        toast,
        showToast,
      }}
    >
      {children}
      {toast ? <div className="store-toast" role="status">{toast}</div> : null}
    </StoreContext.Provider>
  )
}
