import { useEffect, useState } from 'react'
import { NavLink, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { PageFrame, PageHeading } from '../components/Layout'
import { PageMetadata } from '../components/PageMetadata'
import { ProductFlipCard } from '../components/ProductFlipCard'
import { ProductPhoto } from '../components/ProductPhoto'
import { ProductPhotoFallback } from '../components/ProductPhotoFallback'
import { useStore } from '../context/storeContextDef'
import { CATEGORY_REFERENCES, type ProductCategoryReference } from '../data/catalogReferences'
import { getLocalProductImage } from '../data/productImages'
import {
  getBrands,
  getCategories,
  getPaginatedProducts,
  getProduct,
  getProducts,
  resolveAssetUrl,
  type Brand,
  type Category,
  type Product,
} from '../services/api'

function ProductImagePlaceholder() {
  return <ProductPhotoFallback />
}

function CategoryVisual({ category }: { category: ProductCategoryReference }) {
  return (
    <div className="category-card-image">
      <ProductPhoto src={category.image} alt={category.imageAlt} label={category.name} />
      <span className="photo-disclaimer">{category.note}</span>
    </div>
  )
}

export function CategoriesPage() {
  const [liveCategories, setLiveCategories] = useState<Category[]>([])
  useEffect(() => {
    getCategories().then(setLiveCategories).catch(() => null)
  }, [])

  const categoriesToShow = liveCategories.length > 0
    ? liveCategories.map((c, idx) => {
        const refMatch = CATEGORY_REFERENCES.find((r) => r.slug === c.slug || r.name.toLowerCase() === c.name.toLowerCase())
        const localImage = getLocalProductImage(c.slug)
        return {
          slug: c.slug,
          name: c.name,
          description: c.description || refMatch?.description || 'Browse verified products in this category.',
          image: c.image_url ? resolveAssetUrl(c.image_url) : (localImage || refMatch?.image || ''),
          imageAlt: c.image_url || localImage ? c.name : refMatch?.imageAlt || c.name,
          note: c.image_url || localImage ? '' : refMatch?.note || 'Verified product photo pending',
          index: idx,
        }
      })
    : CATEGORY_REFERENCES.map((r, idx) => {
        const localImage = getLocalProductImage(r.slug)
        return { ...r, image: localImage || r.image, note: localImage ? '' : r.note, index: idx }
      })

  return (
    <PageFrame className="categories-page">
      <PageHeading
        eyebrow="Product categories"
        title="Roofing materials & profiles"
        text="Browse all 10 OMKARA STEEL ROOFING material categories. Click any category to filter published inventory."
      />
      <div className="category-grid categories-grid">
        {categoriesToShow.map((category) => (
          <article className="category-card category-reference-card" key={category.slug}>
            <div className="category-card-image">
              <ProductPhoto src={category.image} alt={category.imageAlt} label={category.name} />
              {category.image && category.note ? <span className="photo-disclaimer">{category.note}</span> : null}
            </div>
            <span>{String(category.index + 1).padStart(2, '0')}</span>
            <h2>{category.name}</h2>
            <p>{category.description}</p>
            <NavLink className="category-action" to={`/products?category=${encodeURIComponent(category.slug)}`}>
              Browse products <span>↗</span>
            </NavLink>
          </article>
        ))}
      </div>
    </PageFrame>
  )
}

function getValidGalleryImageUrl(rawUrl?: string | null): string {
  const trimmed = rawUrl?.trim()
  if (!trimmed) return ''
  const resolved = resolveAssetUrl(trimmed)
  if (!resolved) return ''
  if (resolved.startsWith('/')) return resolved
  try {
    const parsed = new URL(resolved)
    return parsed.protocol === 'https:' || parsed.protocol === 'http:' ? resolved : ''
  } catch {
    return ''
  }
}

export function GalleryPage() {
  const [products, setProducts] = useState<Product[]>([])
  const [categories, setCategories] = useState<Category[]>([])
  const [selectedCategory, setSelectedCategory] = useState('')
  const [failedImages, setFailedImages] = useState<Record<string, true>>({})
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [retryCount, setRetryCount] = useState(0)

  useEffect(() => {
    let active = true
    Promise.allSettled([getProducts(), getCategories()])
      .then(([productsResult, categoriesResult]) => {
        if (!active) return
        if (productsResult.status === 'rejected') {
          const issue = productsResult.reason
          setError(issue instanceof Error ? issue.message : 'Product data is unavailable.')
          return
        }
        setProducts(productsResult.value)
        setCategories(categoriesResult.status === 'fulfilled' ? categoriesResult.value : [])
        setFailedImages({})
        setError('')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [retryCount])

  const eligibleProducts = products.filter((product) => {
    const isPublished = (product as Product & { is_active?: boolean }).is_active !== false
    const isAvailable = product.is_available !== false
    const imageUrl = getValidGalleryImageUrl(product.image_url)
    return isPublished && isAvailable && Boolean(imageUrl) && !failedImages[product.id]
  })

  const eligibleCategorySlugs = new Set(
    eligibleProducts.map((product) => product.category_slug).filter(Boolean),
  )
  const filterCategories = categories.filter((category) => eligibleCategorySlugs.has(category.slug))
  const visibleProducts = selectedCategory
    ? eligibleProducts.filter((product) => product.category_slug === selectedCategory)
    : eligibleProducts

  return (
    <PageFrame className="gallery-page">
      <PageHeading
        eyebrow="Published catalogue"
        title="Product gallery"
        text="Photos of published, available products directly from our catalogue. Select any image to view product details."
      />
      {loading ? <div className="loading-panel">Loading product images...</div> : error ? (
        <div className="empty-state" role="alert">
          <p className="error-text">Product data could not be loaded: {error}</p>
          <button className="secondary-action dark-outline" type="button" onClick={() => {
            setLoading(true)
            setError('')
            setRetryCount((count) => count + 1)
          }}>Retry</button>
        </div>
      ) : eligibleProducts.length === 0 ? (
        <div className="empty-state">
          <p className="eyebrow">Product gallery</p>
          <h2>Product images coming soon</h2>
        </div>
      ) : (
        <>
          {filterCategories.length > 1 ? (
            <div className="gallery-filters" role="group" aria-label="Filter gallery by category">
              <button
                type="button"
                className={selectedCategory === '' ? 'gallery-filter-btn active' : 'gallery-filter-btn'}
                aria-pressed={selectedCategory === ''}
                onClick={() => setSelectedCategory('')}
              >
                All
              </button>
              {filterCategories.map((category) => (
                <button
                  key={category.id}
                  type="button"
                  className={selectedCategory === category.slug ? 'gallery-filter-btn active' : 'gallery-filter-btn'}
                  aria-pressed={selectedCategory === category.slug}
                  onClick={() => setSelectedCategory(category.slug)}
                >
                  {category.name}
                </button>
              ))}
            </div>
          ) : null}
          {visibleProducts.length === 0 ? (
            <div className="empty-state">
              <p className="eyebrow">Product gallery</p>
              <h2>Product images coming soon</h2>
            </div>
          ) : (
            <div className="gallery-grid">
              {visibleProducts.map((product) => {
                const imageUrl = getValidGalleryImageUrl(product.image_url)
                return (
                  <article className="gallery-card gallery-product-card" key={product.id}>
                    <NavLink
                      className="gallery-card-link"
                      to={`/products/${encodeURIComponent(product.id)}`}
                      aria-label={`View details for ${product.product_name}`}
                    >
                      <div className="gallery-card-media">
                        <img
                          src={imageUrl}
                          alt={product.product_name}
                          loading="lazy"
                          decoding="async"
                          onError={() => {
                            setFailedImages((current) => (
                              current[product.id] ? current : { ...current, [product.id]: true }
                            ))
                          }}
                        />
                      </div>
                      <h2 className="gallery-card-title">{product.product_name}</h2>
                    </NavLink>
                  </article>
                )
              })}
            </div>
          )}
        </>
      )}
    </PageFrame>
  )
}

export function ProductsPage() {
  const [categories, setCategories] = useState<Category[]>([])
  const [brands, setBrands] = useState<Brand[]>([])
  const [products, setProducts] = useState<Product[]>([])
  const [total, setTotal] = useState(0)
  const [totalPages, setTotalPages] = useState(0)
  const [searchParams, setSearchParams] = useSearchParams()
  const search = searchParams.get('search') ?? ''
  const category = searchParams.get('category') ?? ''
  const brand = searchParams.get('brand') ?? ''
  const sort = searchParams.get('sort') ?? 'name_asc'
  const availability = searchParams.get('availability') ?? 'all'
  const page = Number(searchParams.get('page') || 1)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const updateFilter = (updates: Record<string, string | null>) => {
    setLoading(true)
    setLoadError('')
    const next = new URLSearchParams(searchParams)
    Object.entries(updates).forEach(([k, v]) => {
      if (v) next.set(k, v)
      else next.delete(k)
    })
    setSearchParams(next, { replace: true })
  }

  const setSearch = (val: string) => updateFilter({ search: val || null, page: null })
  const setCategory = (val: string) => updateFilter({ category: val || null, page: null })
  const setBrand = (val: string) => updateFilter({ brand: val || null, page: null })
  const setSort = (val: string) => updateFilter({ sort: val === 'name_asc' ? null : val, page: null })
  const setAvailability = (val: string) => updateFilter({ availability: val === 'all' ? null : val, page: null })
  const setPage = (next: number | ((p: number) => number)) => {
    const nextPage = typeof next === 'function' ? next(page) : next
    updateFilter({ page: nextPage > 1 ? String(nextPage) : null })
  }

  useEffect(() => {
    let active = true
    Promise.all([
      getCategories(),
      getBrands(),
      getPaginatedProducts({
        search,
        category,
        brand,
        sort,
        availability,
        page,
        pageSize: 12,
      }),
    ])
      .then(([categoryRows, brandRows, pageData]) => {
        if (!active) return
        setCategories(categoryRows)
        setBrands(brandRows)
        setProducts(pageData.items)
        setTotal(pageData.total)
        setTotalPages(pageData.total_pages)
      })
      .catch((issue) => {
        if (active) setLoadError(issue instanceof Error ? issue.message : 'Catalogue data is unavailable.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [search, category, brand, sort, availability, page])

  const categoryChoices = categories.length > 0
    ? categories.map((c) => ({ slug: c.slug, name: c.name }))
    : CATEGORY_REFERENCES.map((c) => ({ slug: c.slug, name: c.name }))

  return (
    <PageFrame className="products-page">
      <PageHeading
        eyebrow="Product catalogue"
        title="Roofing Materials Store"
        text="Filter by category, brand, or availability. Products with verified prices and stock can be added directly to your cart."
      />
      <div className="catalogue-toolbar ecom-toolbar">
        <label>
          Search
          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search product or brand"
          />
        </label>
        <label>
          Category
          <select value={category} onChange={(event) => setCategory(event.target.value)}>
            <option value="">All categories</option>
            {categoryChoices.map((item) => <option key={item.slug} value={item.slug}>{item.name}</option>)}
          </select>
        </label>
        <label>
          Brand
          <select value={brand} onChange={(event) => setBrand(event.target.value)}>
            <option value="">All brands</option>
            {brands.map((item) => <option key={item.id} value={item.name}>{item.name}</option>)}
          </select>
        </label>
        <label>
          Availability
          <select value={availability} onChange={(event) => setAvailability(event.target.value)}>
            <option value="all">All Published</option>
            <option value="in_stock">In Stock Only</option>
            <option value="purchasable">Buyable Online Only</option>
          </select>
        </label>
        <label>
          Sort by
          <select value={sort} onChange={(event) => setSort(event.target.value)}>
            <option value="name_asc">Name: A to Z</option>
            <option value="price_asc">Price: Low to High</option>
            <option value="price_desc">Price: High to Low</option>
            <option value="newest">Newest First</option>
          </select>
        </label>
      </div>

      <div className="catalogue-subbar">
        <span>{total} product(s) found</span>
        {(category || brand || search || availability !== 'all' || sort !== 'name_asc') ? (
          <button
            type="button"
            className="text-link-btn"
            onClick={() => updateFilter({ search: null, category: null, brand: null, availability: null, sort: null, page: null })}
          >
            Clear Filters
          </button>
        ) : null}
      </div>

      {loading ? <div className="loading-panel">Loading catalogue...</div> : loadError ? (
        <div className="empty-state" role="alert"><p className="eyebrow">Catalogue unavailable</p><h2>Product data could not be loaded.</h2><p>{loadError}</p></div>
      ) : products.length === 0 ? (
        <div className="empty-state">
          <p className="eyebrow">No matching products</p>
          <h2>{category || brand || search || availability !== 'all' ? 'No published products match your filter.' : 'No products have been published yet.'}</h2>
          <p>Verified products, specifications, and prices appear here once published by OMKARA STEEL ROOFING in the Admin console.</p>
          <div className="detail-actions">
            {(category || brand || search || availability !== 'all') ? (
              <button
                type="button"
                className="secondary-action dark-outline"
                onClick={() => updateFilter({ search: null, category: null, brand: null, availability: null, page: null })}
              >
                Clear Filters
              </button>
            ) : null}
            <NavLink className="primary-action" to="/quote">Request a Quotation</NavLink>
          </div>
        </div>
      ) : (
        <>
          <div className="product-flip-grid">
            {products.map((product) => <ProductFlipCard key={product.id} product={product} />)}
          </div>
          {totalPages > 1 ? (
            <div className="pagination-bar">
              <button type="button" className="secondary-action dark-outline" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Previous</button>
              <span>Page {page} of {totalPages}</span>
              <button type="button" className="secondary-action dark-outline" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>Next</button>
            </div>
          ) : null}
        </>
      )}
    </PageFrame>
  )
}

export function ProductDetailPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { addToCart, setBuyNowSelection, business, showToast } = useStore()
  const [product, setProduct] = useState<Product | null>(null)
  const [error, setError] = useState('')
  const [activeImage, setActiveImage] = useState('')
  const [quantity, setQuantity] = useState(1)
  const [selectedColour, setSelectedColour] = useState('')
  const [selectedThickness, setSelectedThickness] = useState('')
  const [selectedLength, setSelectedLength] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!id) return
    let active = true
    getProduct(id)
      .then((data) => {
        if (!active) return
        setError('')
        setProduct(data)
        const primaryImg = data.images?.find((i) => i.is_primary)?.image_url || data.images?.[0]?.image_url || data.image_url || ''
        setActiveImage(primaryImg)
        setSelectedColour(data.variants?.colours?.[0] ?? data.colour ?? '')
        setSelectedThickness(data.variants?.thicknesses?.[0] ?? (data.thickness != null ? `${data.thickness} mm` : ''))
        setSelectedLength(data.variants?.lengths?.[0] ?? (data.length != null ? `${data.length} ft` : ''))
        setQuantity(1)
      })
      .catch(() => {
        if (active) setError('Product details are unavailable or pending verification.')
      })
    return () => { active = false }
  }, [id])

  const selectedOptions = (): Record<string, string> => {
    const opts: Record<string, string> = {}
    if (selectedColour) opts.colour = selectedColour
    if (selectedThickness) opts.thickness = selectedThickness
    if (selectedLength) opts.length = selectedLength
    return opts
  }

  const handleAddToCart = async () => {
    if (!product) return
    setBusy(true)
    try {
      await addToCart(product, quantity, selectedOptions())
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Could not add item to cart.')
    } finally {
      setBusy(false)
    }
  }

  const handleBuyNow = async () => {
    if (!product) return
    if (!product.is_purchasable || product.price == null) {
      navigate('/quote')
      return
    }
    if ((product.stock_quantity ?? 0) < quantity) {
      showToast(`Only ${product.stock_quantity ?? 0} units available in stock.`)
      return
    }
    try {
      await addToCart(product, quantity, selectedOptions())
      setBuyNowSelection({ product, quantity, selected_options: selectedOptions() })
      navigate('/checkout?mode=buynow')
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Could not proceed to checkout.')
    }
  }

  const galleryList = product?.images && product.images.length > 0
    ? product.images.map((i) => i.image_url)
    : product?.image_url ? [product.image_url] : []

  const inStock = (product?.stock_quantity ?? 0) > 0
  const canCheckout = Boolean(product?.is_purchasable && product?.price != null && inStock)

  return (
    <PageFrame className="detail-page">
      {product && product.id === id ? (
        <PageMetadata
          title={`${product.product_name} | OMKARA STEEL ROOFING`}
          description={`${product.product_name}${product.category_name ? ` (${product.category_name})` : ''}. ${product.description?.trim()
            || `Contact OMKARA STEEL ROOFING to confirm product specifications and availability.`}`}
          canonicalPath={`/products/${encodeURIComponent(product.id)}`}
          image={product.images?.find((image) => image.is_primary)?.image_url || product.image_url || undefined}
        />
      ) : null}
      {error ? (
        <div className="empty-state"><p className="eyebrow">Product unavailable</p><h2>Details are pending.</h2><p>{error}</p><NavLink className="primary-action" to="/products">Back to products</NavLink></div>
      ) : !product ? (
        <div className="loading-panel">Loading product details...</div>
      ) : (
        <>
          <div className="breadcrumb-row">
            <NavLink to="/products">Products</NavLink>
            <span>/</span>
            {product.category_slug ? (
              <>
                <NavLink to={`/products?category=${encodeURIComponent(product.category_slug)}`}>{product.category_name}</NavLink>
                <span>/</span>
              </>
            ) : null}
            <span>{product.product_name}</span>
          </div>

          <div className="detail-layout">
            <div className="detail-visual-col">
              <div className="detail-visual">
                {activeImage ? (
                  <img src={resolveAssetUrl(activeImage)} alt={product.product_name} />
                ) : (
                  <ProductImagePlaceholder />
                )}
              </div>
              {galleryList.length > 1 ? (
                <div className="gallery-thumbs">
                  {galleryList.map((imgUrl, idx) => (
                    <button
                      key={`${imgUrl}-${idx}`}
                      type="button"
                      className={`thumb-btn ${activeImage === imgUrl ? 'active' : ''}`}
                      onClick={() => setActiveImage(imgUrl)}
                    >
                      <img src={resolveAssetUrl(imgUrl)} alt={`${product.product_name} view ${idx + 1}`} />
                    </button>
                  ))}
                </div>
              ) : null}
            </div>

            <div className="detail-copy">
              <p className="eyebrow">{product.category_name || 'Roofing Material'}{product.brand ? ` · ${product.brand}` : ''}</p>
              <h1>{product.product_name}</h1>
              {product.sku ? <p className="sku-tag">SKU: {product.sku}</p> : null}

              <div className="detail-price-row">
                {product.price != null ? (
                  <strong className="detail-price">₹{Number(product.price).toLocaleString('en-IN')}{product.unit ? <small> / {product.unit}</small> : null}</strong>
                ) : (
                  <span className="detail-price">Price on Request</span>
                )}
                <span className={`stock-pill ${inStock ? 'in-stock' : 'out-stock'}`}>
                  {inStock ? `In Stock (${product.stock_quantity} available)` : 'Currently Out of Stock'}
                </span>
              </div>

              <p>{product.description || 'Verified product specifications and description are displayed below.'}</p>

              {(product.variants?.colours?.length || product.variants?.thicknesses?.length || product.variants?.lengths?.length) ? (
                <div className="variant-selectors">
                  {product.variants?.colours?.length ? (
                    <div className="variant-group">
                      <label>Select Colour</label>
                      <div className="variant-chips">
                        {product.variants.colours.map((c) => (
                          <button key={c} type="button" className={selectedColour === c ? 'active' : ''} onClick={() => setSelectedColour(c)}>{c}</button>
                        ))}
                      </div>
                    </div>
                  ) : null}
                  {product.variants?.thicknesses?.length ? (
                    <div className="variant-group">
                      <label>Select Thickness</label>
                      <div className="variant-chips">
                        {product.variants.thicknesses.map((t) => (
                          <button key={t} type="button" className={selectedThickness === t ? 'active' : ''} onClick={() => setSelectedThickness(t)}>{t}</button>
                        ))}
                      </div>
                    </div>
                  ) : null}
                  {product.variants?.lengths?.length ? (
                    <div className="variant-group">
                      <label>Select Length</label>
                      <div className="variant-chips">
                        {product.variants.lengths.map((l) => (
                          <button key={l} type="button" className={selectedLength === l ? 'active' : ''} onClick={() => setSelectedLength(l)}>{l}</button>
                        ))}
                      </div>
                    </div>
                  ) : null}
                </div>
              ) : null}

              <dl className="spec-grid">
                <div><dt>Brand</dt><dd>{product.brand || 'Confirmed on enquiry'}</dd></div>
                <div><dt>Thickness</dt><dd>{product.thickness != null ? `${product.thickness} mm` : 'Per variant / enquiry'}</dd></div>
                <div><dt>Length</dt><dd>{product.length != null ? `${product.length} ft` : 'Per variant / enquiry'}</dd></div>
                <div><dt>Width</dt><dd>{product.width != null ? `${product.width} ft` : 'Standard'}</dd></div>
                <div><dt>Colour</dt><dd>{selectedColour || product.colour || 'Standard'}</dd></div>
                <div><dt>Checkout Status</dt><dd>{product.is_purchasable && product.price != null ? 'Online Checkout Ready' : 'Quotation / Enquiry Only'}</dd></div>
              </dl>

              {canCheckout ? (
                <>
                  <div className="qty-row">
                    <label>Quantity</label>
                    <div className="qty-stepper">
                      <button type="button" onClick={() => setQuantity((q) => Math.max(1, q - 1))} aria-label="Decrease quantity">−</button>
                      <input
                        type="number"
                        min={1}
                        max={product.stock_quantity ?? 1}
                        value={quantity}
                        onChange={(e) => setQuantity(Math.max(1, Math.min(product.stock_quantity ?? 1, Number(e.target.value) || 1)))}
                      />
                      <button type="button" onClick={() => setQuantity((q) => Math.min(product.stock_quantity ?? 1, q + 1))} aria-label="Increase quantity">+</button>
                    </div>
                  </div>
                  <div className="detail-actions">
                    <button type="button" className="secondary-action dark-outline" disabled={busy} onClick={handleAddToCart}>
                      {busy ? 'Adding...' : 'Add to Cart'}
                    </button>
                    <button type="button" className="primary-action" disabled={busy} onClick={handleBuyNow}>
                      Buy Now
                    </button>
                  </div>
                </>
              ) : (
                <div className="detail-actions">
                  <NavLink className="primary-action" to="/quote">Request Quotation</NavLink>
                  <NavLink className="secondary-action dark-outline" to="/contact">Contact OMKARA</NavLink>
                </div>
              )}

              {(business?.delivery_information || business?.installation_policy || business?.warranty_policy) ? (
                <div className="detail-policies">
                  {business?.delivery_information ? (
                    <div><strong>Delivery:</strong> {business.delivery_information}</div>
                  ) : null}
                  {business?.installation_policy ? (
                    <div><strong>Installation:</strong> {business.installation_policy}</div>
                  ) : null}
                  {business?.warranty_policy ? (
                    <div><strong>Warranty:</strong> {business.warranty_policy}</div>
                  ) : null}
                </div>
              ) : null}
            </div>
          </div>

          {product.related_products && product.related_products.length > 0 ? (
            <section className="related-section">
              <div className="section-heading">
                <p className="eyebrow">Similar materials</p>
                <h2>Related products</h2>
              </div>
              <div className="product-grid catalogue-grid">
                {product.related_products.map((rel) => (
                  <NavLink key={rel.id} to={`/products/${rel.id}`} className="product-card">
                    <div className="product-card-visual">
                      {rel.image_url ? <img src={resolveAssetUrl(rel.image_url)} alt={rel.product_name} loading="lazy" /> : <ProductImagePlaceholder />}
                    </div>
                    <div className="product-card-copy">
                      <p>{rel.category_name || 'Roofing Material'}</p>
                      <h3>{rel.product_name}</h3>
                      {rel.price != null ? <strong>₹{Number(rel.price).toLocaleString('en-IN')}</strong> : <span>Price on Request</span>}
                    </div>
                  </NavLink>
                ))}
              </div>
            </section>
          ) : null}
        </>
      )}
    </PageFrame>
  )
}

export function ComparePage() {
  const [products, setProducts] = useState<Product[]>([])
  const [loadError, setLoadError] = useState('')
  const [left, setLeft] = useState('')
  const [right, setRight] = useState('')
  useEffect(() => { getProducts().then(setProducts).catch((issue) => setLoadError(issue instanceof Error ? issue.message : 'Product data is unavailable.')) }, [])
  const leftProduct = products.find((product) => product.id === left)
  const rightProduct = products.find((product) => product.id === right)
  return (
    <PageFrame className="compare-page">
      <PageHeading eyebrow="Product comparison" title="Compare with confidence" text="Compare only verified published specifications." />
      {loadError ? (
        <div className="empty-state" role="alert"><p className="eyebrow">Comparison unavailable</p><h2>Product data could not be loaded.</h2><p>{loadError}</p></div>
      ) : products.length === 0 ? (
        <div className="empty-state"><p className="eyebrow">Comparison pending</p><h2>No products are available to compare.</h2><p>Published specifications and prices must be available before comparison.</p></div>
      ) : (
        <>
          <div className="compare-selectors">
            <label>First product<select value={left} onChange={(event) => setLeft(event.target.value)}><option value="">Select a product</option>{products.map((product) => <option key={product.id} value={product.id}>{product.product_name}</option>)}</select></label>
            <label>Second product<select value={right} onChange={(event) => setRight(event.target.value)}><option value="">Select a product</option>{products.map((product) => <option key={product.id} value={product.id}>{product.product_name}</option>)}</select></label>
          </div>
          {leftProduct || rightProduct ? (
            <div className="comparison-grid">
              {[leftProduct, rightProduct].map((product, index) => (
                <article key={index} className="comparison-card">
                  {product ? (
                    <>
                      <p className="eyebrow">{product.category_name || 'Category pending'}</p>
                      <h2>{product.product_name}</h2>
                      <dl>
                        <div><dt>Price</dt><dd>{product.price != null ? `₹${Number(product.price).toLocaleString('en-IN')}` : 'Price on Request'}</dd></div>
                        <div><dt>Brand</dt><dd>{product.brand || 'Pending'}</dd></div>
                        <div><dt>Thickness</dt><dd>{product.thickness ?? 'Pending'}</dd></div>
                        <div><dt>Length</dt><dd>{product.length ?? 'Pending'}</dd></div>
                        <div><dt>Width</dt><dd>{product.width ?? 'Pending'}</dd></div>
                        <div><dt>Colour</dt><dd>{product.colour || 'Pending'}</dd></div>
                      </dl>
                    </>
                  ) : <p className="comparison-empty">Select a product</p>}
                </article>
              ))}
            </div>
          ) : null}
        </>
      )}
    </PageFrame>
  )
}
export { CategoryVisual }
