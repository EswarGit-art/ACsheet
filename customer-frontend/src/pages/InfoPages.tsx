import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { NavLink, useSearchParams } from 'react-router-dom'
import { PageFrame, PageHeading } from '../components/Layout'
import { useStore } from '../context/storeContextDef'
import { CATEGORY_REFERENCES } from '../data/catalogReferences'
import { createEnquiry, createQuotation, getProducts, normalizePhoneInput, sendAIMessage, type Product } from '../services/api'

const BUSINESS_PHONE = '6380805468'
const BUSINESS_WHATSAPP = '8270479749'
function indianContactDigits(value: string | null | undefined, fallback: string): string {
  const localNumber = normalizePhoneInput(value || '')
  return /^\d{10}$/.test(localNumber) ? `91${localNumber}` : `91${fallback}`
}

function formatIndianPhone(digits: string): string {
  const localNumber = digits.slice(-10)
  return `+91 ${localNumber.slice(0, 5)} ${localNumber.slice(5)}`
}

export function AboutPage() {
  const { business } = useStore()
  return (
    <PageFrame className="about-page">
      <PageHeading
        eyebrow="About OMKARA STEEL ROOFING"
        title="Roofing materials, with clear information."
        text="OMKARA STEEL ROOFING serves customers from Unnipatti, Kalligudi with roofing sheets, profiles and related materials for a range of building projects."
      />
      <div className="about-layout">
        <article><p className="eyebrow">Business</p><h2>{business?.shop_name || 'OMKARA STEEL ROOFING'}</h2><p>Owner: {business?.owner_name || 'M. Muthumari'}</p></article>
        <article><p className="eyebrow">Visit our shop</p><h2>Kalligudi</h2><address>{business?.address || '121/2A, Unnipatti Main Road, Kalligudi.'}</address><p className="pending-note">Hours: {business?.opening_hours || '9:00 AM – 7:00 PM'}</p></article>
        <article><p className="eyebrow">Product information</p><h2>Choose with confidence</h2><p>Ask us to confirm product specifications, current availability and pricing for your requirements before ordering.</p></article>
      </div>
      <section className="about-facts">
        <div><p className="eyebrow">Roofing sheets</p><h2>0.30 mm – 0.47 mm</h2><p>Thickness range; confirm the available option for your selected product.</p></div>
        <div><p className="eyebrow">Installation</p><h2>Customer scope</h2><p>Installation is arranged within the customer's scope.</p></div>
        <div><p className="eyebrow">Warranty & delivery</p><h2>Confirm for your order</h2><p>Warranty is 5–20 years depending on brand and product. Delivery availability is confirmed based on your location.</p></div>
      </section>
    </PageFrame>
  )
}

