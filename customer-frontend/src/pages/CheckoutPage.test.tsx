// @vitest-environment jsdom

import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { MemoryRouter } from 'react-router-dom'

const mocks = vi.hoisted(() => ({
  useStore: vi.fn(),
  getCheckoutConfig: vi.fn(),
  previewCheckout: vi.fn(),
  placeOrder: vi.fn(),
  createRazorpayOrder: vi.fn(),
  verifyRazorpayPayment: vi.fn(),
}))

vi.mock('../context/storeContextDef', () => ({
  useStore: mocks.useStore,
}))

vi.mock('../services/api', () => ({
  getHealth: vi.fn().mockResolvedValue({ status: 'healthy' }),
  getCheckoutConfig: mocks.getCheckoutConfig,
  previewCheckout: mocks.previewCheckout,
  placeOrder: mocks.placeOrder,
  createRazorpayOrder: mocks.createRazorpayOrder,
  verifyRazorpayPayment: mocks.verifyRazorpayPayment,
  normalizePhoneInput: (value: string) => value.replace(/\D/g, '').slice(-10),
  resolveAssetUrl: (value: string) => value,
}))

import { CheckoutPage } from './CheckoutPage'

const manualUpiOption = {
  id: 'manual_upi',
  group: 'offline',
  label: 'Manual UPI',
  provider: 'manual',
  configured: true,
  eligible: true,
  status_label: 'Available',
  description: 'Pay using the QR code or UPI details.',
  qr_image_url: 'https://storage.example.test/manual-qr.png',
  upi_id: 'roofverse@upi',
  mobile: '9876543210',
  receiver_name: 'OMKARA STEEL ROOFING',
  instructions: 'Pay the exact order total and enter your UTR.',
}

function setCheckoutOptions(paymentOptions: typeof manualUpiOption[]) {
  const deliveryOptions = [{
    id: 'store_pickup',
    label: 'Store Pickup',
    description: 'Collect at the yard.',
    charge: 0,
    charge_confirmed: true,
    eligible: true,
  }]
  const totals = {
    subtotal: 100,
    discount_amount: 0,
    delivery_charge: 0,
    delivery_charge_confirmed: true,
    tax_enabled: false,
    tax_label: 'GST',
    tax_rate_percent: 0,
    tax_amount: 0,
    total_amount: 100,
  }
  mocks.getCheckoutConfig.mockResolvedValue({
    delivery_options: deliveryOptions,
    payment_options: paymentOptions,
    serviceability: { status: 'serviceable', note: '' },
    tax: { enabled: false, label: 'GST', rate_percent: 0 },
    discount: { enabled: false, percent: 0 },
    razorpay_configured: false,
  })
  mocks.previewCheckout.mockResolvedValue({
    items: [{
      product_id: '55555555-5555-5555-5555-555555555555',
      product_name: 'Roofing sheet',
      quantity: 1,
      unit_price: 100,
      total_price: 100,
      selected_options: {},
    }],
    address: null,
    totals,
    delivery_options: deliveryOptions,
    payment_options: paymentOptions,
  })
}

describe('Manual UPI checkout', () => {
  afterEach(() => {
    cleanup()
  })

  beforeEach(() => {
    vi.clearAllMocks()
    mocks.useStore.mockReturnValue({
      cart: {
        items: [{
          product_id: '55555555-5555-5555-5555-555555555555',
          quantity: 1,
          selected_options: {},
        }],
        subtotal: 100,
        estimated_total: 100,
        tax_enabled: false,
        tax_label: 'GST',
        tax_rate_percent: 0,
        tax_amount: 0,
      },
      buyNowSelection: null,
      setBuyNowSelection: vi.fn(),
      clearLocalCart: vi.fn(),
      saveRecentOrder: vi.fn(),
      showToast: vi.fn(),
    })
  })

  it('shows the configured QR, receiver details, copy action, and UTR field', async () => {
    setCheckoutOptions([manualUpiOption])
    render(<MemoryRouter><CheckoutPage /></MemoryRouter>)
    fireEvent.click((await screen.findAllByRole('button', { name: '4. Payment Method' }))[0])

    expect(await screen.findByRole('radio', { name: /Manual UPI/ })).toBeTruthy()
    expect(await screen.findByRole('img', { name: 'Business UPI payment QR code' })).toBeTruthy()
    expect(screen.getByText('roofverse@upi')).toBeTruthy()
    expect(screen.getByText('9876543210')).toBeTruthy()
    expect(screen.getAllByText(/OMKARA STEEL ROOFING/).length).toBeGreaterThan(0)
    expect(screen.getByRole('button', { name: 'Copy UPI ID' })).toBeTruthy()
    expect(screen.getByLabelText('UTR / Transaction reference')).toBeTruthy()
    expect(screen.getByText(/Payment remains pending until the business verifies/)).toBeTruthy()

    fireEvent.change(screen.getByLabelText('UTR / Transaction reference'), {
      target: { value: 'UPI1234567890' },
    })
    expect((screen.getByLabelText('UTR / Transaction reference') as HTMLInputElement).value).toBe('UPI1234567890')
  })

  it('does not display Manual UPI when the backend omits it as disabled or incomplete', async () => {
    setCheckoutOptions([])
    render(<MemoryRouter><CheckoutPage /></MemoryRouter>)
    fireEvent.click((await screen.findAllByRole('button', { name: '4. Payment Method' }))[0])

    await screen.findAllByRole('button', { name: '4. Payment Method' })
    expect(screen.queryByRole('radio', { name: /Manual UPI/ })).toBeNull()
    expect(screen.queryByRole('img', { name: 'Business UPI payment QR code' })).toBeNull()
  })
})
