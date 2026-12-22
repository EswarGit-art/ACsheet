import { useState } from 'react'
import { NavLink } from 'react-router-dom'
import { ProductPhotoFallback } from './ProductPhotoFallback'
import { AIProductAssistant } from './AIProductAssistant'
import { CATEGORY_REFERENCES } from '../data/catalogReferences'
import { getLocalProductImage } from '../data/productImages'
import { resolveAssetUrl, type Product } from '../services/api'

const WHATSAPP_NUMBER = '918270479749'

function getProductCategory(product: Product) {
  return CATEGORY_REFERENCES.find((category) =>
    (product.category_slug && category.slug === product.category_slug)
    || (product.category_name && category.name.toLowerCase() === product.category_name.toLowerCase()),
  )
}

export function ProductFlipCard({ product }: { product: Product }) {
  const category = getProductCategory(product)
  const categorySlug = product.category_slug || product.category_name?.toLowerCase().replace(/[^a-z0-9]+/g, '-') || ''
  const supportsGeneralSheetThickness = [
    'colour-coated-roofing-sheets',
    'tata-profile-sheets',
    'tile-indian-tile-sheets',
    'linear-profile-sheets',
  ].includes(categorySlug)
  const localImage = getLocalProductImage(categorySlug)
  const productImage = product.image_url ? resolveAssetUrl(product.image_url) : ''
  const [failedImageSource, setFailedImageSource] = useState('')
  const [flipped, setFlipped] = useState(false)
  const [hovering, setHovering] = useState(false)
  const [manuallyControlled, setManuallyControlled] = useState(false)
  const isFlipped = manuallyControlled ? flipped : hovering
  const categoryImage = category?.image || ''
  const imageSource = productImage && failedImageSource !== productImage
    ? productImage
    : localImage && failedImageSource !== localImage
      ? localImage
      : categoryImage && failedImageSource !== categoryImage ? categoryImage : ''
  const isCategoryReference = Boolean(imageSource && imageSource === categoryImage && imageSource !== productImage && imageSource !== localImage)

  const description = product.description?.trim() || category?.description || 'Contact OMKARA STEEL ROOFING to confirm product details and suitability for your project.'
  const whatsappMessage = `Hello OMKARA STEEL ROOFING, I am interested in ${product.product_name}. Please share the available specifications and quotation.`
  const enquiryUrl = `/contact?product=${encodeURIComponent(product.product_name)}&category=${encodeURIComponent(product.category_name || '')}`
  const productUrl = `/products/${product.id}`
  const categoryUrl = categorySlug ? `/products?category=${encodeURIComponent(categorySlug)}` : '/products'
  const specifications = [
    product.thickness != null ? `Thickness: ${product.thickness} mm` : '',
    product.colour ? `Colour: ${product.colour}` : '',
    product.length != null ? `Length: ${product.length} ft` : '',
    product.width != null ? `Width: ${product.width} ft` : '',
    ...(product.variants?.thicknesses || []).map((thickness) => `Thickness option: ${thickness}`),
    ...(product.variants?.colours || []).map((colour) => `Colour option: ${colour}`),
    ...(product.variants?.lengths || []).map((length) => `Length option: ${length}`),
  ].filter(Boolean)

  const toggleFlip = () => {
    const nextFlipped = !isFlipped
    setManuallyControlled(true)
    setFlipped(nextFlipped)
  }

  const resetFlip = () => {
    setHovering(false)
    setFlipped(false)
    setManuallyControlled(false)
  }

  return (
    <article
      className={`product-flip-card${isFlipped ? ' is-flipped' : ''}`}
      onMouseEnter={() => setHovering(true)}
      onMouseLeave={resetFlip}
    >
      <div className="product-flip-card-inner">
        <section
          className="product-flip-face product-flip-front"
          aria-label={`${product.product_name} product card`}
          aria-hidden={isFlipped}
          inert={isFlipped}
          onClick={toggleFlip}
        >
          <div className="product-flip-image">
            {imageSource ? (
              <>
                <img
                  src={imageSource}
                  alt={isCategoryReference ? category?.imageAlt || product.product_name : product.product_name}
                  loading="lazy"
                  decoding="async"
                  onError={() => setFailedImageSource(imageSource)}
                />
                {isCategoryReference ? <span className="product-photo-disclaimer">{category?.note}</span> : null}
              </>
            ) : (
              <ProductPhotoFallback label={product.product_name} />
            )}
          </div>
          <div className="product-flip-front-copy">
            <p className="product-flip-category">{product.category_name || 'Roofing Material'}</p>
            <h3>{product.product_name}</h3>
            <p className="product-flip-description">{description}</p>
            {product.brand ? <span className="product-flip-brand">{product.brand}</span> : null}
            <button
              type="button"
              className="product-flip-indicator"
              onClick={(event) => {
                event.stopPropagation()
                toggleFlip()
              }}
              aria-expanded={isFlipped}
            >
              View details <span aria-hidden="true">↗</span>
            </button>
          </div>
        </section>

        <section className="product-flip-face product-flip-back" aria-label={`${product.product_name} details`} aria-hidden={!isFlipped} inert={!isFlipped}>
          <div>
            <p className="product-flip-category">{product.category_name || 'Roofing Material'}</p>
            <h3>{product.product_name}</h3>
            <p className="product-flip-back-description">{description}</p>
            {product.brand ? <p className="product-flip-back-brand">Available brand <strong>{product.brand}</strong></p> : null}
            <div className="product-flip-specifications">
              <span className="product-flip-spec-title">Specifications</span>
              {specifications.length > 0 ? (
                <ul>{specifications.map((specification) => <li key={specification}>{specification}</li>)}</ul>
              ) : supportsGeneralSheetThickness ? (
                <p>Roofing-sheet thickness: 0.30–0.47 mm. Confirm the applicable option for this product.</p>
              ) : (
                <p>Confirm available specifications with our team.</p>
              )}
            </div>
          </div>
          <div className="product-flip-actions">
            <NavLink className="product-flip-select" to={productUrl}>Select product <span aria-hidden="true">↗</span></NavLink>
            <NavLink className="product-flip-enquire" to={enquiryUrl}>Enquire now</NavLink>
            <a
              className="product-flip-whatsapp"
              href={`https://wa.me/${WHATSAPP_NUMBER}?text=${encodeURIComponent(whatsappMessage)}`}
              target="_blank"
              rel="noopener noreferrer"
            >
              WhatsApp enquiry <span aria-hidden="true">↗</span>
            </a>
            <NavLink className="product-flip-category-link" to={categoryUrl}>Browse this category</NavLink>
            <button type="button" className="product-flip-back-button" onClick={toggleFlip} aria-expanded={isFlipped}>
              Back to photo
            </button>
          </div>
        </section>
      </div>
      <AIProductAssistant
        productId={product.id}
        productName={product.product_name}
        categoryName={product.category_name || 'Roofing Material'}
        description={product.description}
        active={hovering}
        onDismiss={() => setHovering(false)}
      />
    </article>
  )
}