export function ContactPage() {
  const { business } = useStore()
  const [searchParams] = useSearchParams()
  const [loading, setLoading] = useState(false)
  const [status, setStatus] = useState('')
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [phoneError, setPhoneError] = useState('')

  const callNumber = indianContactDigits(business?.contact_number, BUSINESS_PHONE)
  const whatsappNumber = indianContactDigits(business?.whatsapp_number, BUSINESS_WHATSAPP)
  const phoneDisplay = formatIndianPhone(callNumber)
  const whatsappDisplay = formatIndianPhone(whatsappNumber)
  const mapsUrl = business?.maps_url?.trim() || 'https://www.google.com/maps/search/?api=1&query=Unnipatti'
  const selectedProduct = searchParams.get('product')?.trim() || ''
  const requestedCategory = searchParams.get('category')?.trim() || ''
  const initialCategory = CATEGORY_REFERENCES.find((category) =>
    category.name.toLowerCase() === requestedCategory.toLowerCase()
    || category.slug === requestedCategory,
  )?.name || (selectedProduct ? 'Not sure yet' : '')

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setStatus('')
    setNotice('')
    setError('')
    setPhoneError('')
    const formElement = event.currentTarget
    if (!formElement.reportValidity()) return
    const form = new FormData(formElement)
    const phone = normalizePhoneInput(String(form.get('phone') || ''))
    if (!/^[6-9]\d{9}$/.test(phone)) {
      setPhoneError('Enter a valid 10-digit Indian mobile number starting with 6-9.')
      return
    }
    const productCategory = String(form.get('product_category') || '')
    const quantity = String(form.get('quantity') || '').trim()
    const message = String(form.get('message') || '').trim()
    setLoading(true)
    try {
      const result = await createEnquiry({
        full_name: String(form.get('full_name')),
        phone,
        email: String(form.get('email') || '') || null,
        location: String(form.get('location')),
        product_name: selectedProduct || productCategory,
        quantity: quantity || null,
        message,
      })
      if (result.status === 'duplicate') {
        setNotice(`This enquiry was already recorded. Reference ${result.reference}. ${result.email_status}`)
      } else if (result.email_sent) {
        setStatus(`Enquiry received and business notification sent. Reference ${result.reference}`)
      } else {
        setNotice(`Your enquiry was recorded as ${result.reference}, but its email notification was not delivered. ${result.email_status}`)
      }
      formElement.reset()
    } catch (issue) {
      setError(issue instanceof Error ? issue.message : 'Enquiry could not be submitted.')
    } finally {
      setLoading(false)
    }
  }
  const whatsappHref = `https://wa.me/${whatsappNumber}`
  return (
    <PageFrame className="contact-page">
      <section className="contact-hero">
        <p className="eyebrow">OMKARA STEEL ROOFING · KALLIGUDI</p>
        <h1>Let's Discuss Your Roofing Requirements</h1>
        <p>Connect with OMKARA STEEL ROOFING for roofing sheets, profiles and related materials.</p>
        <a className="contact-hero-action" href={whatsappHref} target="_blank" rel="noopener noreferrer">Send a WhatsApp enquiry <span aria-hidden="true">↗</span></a>
      </section>

      <div className="contact-content">
        <section className="contact-information" aria-labelledby="contact-information-title">
          <div className="contact-section-heading">
            <p className="eyebrow">Get in touch</p>
            <h2 id="contact-information-title">Business information</h2>
          </div>
          <div className="contact-grid">
            <article className="contact-card">
              <span className="contact-card-icon" aria-hidden="true">01</span>
              <p className="eyebrow">Call us</p>
              <a className="contact-value" href={`tel:+${callNumber}`}>{phoneDisplay}</a>
              <a className="contact-card-link" href={`tel:+${callNumber}`}>Call OMKARA <span aria-hidden="true">→</span></a>
            </article>
            <article className="contact-card">
              <span className="contact-card-icon" aria-hidden="true">02</span>
              <p className="eyebrow">WhatsApp</p>
              <a className="contact-value" href={whatsappHref} target="_blank" rel="noopener noreferrer">{whatsappDisplay}</a>
              <a className="contact-card-link" href={whatsappHref} target="_blank" rel="noopener noreferrer">Start a conversation <span aria-hidden="true">↗</span></a>
            </article>
            <article className="contact-card">
              <span className="contact-card-icon" aria-hidden="true">03</span>
              <p className="eyebrow">Visit our shop</p>
              <address>{business?.address || '121/2A, Unnipatti Main Road, Kalligudi.'}</address>
              <a className="contact-card-link" href={mapsUrl} target="_blank" rel="noopener noreferrer">View Unnipatti on Maps <span aria-hidden="true">↗</span></a>
            </article>
            <article className="contact-card">
              <span className="contact-card-icon" aria-hidden="true">04</span>
              <p className="eyebrow">Business hours</p>
              <p className="contact-value">{business?.opening_hours || '9:00 AM – 7:00 PM'}</p>
              <span className="contact-card-note">Contact us during shop hours.</span>
            </article>
          </div>
        </section>

        <section className="contact-enquiry" aria-labelledby="contact-enquiry-title">
          <div className="contact-enquiry-intro">
            <p className="eyebrow">Customer enquiry</p>
            <h2 id="contact-enquiry-title">Tell us what you need.</h2>
            <p>Share your product and location details. Our team can follow up to confirm product options, pricing and delivery availability.</p>
            <p className="contact-enquiry-note">Roofing sheet thickness ranges from 0.30 mm to 0.47 mm. Exact options depend on the selected product.</p>
          </div>
          <form className="enquiry-form" onSubmit={submit} noValidate>
            <label>Customer name<input name="full_name" autoComplete="name" required maxLength={120} /></label>
            <label>Mobile number<input name="phone" type="tel" autoComplete="tel" inputMode="tel" placeholder="10-digit mobile number" aria-describedby={phoneError ? 'contact-phone-error' : undefined} required /></label>
            {phoneError ? <p className="contact-form-error" id="contact-phone-error" role="alert">{phoneError}</p> : null}
            <label>Email address <span>(optional)</span><input name="email" type="email" autoComplete="email" maxLength={254} /></label>
            <label>Product category<select name="product_category" defaultValue={initialCategory} required>
              <option value="" disabled>Select a category</option>
              {CATEGORY_REFERENCES.map((category) => <option value={category.name} key={category.slug}>{category.name}</option>)}
              <option value="Not sure yet">Not sure yet</option>
            </select></label>
            <label>Required quantity <span>(optional)</span><input name="quantity" type="number" min="1" step="1" inputMode="numeric" placeholder="e.g. 25 sheets" /></label>
            <label>Location<input name="location" autoComplete="address-level2" required maxLength={160} /></label>
            <label className="wide">Message<textarea name="message" rows={4} required minLength={5} maxLength={2000} defaultValue={selectedProduct ? `Hello OMKARA STEEL ROOFING, I am interested in ${selectedProduct}. Please share the available specifications and quotation.` : ''} /></label>
            {error ? <p className="contact-form-error" role="alert">{error}</p> : null}
            {notice ? <p className="contact-form-warning" role="status">{notice}</p> : null}
            {status ? <p className="contact-form-success" role="status">{status}</p> : null}
            <button className="primary-action" type="submit" disabled={loading}>{loading ? 'Sending enquiry…' : 'Submit enquiry'}</button>
            <p className="contact-form-footnote">Your enquiry is sent securely to our existing customer enquiry service.</p>
          </form>
        </section>

        <section className="contact-map-section" aria-labelledby="contact-map-title">
          <div className="contact-map-copy">
            <p className="eyebrow">Find us</p>
            <h2 id="contact-map-title">Visit us in Unnipatti.</h2>
            <p>{business?.address || '121/2A, Unnipatti Main Road, Kalligudi.'}</p>
            <p className="contact-map-disclaimer">The map opens to Unnipatti. Confirm the shop location with us before travelling.</p>
            <a className="primary-action" href={mapsUrl} target="_blank" rel="noopener noreferrer">Get directions</a>
          </div>
          <div className="contact-map-frame">
            <iframe
              title="Google Maps search for Unnipatti"
              src="https://www.google.com/maps?q=Unnipatti&output=embed"
              loading="lazy"
              referrerPolicy="no-referrer-when-downgrade"
              allowFullScreen
            />
            <span>Map search area · Unnipatti</span>
          </div>
        </section>

        <section className="contact-support">
          <div>
            <p className="eyebrow">Product guidance</p>
            <h2>Need Help Choosing the Right Roofing Material?</h2>
            <p>Contact our team to discuss your roofing material requirements.</p>
          </div>
          <div className="contact-support-actions">
            <a className="primary-action" href={`tel:+${callNumber}`}>Call {phoneDisplay}</a>
            <a className="secondary-action" href={whatsappHref} target="_blank" rel="noopener noreferrer">WhatsApp us</a>
          </div>
        </section>
      </div>
    </PageFrame>
  )
}

