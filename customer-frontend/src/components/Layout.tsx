import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { NavLink, useNavigate } from 'react-router-dom'
import { useStore } from '../context/storeContextDef'
import { getHealth, normalizePhoneInput, sendAIMessage } from '../services/api'

const WHATSAPP = '8270479749'

export function Header() {
  const [open, setOpen] = useState(false)
  const [searchQuery, setSearchQuery] = useState('')
  const navigate = useNavigate()
  const { cart } = useStore()

  const handleSearch = (event: FormEvent) => {
    event.preventDefault()
    const trimmed = searchQuery.trim()
    setOpen(false)
    navigate(trimmed ? `/products?search=${encodeURIComponent(trimmed)}` : '/products')
  }

  return (
    <header
      className="site-header"
      onKeyDown={(event) => {
        if (event.key === 'Escape') setOpen(false)
      }}
    >
      <div className="header-top-row">
        <NavLink className="brand-lockup" to="/" aria-label="OMKARA STEEL ROOFING home" onClick={() => setOpen(false)}>
          <img className="brand-mark" src="/assets/business/omkara-logo.jpeg" alt="OM KARA Steel Roofing logo" />
          <span><strong>OMKARA</strong><small>STEEL ROOFING</small></span>
        </NavLink>

        <form className="header-search" onSubmit={handleSearch} role="search">
          <input
            type="search"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search roofing sheets, Tata profile, MS pipes, screws..."
            aria-label="Search roofing products"
          />
          <button type="submit" aria-label="Submit search">Search</button>
        </form>

        <nav className="desktop-nav" aria-label="Primary navigation">
          <NavLink to="/" end>Home</NavLink>
          <NavLink to="/products">Products</NavLink>
          <NavLink to="/categories">Categories</NavLink>
          <NavLink to="/about">About Us</NavLink>
          <NavLink to="/gallery">Gallery</NavLink>
          <NavLink to="/contact">Contact</NavLink>
        </nav>

        <div className="header-utility-actions">
          <NavLink className="cart-nav-pill" to="/cart" aria-label={`Shopping cart with ${cart.item_count} items`}>
            <span>Cart</span>
            <strong className="cart-badge">{cart.item_count}</strong>
          </NavLink>
          <NavLink className="header-action" to="/track-order">
            Track Order
          </NavLink>
          <button
            className="mobile-menu"
            type="button"
            aria-label={open ? 'Close navigation' : 'Open navigation'}
            aria-expanded={open}
            aria-controls="mobile-primary-navigation"
            onClick={() => setOpen((current) => !current)}
          >
            <span /><span /><span />
          </button>
        </div>
      </div>

      <nav id="mobile-primary-navigation" className="mobile-nav" aria-label="Mobile navigation" hidden={!open}>
        <form className="mobile-search" onSubmit={handleSearch}>
          <input
            type="search"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search products..."
          />
          <button type="submit">Go</button>
        </form>
        <NavLink to="/" end onClick={() => setOpen(false)}>Home</NavLink>
        <NavLink to="/products" onClick={() => setOpen(false)}>Products</NavLink>
        <NavLink to="/categories" onClick={() => setOpen(false)}>Categories</NavLink>
        <NavLink to="/about" onClick={() => setOpen(false)}>About Us</NavLink>
        <NavLink to="/gallery" onClick={() => setOpen(false)}>Gallery</NavLink>
        <NavLink to="/contact" onClick={() => setOpen(false)}>Contact</NavLink>
        <NavLink to="/cart" onClick={() => setOpen(false)}>Cart ({cart.item_count})</NavLink>
        <NavLink to="/track-order" onClick={() => setOpen(false)}>Track Order</NavLink>
        <NavLink to="/quote" onClick={() => setOpen(false)}>Request a Quote</NavLink>
      </nav>
    </header>
  )
}

