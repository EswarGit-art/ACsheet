import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { NavLink } from 'react-router-dom'
import { PageFrame, PageHeading } from '../components/Layout'
import { useStore } from '../context/storeContextDef'
import { createEnquiry, createQuotation, getProducts, sendAIMessage, type Product } from '../services/api'

const WHATSAPP = '8270479749'

export function AboutPage() {
  const { business } = useStore()
  return (
    <PageFrame className="about-page">
      <PageHeading
        eyebrow="About OMKARA"
        title="Industrial roofing supply in Kalligudi."
        text="OMKARA STEEL ROOFING supplies roofing sheets, structural MS pipes, insulated panels, ventilators, and fasteners with transparent specifications."
      />
      <div className="about-layout">
        <article><p className="eyebrow">Business</p><h2>{business?.shop_name || 'OMKARA STEEL ROOFING'}</h2><p>Owner: {business?.owner_name || 'Marimuthu'}</p></article>
        <article><p className="eyebrow">Yard & Store</p><h2>Kalligudi</h2><address>{business?.address || '121/2A, Unnipatti Main Road, Kalligudi'}</address><p className="pending-note">Hours: {business?.opening_hours || '9:00 AM to 7:00 PM'}</p></article>
        <article><p className="eyebrow">Purchasing Clarity</p><h2>Direct Checkout & Quotes</h2><p>Items with verified pricing and stock can be ordered online. Custom cut lengths and unpriced items use direct quotations.</p></article>
      </div>
    </PageFrame>
  )
}

export function ContactPage() {
  const { business } = useStore()
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setStatus('')
    setError('')
    const form = new FormData(event.currentTarget)
    try {
      const result = await createEnquiry({
        full_name: String(form.get('full_name')),
        phone: String(form.get('phone')),
        email: String(form.get('email') || '') || null,
        location: String(form.get('location') || '') || null,
        message: String(form.get('message')),
      })
      setStatus(`Enquiry received. Reference ${result.reference}`)
      event.currentTarget.reset()
    } catch (issue) {
      setError(issue instanceof Error ? issue.message : 'Enquiry could not be submitted.')
    }
  }
  const wa = business?.whatsapp_number || WHATSAPP
  return (
    <PageFrame className="contact-page">
      <PageHeading eyebrow="Contact" title="Speak with OMKARA" text="For product information, custom lengths, and project enquiries." />
      <div className="contact-grid">
        <article><p className="eyebrow">Phone</p><p className="contact-value">{business?.contact_number || 'Pending confirmation'}</p><p className="pending-note">Business hours: {business?.opening_hours || '9:00 AM–7:00 PM'}</p></article>
        <article><p className="eyebrow">WhatsApp</p><a className="contact-value" href={`https://wa.me/91${wa}`} target="_blank" rel="noreferrer">+91 {wa}</a><a className="secondary-action" href={`https://wa.me/91${wa}`} target="_blank" rel="noreferrer">Open WhatsApp</a></article>
        <article><p className="eyebrow">Visit</p><address>{business?.address || '121/2A, Unnipatti Main Road, Kalligudi'}</address><a className="secondary-action" href={business?.maps_url || 'https://maps.google.com/?q=121%2F2A+Unnipatti+Main+Road+Kalligudi'} target="_blank" rel="noreferrer">Open location</a></article>
      </div>
      <form className="enquiry-form" onSubmit={submit}>
        <h2>Send an enquiry</h2>
        <label>Name<input name="full_name" required /></label>
        <label>Phone<input name="phone" type="tel" required /></label>
        <label>Email<input name="email" type="email" /></label>
        <label>Location<input name="location" /></label>
        <label className="wide">Message<textarea name="message" rows={5} required /></label>
        {error ? <p className="error-text">{error}</p> : null}
        {status ? <p className="success-text">{status}</p> : null}
        <button className="primary-action" type="submit">Send enquiry</button>
      </form>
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
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')
  useEffect(() => { getProducts().then(setProducts).catch((issue) => setLoadError(issue instanceof Error ? issue.message : 'Product data is unavailable.')) }, [])
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setStatus('')
    setError('')
    const form = new FormData(event.currentTarget)
    const selectedItems = Object.entries(items).filter(([, quantity]) => quantity > 0).map(([product_id, quantity]) => ({ product_id, quantity }))
    if (selectedItems.length === 0) {
      setError('Select at least one published product and quantity.')
      return
    }
    try {
      const result = await createQuotation({
        full_name: String(form.get('full_name')),
        phone: String(form.get('phone')),
        email: String(form.get('email') || '') || null,
        address: String(form.get('address') || '') || null,
        city: String(form.get('city') || '') || null,
        items: selectedItems,
        notes: String(form.get('notes') || '') || null,
      })
      setStatus(`Quotation ${result.quotation_number} created.`)
    } catch (issue) {
      setError(issue instanceof Error ? issue.message : 'Quotation could not be created.')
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
          <button className="primary-action" type="submit" disabled={products.length === 0 || Boolean(loadError)}>Create quotation</button>
        </section>
      </form>
    </PageFrame>
  )
}

export function NotFoundPage() {
  return <PageFrame><div className="empty-state"><p className="eyebrow">404</p><h1>Page not found.</h1><NavLink className="primary-action" to="/">Return home</NavLink></div></PageFrame>
}