export function AIAssistantPage() {
  const [message, setMessage] = useState('')
  const [reply, setReply] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setLoading(true)
    setError('')
    setReply('')
    try {
      const result = await sendAIMessage(message)
      setReply(result.message)
    } catch (issue) {
      setError(issue instanceof Error ? issue.message : 'AI assistant unavailable.')
    } finally {
      setLoading(false)
    }
  }
  return (
    <PageFrame className="assistant-page">
      <PageHeading eyebrow="ROOFVERSE AI" title="Ask about the verified range" text="The assistant answers strictly from published catalogue and business data." />
      <section className="assistant-layout">
        <form onSubmit={submit}>
          <label>Question<textarea value={message} onChange={(event) => setMessage(event.target.value)} required rows={5} placeholder="Ask about available categories, products, or business hours" /></label>
          <button className="primary-action" type="submit" disabled={loading}>{loading ? 'Checking verified data...' : 'Ask assistant'}</button>
        </form>
        <div className="assistant-answer">
          <p className="eyebrow">Response</p>
          {error ? <p className="error-text">{error}</p> : reply ? <p>{reply}</p> : <p className="pending-note">Ask a question to query verified OMKARA product information.</p>}
        </div>
      </section>
    </PageFrame>
  )
}

export function QuotationPage() {
  const [products, setProducts] = useState<Product[]>([])
  const [loadError, setLoadError] = useState('')
  const [items, setItems] = useState<Record<string, number>>({})
  const [submitting, setSubmitting] = useState(false)
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')
  useEffect(() => { getProducts().then(setProducts).catch((issue) => setLoadError(issue instanceof Error ? issue.message : 'Product data is unavailable.')) }, [])
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setStatus('')
    setError('')
    const formElement = event.currentTarget
    const form = new FormData(formElement)
    const selectedItems = Object.entries(items).filter(([, quantity]) => quantity > 0).map(([product_id, quantity]) => ({ product_id, quantity }))
    if (selectedItems.length === 0) {
      setError('Select at least one published product and quantity.')
      return
    }
    const cleanPhone = normalizePhoneInput(String(form.get('phone') || ''))
    if (!/^[6-9]\d{9}$/.test(cleanPhone)) {
      setError('Enter a valid 10-digit Indian mobile number starting with 6-9.')
      return
    }
    setSubmitting(true)
    try {
      const result = await createQuotation({
        full_name: String(form.get('full_name')),
        phone: cleanPhone,
        email: String(form.get('email') || '') || null,
        address: String(form.get('address') || '') || null,
        city: String(form.get('city') || '') || null,
        items: selectedItems,
        notes: String(form.get('notes') || '') || null,
      })
      setStatus(`Quotation ${result.quotation_number} created.`)
      setItems({})
      formElement.reset()
    } catch (issue) {
      setError(issue instanceof Error ? issue.message : 'Quotation could not be created.')
    } finally {
      setSubmitting(false)
    }
  }
  const selectedCount = useMemo(() => Object.values(items).filter((quantity) => quantity > 0).length, [items])
  return (
    <PageFrame className="quotation-page">
      <PageHeading eyebrow="Quotation" title="Request a formal quotation" text="Quotations are generated from verified database prices for your project quantities." />
      <form className="quotation-layout" onSubmit={submit}>
        <section className="quotation-form">
          <h2>Project details</h2>
          <label>Full name<input name="full_name" required /></label>
          <label>Phone number<input name="phone" type="tel" required /></label>
          <label>Email<input name="email" type="email" /></label>
          <label>Address<textarea name="address" rows={3} /></label>
          <label>City<input name="city" /></label>
          <label>Notes<textarea name="notes" rows={4} /></label>
        </section>
        <section className="quotation-products">
          <h2>Select products <span>{selectedCount}</span></h2>
          {loadError ? <p className="error-text" role="alert">Products could not be loaded: {loadError}</p> : products.length === 0 ? <p className="pending-note">No published products are available for selection.</p> : products.map((product) => (
            <label className="quotation-product" key={product.id}>
              <span><strong>{product.product_name}</strong><small>{product.price != null ? `₹${Number(product.price).toLocaleString('en-IN')}` : 'Price on Request'}</small></span>
              <input type="number" min="0" value={items[product.id] ?? 0} onChange={(event) => setItems((current) => ({ ...current, [product.id]: Number(event.target.value) }))} />
            </label>
          ))}
          {error ? <p className="error-text">{error}</p> : null}
          {status ? <p className="success-text">{status}</p> : null}
          <button className="primary-action" type="submit" disabled={submitting || products.length === 0 || Boolean(loadError)}>{submitting ? 'Creating quotation…' : 'Create quotation'}</button>
        </section>
      </form>
    </PageFrame>
  )
}

export function NotFoundPage() {
  return <PageFrame><div className="empty-state"><p className="eyebrow">404</p><h1>Page not found.</h1><NavLink className="primary-action" to="/">Return home</NavLink></div></PageFrame>
}
