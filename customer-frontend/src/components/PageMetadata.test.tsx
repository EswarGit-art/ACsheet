// @vitest-environment jsdom

import { cleanup, render } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { PageMetadata } from './PageMetadata'

afterEach(cleanup)

describe('PageMetadata', () => {
  it('updates titles, descriptions, canonical URLs and indexing directives when routes change', () => {
    const { rerender } = render(
      <PageMetadata
        title="Roofing Sheets | OMKARA STEEL ROOFING"
        description="Browse roofing sheets."
        canonicalPath="/products"
      />,
    )

    expect(document.title).toBe('Roofing Sheets | OMKARA STEEL ROOFING')
    expect(document.head.querySelector('meta[name="description"]')?.getAttribute('content')).toBe('Browse roofing sheets.')
    expect(document.head.querySelector('link[rel="canonical"]')?.getAttribute('href')).toBe('https://omkarasheet.vercel.app/products')
    expect(document.head.querySelector('meta[name="robots"]')?.getAttribute('content')).toBe('index, follow')

    rerender(
      <PageMetadata
        title="Track Your Order | OMKARA STEEL ROOFING"
        description="Look up an existing order."
        canonicalPath="/track-order"
        robots="noindex, nofollow"
      />,
    )

    expect(document.title).toBe('Track Your Order | OMKARA STEEL ROOFING')
    expect(document.head.querySelector('link[rel="canonical"]')?.getAttribute('href')).toBe('https://omkarasheet.vercel.app/track-order')
    expect(document.head.querySelector('meta[name="robots"]')?.getAttribute('content')).toBe('noindex, nofollow')
  })
})
