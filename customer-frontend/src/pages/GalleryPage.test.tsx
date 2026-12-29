// @vitest-environment jsdom

import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { MemoryRouter, Route, Routes } from 'react-router-dom'

const mocks = vi.hoisted(() => ({
  getProducts: vi.fn(),
  getCategories: vi.fn(),
}))

vi.mock('../context/storeContextDef', () => ({
  useStore: () => ({
    cart: {
      items: [],
      item_count: 0,
      subtotal: 0,
      tax_enabled: false,
      tax_label: 'GST',
      tax_rate_percent: 0,
      tax_amount: 0,
      estimated_total: 0,
      warnings: [],
    },
    customer: null,
    business: null,
    isAuthenticated: false,
  }),
}))

vi.mock('../services/api', () => ({
  getHealth: vi.fn().mockResolvedValue({ status: 'healthy' }),
  getBrands: vi.fn().mockResolvedValue([]),
  getCategories: mocks.getCategories,
  getPaginatedProducts: vi.fn(),
  getProduct: vi.fn(),
  getProducts: mocks.getProducts,
  normalizePhoneInput: (value: string) => value.replace(/\D/g, '').slice(-10),
  resolveAssetUrl: (value?: string | null) => value || '',
  sendAIMessage: vi.fn(),
}))

import { GalleryPage } from './CatalogPages'

function renderGallery() {
  return render(
    <MemoryRouter initialEntries={['/gallery']}>
      <Routes>
        <Route path="/gallery" element={<GalleryPage />} />
        <Route path="/products/:productId" element={<div>Product Detail Page</div>} />
      </Routes>
    </MemoryRouter>,
  )
}

describe('GalleryPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  afterEach(() => {
    cleanup()
  })

  it('displays only published available products with valid images and links to product detail', async () => {
    mocks.getProducts.mockResolvedValue([
      {
        id: 'prod-1',
        product_name: 'AC Roofing Sheet',
        slug: 'ac-roofing-sheet',
        image_url: 'https://storage.example.test/products/ac-sheet.jpg',
        category_slug: 'ac-roofing-sheet',
        is_available: true,
        is_active: true,
      },
      {
        id: 'prod-no-img',
        product_name: 'Sheet Without Photo',
        slug: 'sheet-without-photo',
        image_url: null,
        category_slug: 'ac-roofing-sheet',
        is_available: true,
      },
      {
        id: 'prod-invalid-img',
        product_name: 'Sheet Bad URL',
        slug: 'sheet-bad-url',
        image_url: 'javascript:alert(1)',
        category_slug: 'ac-roofing-sheet',
        is_available: true,
      },
      {
        id: 'prod-unpublished',
        product_name: 'Unpublished Sheet',
        slug: 'unpublished-sheet',
        image_url: 'https://storage.example.test/products/hidden.jpg',
        category_slug: 'ac-roofing-sheet',
        is_available: true,
        is_active: false,
      },
      {
        id: 'prod-unavailable',
        product_name: 'Unavailable Sheet',
        slug: 'unavailable-sheet',
        image_url: 'https://storage.example.test/products/unavailable.jpg',
        category_slug: 'ac-roofing-sheet',
        is_available: false,
      },
    ])
    mocks.getCategories.mockResolvedValue([
      { id: 'cat-1', name: 'AC Roofing Sheet', slug: 'ac-roofing-sheet' },
    ])

    renderGallery()

    const img = await screen.findByRole('img', { name: 'AC Roofing Sheet' })
    expect(img.getAttribute('src')).toBe('https://storage.example.test/products/ac-sheet.jpg')
    expect(screen.getByText('AC Roofing Sheet')).toBeTruthy()
    expect(screen.queryByText('Sheet Without Photo')).toBeNull()
    expect(screen.queryByText('Sheet Bad URL')).toBeNull()
    expect(screen.queryByText('Unpublished Sheet')).toBeNull()
    expect(screen.queryByText('Unavailable Sheet')).toBeNull()
    expect(screen.queryByText('Product photo coming soon')).toBeNull()

    fireEvent.click(img)
    expect(await screen.findByText('Product Detail Page')).toBeTruthy()
  })

  it('filters gallery items by category when multiple categories have valid images', async () => {
    mocks.getProducts.mockResolvedValue([
      {
        id: 'p1',
        product_name: 'Blue Profile Sheet',
        slug: 'blue-profile-sheet',
        image_url: 'https://storage.example.test/p1.jpg',
        category_slug: 'colour-coated',
        is_available: true,
      },
      {
        id: 'p2',
        product_name: 'Galvanised Ridge Cap',
        slug: 'galvanised-ridge-cap',
        image_url: 'https://storage.example.test/p2.jpg',
        category_slug: 'accessories',
        is_available: true,
      },
    ])
    mocks.getCategories.mockResolvedValue([
      { id: 'c1', name: 'Colour Coated', slug: 'colour-coated' },
      { id: 'c2', name: 'Accessories', slug: 'accessories' },
      { id: 'c3', name: 'Empty Category', slug: 'empty-category' },
    ])

    renderGallery()

    expect(await screen.findByText('Blue Profile Sheet')).toBeTruthy()
    expect(screen.getByText('Galvanised Ridge Cap')).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Empty Category' })).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: 'Accessories' }))
    expect(screen.queryByText('Blue Profile Sheet')).toBeNull()
    expect(screen.getByText('Galvanised Ridge Cap')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'All' }))
    expect(screen.getByText('Blue Profile Sheet')).toBeTruthy()
    expect(screen.getByText('Galvanised Ridge Cap')).toBeTruthy()
  })

  it('shows "Product images coming soon" when no eligible products exist or images fail to load', async () => {
    mocks.getProducts.mockResolvedValue([
      {
        id: 'p-broken',
        product_name: 'Broken Image Product',
        slug: 'broken-image-product',
        image_url: 'https://storage.example.test/broken.jpg',
        category_slug: 'ac-roofing-sheet',
        is_available: true,
      },
    ])
    mocks.getCategories.mockResolvedValue([
      { id: 'c1', name: 'AC Roofing Sheet', slug: 'ac-roofing-sheet' },
    ])

    renderGallery()

    const img = await screen.findByRole('img', { name: 'Broken Image Product' })
    fireEvent.error(img)

    expect(await screen.findByText('Product images coming soon')).toBeTruthy()
    expect(screen.queryByText('Broken Image Product')).toBeNull()
    expect(screen.queryByText('Product photo coming soon')).toBeNull()
  })

  it('still renders products if category fetch fails', async () => {
    mocks.getProducts.mockResolvedValue([
      {
        id: 'p1',
        product_name: 'AC Sheet',
        slug: 'ac-sheet',
        image_url: 'https://storage.example.test/ac.jpg',
        category_slug: 'ac-roofing-sheet',
        is_available: true,
      },
    ])
    mocks.getCategories.mockRejectedValue(new Error('Categories offline'))

    renderGallery()

    expect(await screen.findByRole('img', { name: 'AC Sheet' })).toBeTruthy()
  })
})
