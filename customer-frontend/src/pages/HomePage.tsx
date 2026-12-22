import { useEffect, useState } from 'react'
import { NavLink } from 'react-router-dom'
import { Footer, Header } from '../components/Layout'
import { ProductFlipCard } from '../components/ProductFlipCard'
import { ProductPhoto } from '../components/ProductPhoto'
import { CATEGORY_REFERENCES, OFFICIAL_BRANDS } from '../data/catalogReferences'
import { getLocalProductImage } from '../data/productImages'
import { useStore } from '../context/storeContextDef'
import { getBrands, getPaginatedProducts, type Brand, type Product } from '../services/api'

export function HomePage() {
  const [products, setProducts] = useState<Product[]>([])
  const [brands, setBrands] = useState<Brand[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const { business } = useStore()
  const colourCoatedReference = CATEGORY_REFERENCES.find((category) => category.slug === 'colour-coated-roofing-sheets')

  useEffect(() => {
    let active = true
    getPaginatedProducts({ page: 1, pageSize: 6, sort: 'newest' })
      .then((res) => { if (active) setProducts(res.items) })
      .catch((issue) => { if (active) setLoadError(issue instanceof Error ? issue.message : 'Catalogue data is unavailable.') })
      .finally(() => { if (active) setLoading(false) })
    getBrands()
      .then((items) => { if (active) setBrands(items) })
      .catch(() => { if (active) setBrands([]) })
    return () => { active = false }
  }, [])

  return (
    <div className="site-shell">
      <Header />
      <main>
        <section className="hero-section">
          <div className="hero-copy">
            <p className="eyebrow">{business?.shop_name || 'OMKARA STEEL ROOFING'} · KALLIGUDI</p>
            <h1>Roofing materials.<br /><em>Clear choices.</em></h1>
            <p className="hero-description">
              OMKARA STEEL ROOFING supplies roofing sheets, profiles and related materials from Unnipatti, Kalligudi.
              Ask our team to confirm the product details, pricing and availability that fit your project.
            </p>
            <div className="hero-actions">
              <NavLink className="primary-action" to="/products">Explore products</NavLink>
              <NavLink className="text-action" to="/contact">Discuss your requirements <span>↗</span></NavLink>
            </div>
          </div>
          <div className="roof-stage">
            <ProductPhoto
              src={colourCoatedReference?.image}
              alt={colourCoatedReference?.imageAlt || 'Colour-coated roofing sheet'}
              label={colourCoatedReference?.name || 'Colour Coated Roofing Sheets'}
            />
            <p className="roof-caption">Illustrative material reference · verified stock listed in catalogue</p>
          </div>
        </section>

        <section className="category-section home-categories">
          <div className="section-heading">
            <p className="eyebrow">10 Core Roofing Categories</p>
            <h2>Shop by material category.</h2>
          </div>
          <div className="category-strip-grid">
            {CATEGORY_REFERENCES.map((category, index) => {
              const localImage = getLocalProductImage(category.slug)
              return (
                <NavLink key={category.slug} to={`/products?category=${encodeURIComponent(category.slug)}`} className="category-tile">
                  <div className="category-tile-media">
                    <ProductPhoto src={localImage || category.image} alt={category.imageAlt} label={category.name} />
                    {!localImage && category.image ? <span className="photo-disclaimer">{category.note}</span> : null}
                  </div>
                  <div className="category-tile-body">
                    <span>{String(index + 1).padStart(2, '0')}</span>
                    <h3>{category.name}</h3>
                  </div>
                </NavLink>
              )
            })}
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
            <div className="product-flip-grid">
              {products.map((product) => <ProductFlipCard key={product.id} product={product} />)}
            </div>
          )}
          <NavLink className="section-link" to="/products">Browse full product catalogue <span>↗</span></NavLink>
        </section>

        <section className="business-details-section">
          <div className="business-details-heading">
            <p className="eyebrow">OMKARA STEEL ROOFING · UNNIPATTI</p>
            <h2>Product details, confirmed for your project.</h2>
            <p>Talk to us about product options before ordering. Specifications, price and availability depend on the selected item.</p>
          </div>
          <div className="brand-showcase">
            <p className="eyebrow">Brands available</p>
            <div className="brand-name-list">
              {(brands.length > 0 ? brands.map((brand) => brand.name) : OFFICIAL_BRANDS).map((name) => <span key={name}>{name}</span>)}
            </div>
            <p className="brand-note">Confirm brand availability for the product you need.</p>
          </div>
          <div className="business-detail-grid">
            <article><span>01</span><h3>Thickness range</h3><p>0.30 mm – 0.47 mm. Available options depend on the selected product.</p></article>
            <article><span>02</span><h3>Warranty</h3><p>5–20 years depending on the selected brand and product. Confirm the applicable warranty before purchase.</p></article>
            <article><span>03</span><h3>Delivery & installation</h3><p>Delivery is confirmed for your location. Installation is within the customer's scope.</p></article>
          </div>
        </section>

        <section className="value-section">
          <p className="eyebrow">Why OMKARA STEEL ROOFING</p>
          <div className="value-grid">
            <h2>Verified specs. Reliable dispatch.</h2>
            <article><span>01</span><h3>Verified pricing & stock</h3><p>Only owner-approved prices and real inventory quantities are enabled for online checkout.</p></article>
            <article><span>02</span><h3>Project quotation support</h3><p>Need custom cut lengths or bulk rates? Submit a structured quotation request anytime.</p></article>
            <article><span>03</span><h3>Kalligudi yard & support</h3><p>Visit 121/2A, Unnipatti Main Road, Kalligudi. Contact us to confirm product and delivery details.</p></article>
          </div>
        </section>

        <section className="enquiry-section">
          <div>
            <p className="eyebrow">Bulk & custom project orders</p>
            <h2>Need help selecting roofing material for your project?</h2>
            <p>Share your product and location requirements with our team.</p>
          </div>
          <NavLink className="primary-action" to="/contact">Send an enquiry</NavLink>
        </section>
      </main>
      <Footer />
    </div>
  )
}