export function Footer() {
  const [health, setHealth] = useState('checking')
  const { business } = useStore()
  const whatsappLocalNumber = normalizePhoneInput(business?.whatsapp_number || WHATSAPP)
  const whatsappNumber = `91${/^\d{10}$/.test(whatsappLocalNumber) ? whatsappLocalNumber : WHATSAPP}`
  const phoneLocalNumber = normalizePhoneInput(business?.contact_number || '')
  const phoneNumber = `91${/^\d{10}$/.test(phoneLocalNumber) ? phoneLocalNumber : '6380805468'}`
  useEffect(() => {
    getHealth().then((r) => setHealth(r.status === 'healthy' ? 'online' : 'unavailable')).catch(() => setHealth('unavailable'))
  }, [])
  return (
    <footer className="site-footer">
      <div className="footer-main">
        <div>
          <p className="eyebrow">{business?.shop_name || 'OMKARA STEEL ROOFING'}</p>
          <h2>Roofing materials and product guidance from OMKARA STEEL ROOFING.</h2>
          <p className="footer-sub">{business?.opening_hours || '9:00 AM – 7:00 PM'}</p>
        </div>
        <div className="footer-links">
          <NavLink to="/products">All Products</NavLink>
          <NavLink to="/categories">Categories</NavLink>
          <NavLink to="/cart">Shopping Cart</NavLink>
          <NavLink to="/track-order">Track Order</NavLink>
          <NavLink to="/quote">Request a Quote</NavLink>
          <NavLink to="/compare">Compare Products</NavLink>
          <NavLink to="/ai-assistant">AI Assistant</NavLink>
          <NavLink to="/about">About Us</NavLink>
          <NavLink to="/gallery">Gallery</NavLink>
          <NavLink to="/contact">Contact Us</NavLink>
          <a href={`https://wa.me/${whatsappNumber}`} target="_blank" rel="noopener noreferrer">WhatsApp</a>
          <a href={`tel:+${phoneNumber}`}>Call {business?.contact_number || '6380805468'}</a>
        </div>
      </div>
      <div className="footer-bottom">
        <address>{business?.address || '121/2A, Unnipatti Main Road, Kalligudi.'}</address>
        <span>API: {health}</span>
      </div>
    </footer>
  )
}

export function PageFrame({ children, className = '' }: { children: ReactNode; className?: string }) {
  return (
    <div className={`site-shell ${className}`}>
      <Header />
      <main className="inner-page">{children}</main>
      <Footer />
    </div>
  )
}

export function PageHeading({ eyebrow, title, text }: { eyebrow: string; title: string; text?: string }) {
  return (
    <div className="page-heading">
      <p className="eyebrow">{eyebrow}</p>
      <h1>{title}</h1>
      {text ? <p>{text}</p> : null}
    </div>
  )
}

export function ChatWidget() {
  const [open, setOpen] = useState(false)
  const [message, setMessage] = useState('')
  const [loading, setLoading] = useState(false)
  const [messages, setMessages] = useState<Array<{ role: 'user' | 'assistant'; content: string }>>([
    { role: 'assistant', content: 'Welcome to ROOFVERSE AI. Ask about OMKARA STEEL ROOFING products, categories, or store contact details.' },
  ])

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const text = message.trim()
    if (!text) return
    setMessage('')
    setMessages((current) => [...current, { role: 'user', content: text }])
    setLoading(true)
    try {
      const result = await sendAIMessage(text, messages)
      setMessages((current) => [...current, { role: 'assistant', content: result.message }])
    } catch (issue) {
      setMessages((current) => [...current, {
        role: 'assistant',
        content: issue instanceof Error ? `${issue.message} For direct assistance, contact WhatsApp ${WHATSAPP}.` : 'The assistant is unavailable. Please contact OMKARA STEEL ROOFING.',
      }])
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className={`chat-widget ${open ? 'open' : ''}`}>
      {open ? (
        <section className="chat-panel" aria-label="ROOFVERSE AI assistant">
          <header>
            <div><p>ROOFVERSE AI</p><span>Verified catalogue assistant</span></div>
            <div className="chat-header-actions">
              <button type="button" onClick={() => {
                setMessages([{ role: 'assistant', content: 'Conversation cleared. How can I help?' }])
              }} aria-label="Clear conversation">Clear</button>
              <button type="button" onClick={() => setOpen(false)} aria-label="Close assistant">×</button>
            </div>
          </header>
          <div className="chat-messages">
            {messages.map((item, index) => (
              <div className={`chat-message ${item.role}`} key={`${item.role}-${index}`}>{item.content}</div>
            ))}
            {loading ? <div className="chat-message assistant">Checking verified catalogue data...</div> : null}
          </div>
          <form onSubmit={submit}>
            <input value={message} onChange={(event) => setMessage(event.target.value)} placeholder="Ask about roofing products" aria-label="Chat message" />
            <button type="submit" disabled={loading} aria-label="Send message">→</button>
          </form>
        </section>
      ) : null}
      <button className="chat-launcher" type="button" onClick={() => setOpen(!open)} aria-label={open ? 'Close AI assistant' : 'Open AI assistant'}>
        <span>AI</span>
      </button>
    </div>
  )
}
