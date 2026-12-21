import { useEffect, useState } from 'react'
import { NavLink } from 'react-router-dom'
import { Footer, Header } from '../components/Layout'
import { CATEGORY_REFERENCES } from '../data/catalogReferences'
import { useStore } from '../context/storeContextDef'
import { getPaginatedProducts, resolveAssetUrl, type Product } from '../services/api'

export function HomePage() {
  const [products, setProducts] = useState<Product[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const { addToCart, business, showToast } = useStore()

  useEffect(() => {
    let active = true
    getPaginatedProducts({ page: 1, pageSize: 6, sort: 'newest' })
      .then((res) => { if (active) setProducts(res.items) })
      .catch((issue) => { if (active) setLoadError(issue instanceof Error ? issue.message : 'Catalogue data is unavailable.') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [])

  return (
    <div className="site-shell">
      <Header />
      <main>
        <section className="hero-section">
          <div className="hero-copy">
            <p className="eyebrow">{business?.shop_name || 'OMKARA STEEL ROOFING'} · KALLIGUDI</p>
            <h1>Industrial roofing.<br /><em>Direct supply.</em></h1>
            <p className="hero-description">
              Shop colour-coated roofing sheets, Tata profiles, MS pipes, PUF panels, polycarbonate daylight sheets,
              ventilator fans, and roofing fasteners with verified specifications and transparent checkout.
            </p>
            <div className="hero-actions">
              <NavLink className="primary-action" to="/products">Shop all products</NavLink>
              <NavLink className="text-action" to="/categories">Browse 10 categories <span>↗</span></NavLink>
            </div>
          </div>
          <div className="roof-stage">
            <img src="/assets/products/color-coated-profile.jpg" alt="Profiled metal roofing sheet, illustrative reference" />
            <p className="roof-caption">Illustrative material reference · verified stock listed in catalogue</p>
          </div>
        </section>

        <section className="category-section home-categories">
          <div className="section-heading">
            <p className="eyebrow">10 Core Roofing Categories</p>
            <h2>Shop by material category.</h2>
          </div>
          <div className="category-strip-grid">
            {CATEGORY_REFERENCES.map((category, index) => (
              <NavLink key={category.slug} to={`/products?category=${encodeURIComponent(category.slug)}`} className="category-tile">
                <div className="category-tile-media">
                  <img src={category.image} alt={category.imageAlt} loading="lazy" />
                  <span className="photo-disclaimer">{category.note}</span>
                </div>
                <div className="category-tile-body">
                  <span>{String(index + 1).padStart(2, '0')}</span>
                  <h3>{category.name}</h3>
                </div>
              </NavLink>
            ))}
          </div>
          <NavLink className="section-link" to="/categories">Explore full category specifications <span>↗</span></NavLink>
        </section>

        <section className="featured-section">
          <div className="section-heading">
            <p className="eyebrow">Published storefront catalogue</p>
            <h2>Featured roofing materials.</h2>
          </div>
          {loading ? <div className="loading-panel">Loading published products...</div> : loadError ? (
            <p className="error-text" role="alert">Product availability could not be verified: {loadError}</p>
          ) : products.length === 0 ? (
            <div className="featured-empty">
              <div>
                <p className="eyebrow">Catalogue awaiting owner publishing</p>
                <h3>Verified products will appear here as soon as published by OMKARA.</h3>
              </div>
              <NavLink className="primary-action" to="/quote">Request a Project Quote</NavLink>
            </div>
          ) : (
            <div className="product-grid home-product-grid">
              {products.map((product) => {
                const canBuy = Boolean(product.is_purchasable && product.price != null && (product.stock_quantity ?? 0) > 0)
                return (
                  <article key={product.id} className="product-card">
                    <NavLink to={`/products/${product.id}`} className="product-card-visual">
                      {product.image_url ? (
                        <img src={resolveAssetUrl(product.image_url)} alt={product.product_name} loading="lazy" />
                      ) : (
                        <div className="product-image-placeholder"><span>OMKARA Catalogue</span><strong>Photo pending</strong></div>
                      )}
                    </NavLink>
                    <div className="product-card-copy">
                      <p>{product.category_name || 'Roofing Material'}{product.brand ? ` · ${product.brand}` : ''}</p>
                      <h3><NavLink to={`/products/${product.id}`}>{product.product_name}</NavLink></h3>
                      <div className="product-card-meta">
                        {product.price != null ? (
                          <strong>₹{Number(product.price).toLocaleString('en-IN')}</strong>
                        ) : (
                          <span>Price on Request</span>
                        )}
                        <span className={`stock-pill ${(product.stock_quantity ?? 0) > 0 ? 'in-stock' : 'out-stock'}`}>
                          {(product.stock_quantity ?? 0) > 0 ? 'In Stock' : 'Check Availability'}
                        </span>
                      </div>
                      <div className="product-card-actions">
                        {canBuy ? (
                          <button
                            type="button"
                            className="primary-action small-btn"
                            onClick={() => {
                              addToCart(product, 1).catch((err) => showToast(err instanceof Error ? err.message : 'Could not add item'))
                            }}
                          >
                            Add to Cart
                          </button>
                        ) : (
                          <NavLink className="secondary-action dark-outline small-btn" to={`/products/${product.id}`}>
                            View & Enquire
                          </NavLink>
                        )}
                      </div>
                    </div>
                  </article>
                )
              })}
            </div>
          )}
          <NavLink className="section-link" to="/products">Browse full product catalogue <span>↗</span></NavLink>
        </section>

        <section className="value-section">
          <p className="eyebrow">Why OMKARA STEEL ROOFING</p>
          <div className="value-grid">
            <h2>Verified specs. Reliable dispatch.</h2>
            <article><span>01</span><h3>Verified pricing & stock</h3><p>Only owner-approved prices and real inventory quantities are enabled for online checkout.</p></article>
            <article><span>02</span><h3>Project quotation support</h3><p>Need custom cut lengths or bulk rates? Submit a structured quotation request anytime.</p></article>
            <article><span>03</span><h3>Kalligudi yard & support</h3><p>Visit 121/2A, Unnipatti Main Road, Kalligudi or track your order status online.</p></article>
          </div>
        </section>

        <section className="enquiry-section">
          <div>
            <p className="eyebrow">Bulk & custom project orders</p>
            <h2>Need custom sheet lengths or a formal quotation?</h2>
          </div>
          <NavLink className="primary-action" to="/quote">Request a Quote</NavLink>
        </section>
      </main>
      <Footer />
    </div>
  )
}
