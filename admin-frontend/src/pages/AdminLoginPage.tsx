import { useEffect, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { getAdminApiUrl, loginAdmin } from '../services/api'

export default function AdminLoginPage() {
  const navigate = useNavigate()
  const [showPassword, setShowPassword] = useState(false)
  const [loading, setLoading] = useState(false)
  const [apiConfigurationError] = useState(() => {
    try {
      getAdminApiUrl('/api/auth/bootstrap/status')
      return ''
    } catch (issue) {
      return issue instanceof Error ? issue.message : 'Production admin API URL is not configured.'
    }
  })
  const [error, setError] = useState(apiConfigurationError)
  const [ownerStatus, setOwnerStatus] = useState(apiConfigurationError ? 'unknown' : 'checking')

  useEffect(() => {
    if (apiConfigurationError) return
    let active = true
    fetch(getAdminApiUrl('/api/auth/bootstrap/status'))
      .then((response) => {
        if (!response.ok) throw new Error('Owner setup status is unavailable.')
        return response.json()
      })
      .then((status) => {
        if (active) setOwnerStatus(status.owner_exists ? 'exists' : 'missing')
      })
      .catch(() => {
        if (!active) return
        setOwnerStatus('unknown')
      })
    return () => { active = false }
  }, [apiConfigurationError])

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setError('')
    const form = new FormData(event.currentTarget)
    const identifier = String(form.get('identifier') ?? '').trim()
    const password = String(form.get('password') ?? '')

    if (!identifier || !password) {
      setError('Enter your account email or display name and password.')
      return
    }
    setLoading(true)
    try {
      const session = await loginAdmin(identifier, password)
      setLoading(false)
      if (session.password_change_required) {
        navigate('/admin/security?required=1', { replace: true })
      } else {
        navigate('/admin/dashboard', { replace: true })
      }
    } catch (issue) {
      setLoading(false)
      setError(issue instanceof Error ? issue.message : 'The secure login service is unavailable.')
    }
  }

  return (
    <main className="login-shell">
      <section className="login-brand-panel">
        <div className="login-brand">
          <img className="admin-brand-mark" src="/assets/business/omkara-logo.jpeg" alt="OM KARA Steel Roofing logo" />
          <div>
            <strong>ROOFVERSE AI</strong>
            <small>OWNER CONSOLE</small>
          </div>
        </div>
        <div className="login-brand-copy">
          <p className="eyebrow">OMKARA STEEL ROOFING</p>
          <h1>Management,<br /><em>with authority.</em></h1>
          <p>Products, quotations and operations in one focused workspace.</p>
        </div>
      </section>

      <section className="login-form-panel">
        <form className="login-form" onSubmit={submit} noValidate>
          <p className="eyebrow">Secure workspace</p>
          <h2>Welcome back</h2>
          <p className="development-notice">
            Sign in with the account email or exact display name on the admin profile. Secure Supabase authentication is used; passwords are never stored locally.
          </p>
          {ownerStatus === 'missing' ? (
            <p className="form-error" role="status">
              No active owner is configured. Owner setup requires a backend bootstrap secret and must be performed securely through the setup endpoint.
            </p>
          ) : null}
          {ownerStatus === 'unknown' ? (
            <p className="form-error" role="status">
              Owner setup status could not be verified. Confirm the backend database connection before attempting owner setup.
            </p>
          ) : null}

          <label>
            Account email or display name
            <input name="identifier" type="text" autoComplete="username" placeholder="Enter email or display name" required />
          </label>
          <label>
            Password
            <div className="password-field">
              <input
                name="password"
                type={showPassword ? 'text' : 'password'}
                autoComplete="current-password"
                placeholder="Enter password"
              />
              <button type="button" onClick={() => setShowPassword(!showPassword)}>
                {showPassword ? 'Hide' : 'Show'}
              </button>
            </div>
          </label>

          {error ? <p className="form-error" role="alert">{error}</p> : null}
          <button className="login-button" type="submit" disabled={loading}>
            {loading ? 'Opening workspace...' : 'Enter admin workspace'}
          </button>
          <p className="login-limitation">No public admin registration is available.</p>
        </form>
      </section>
    </main>
  )
}
