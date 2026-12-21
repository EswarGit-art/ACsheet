import { NavLink, useNavigate } from 'react-router-dom'
import { useEffect, useState, type ReactNode } from 'react'
import { getHealth, logoutAdmin, verifyAdminSession, type AdminIdentity } from '../services/api'

type AdminShellProps = {
  title: string
  eyebrow: string
  children: ReactNode
  action?: ReactNode
}

const navigation = [
  ['Dashboard', '/admin/dashboard', '▦'],
  ['Products', '/admin/products', '◇'],
  ['Categories', '/admin/categories', '▤'],
  ['Brands', '/admin/brands', '◆'],
  ['Inventory', '/admin/inventory', '▥'],
  ['Orders', '/admin/orders', '▰'],
  ['Payments', '/admin/payments', '₹'],
  ['Customers', '/admin/customers', '◉'],
  ['Enquiries', '/admin/enquiries', '✉'],
  ['Quotations', '/admin/quotations', '▧'],
  ['Analytics', '/admin/analytics', '↗'],
  ['AI Settings', '/admin/ai-settings', 'AI'],
  ['Business Settings', '/admin/settings', '⚙'],
  ['Media & Assets', '/admin/assets', '▧'],
  ['Account & Security', '/admin/security', '◎'],
]

export default function AdminShell({ title, eyebrow, children, action }: AdminShellProps) {
  const [collapsed, setCollapsed] = useState(false)
  const [mobileOpen, setMobileOpen] = useState(false)
  const [identity, setIdentity] = useState<AdminIdentity | null>(null)
  const [apiStatus, setApiStatus] = useState('checking')
  const navigate = useNavigate()

  useEffect(() => {
    let active = true
    verifyAdminSession().then((session) => {
      if (active) setIdentity(session)
    }).catch(() => {
      if (active) setIdentity(null)
    })
    getHealth().then((health) => {
      if (active) setApiStatus(health.status === 'healthy' ? 'online' : 'unavailable')
    }).catch(() => {
      if (active) setApiStatus('unavailable')
    })
    return () => { active = false }
  }, [])

  const closeMobile = () => setMobileOpen(false)
  const profileName = identity?.profile?.full_name || identity?.profile?.email || 'Account'
  const initials = profileName.split(/\s+/).filter(Boolean).slice(0, 2).map((part) => part[0]).join('').toUpperCase()

  return (
    <div className={`admin-shell ${collapsed ? 'sidebar-collapsed' : ''}`}>
      <aside className={`admin-sidebar ${mobileOpen ? 'mobile-open' : ''}`}>
        <div className="admin-brand-row">
          <div className="admin-brand">
            <img className="admin-brand-mark" src="/assets/business/omkara-logo.jpeg" alt="OM KARA Steel Roofing logo" />
            <div>
              <strong>ROOFVERSE</strong>
              <small>ADMIN</small>
            </div>
          </div>
          <button className="sidebar-toggle" type="button" onClick={() => setCollapsed(!collapsed)} aria-label="Collapse sidebar">
            ‹
          </button>
        </div>

        <nav aria-label="Admin navigation" onClick={closeMobile}>
          {navigation.map(([label, to, icon]) => (
            <NavLink key={to} to={to} className={({ isActive }) => isActive ? 'active' : ''}>
              <span className="nav-icon" aria-hidden="true">{icon}</span>
              <span className="nav-label">{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="owner-profile">
          <span className="owner-avatar">{initials || '?'}</span>
          <div>
            <strong>{profileName}</strong>
            <small>{identity?.profile?.role ?? 'Verifying account'}</small>
          </div>
        </div>

        <button
          className="logout-button"
          type="button"
          onClick={async () => {
            await logoutAdmin().catch(() => undefined)
            navigate('/admin/login')
          }}
        >
          <span aria-hidden="true">↪</span>
          <span className="nav-label">Logout</span>
        </button>
      </aside>

      {mobileOpen ? <button className="mobile-backdrop" type="button" aria-label="Close navigation" onClick={closeMobile} /> : null}

      <section className="admin-content">
        <header className="admin-header">
          <button className="mobile-menu" type="button" onClick={() => setMobileOpen(true)} aria-label="Open navigation">
            <span />
            <span />
            <span />
          </button>
          <div>
            <p>{eyebrow}</p>
            <h1>{title}</h1>
          </div>
          <div className="header-actions">
            {action}
            <span className={`backend-status ${apiStatus === 'unavailable' ? 'offline' : ''}`}>
              <i /> API {apiStatus}
            </span>
          </div>
        </header>
        <div className="admin-page-content">{children}</div>
      </section>
    </div>
  )
}
