import { createContext, useContext } from 'react'
import type { CartState, Product, PublicBusinessInfo } from '../services/api'

export type BuyNowSelection = {
  product: Product
  quantity: number
  selected_options: Record<string, string>
}

export type RecentGuestOrder = {
  id: string
  order_number: string
  access_token: string
  created_at: string
  total_amount: number
  email_status?: string
}

export type StoreContextValue = {
  business: PublicBusinessInfo | null
  cart: CartState
  cartLoading: boolean
  cartValidationError: string
  buyNowSelection: BuyNowSelection | null
  setBuyNowSelection: (item: BuyNowSelection | null) => void
  recentOrders: RecentGuestOrder[]
  saveRecentOrder: (order: RecentGuestOrder) => void
  addToCart: (product: Product, quantity: number, selectedOptions?: Record<string, string>) => Promise<void>
  updateCartQuantity: (itemId: string, quantity: number) => Promise<void>
  removeCartItem: (itemId: string) => Promise<void>
  clearLocalCart: () => void
  refreshCart: () => Promise<void>
  toast: string
  showToast: (msg: string) => void
}

export const StoreContext = createContext<StoreContextValue | null>(null)

export function useStore() {
  const ctx = useContext(StoreContext)
  if (!ctx) throw new Error('useStore must be used inside StoreProvider')
  return ctx
}
