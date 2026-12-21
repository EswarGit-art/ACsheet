import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import type { ReactNode } from 'react'
import { useEffect, useState } from 'react'
import AdminLoginPage from './pages/AdminLoginPage'
import {
  AISettingsPage,
  AnalyticsPage,
  CategoriesPage,
  CustomersPage,
  DashboardPage,
  BrandsPage,
  EnquiriesPage,
  AssetsPage,
  InventoryPage,
  OrdersPage,
  PaymentsPage,
  ProductsPage,
  QuotationsPage,
  SettingsPage,
  AccountSecurityPage,
} from './pages/AdminPages'
import { verifyAdminSession, type ApiError } from './services/api'

function ProtectedRoute({ children, allowRequiredPasswordChange = false }: { children: ReactNode; allowRequiredPasswordChange?: boolean }) {
  const token = sessionStorage.getItem('roofverse_admin_token')
  const [status, setStatus] = useState<'checking' | 'authenticated' | 'unauthorized' | 'password-change' | 'unavailable'>(
    () => token ? 'checking' : 'unauthorized',
  )

  useEffect(() => {
    if (!token) return
    verifyAdminSession()
      .then((session) => {
        if (session.password_change_required && !allowRequiredPasswordChange) {
          setStatus('password-change')
        } else {
          setStatus('authenticated')
        }
      })
      .catch((issue: ApiError) => {
        if (issue.status === 401 || issue.status === 403) {
          sessionStorage.removeItem('roofverse_admin_token')
          sessionStorage.removeItem('roofverse_admin_refresh_token')
          setStatus('unauthorized')
        } else {
          setStatus('unavailable')
        }
      })
  }, [token, allowRequiredPasswordChange])

  if (status === 'checking') return <main className="auth-loading">Verifying secure admin session...</main>
  if (status === 'unavailable') return <main className="auth-loading" role="alert">Admin session verification is temporarily unavailable. Your session has been preserved; retry when the API is reachable.</main>
  if (status === 'unauthorized') return <Navigate to="/admin/login" replace />
  if (status === 'password-change') return <Navigate to="/admin/security?required=1" replace />
  return children
}

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Navigate to="/admin/login" replace />} />
        <Route path="/admin" element={<Navigate to="/admin/dashboard" replace />} />
        <Route path="/admin/login" element={<AdminLoginPage />} />
        <Route path="/admin/dashboard" element={<ProtectedRoute><DashboardPage /></ProtectedRoute>} />
        <Route path="/admin/products" element={<ProtectedRoute><ProductsPage /></ProtectedRoute>} />
        <Route path="/admin/categories" element={<ProtectedRoute><CategoriesPage /></ProtectedRoute>} />
        <Route path="/admin/brands" element={<ProtectedRoute><BrandsPage /></ProtectedRoute>} />
        <Route path="/admin/inventory" element={<ProtectedRoute><InventoryPage /></ProtectedRoute>} />
        <Route path="/admin/customers" element={<ProtectedRoute><CustomersPage /></ProtectedRoute>} />
        <Route path="/admin/enquiries" element={<ProtectedRoute><EnquiriesPage /></ProtectedRoute>} />
        <Route path="/admin/quotations" element={<ProtectedRoute><QuotationsPage /></ProtectedRoute>} />
        <Route path="/admin/orders" element={<ProtectedRoute><OrdersPage /></ProtectedRoute>} />
        <Route path="/admin/payments" element={<ProtectedRoute><PaymentsPage /></ProtectedRoute>} />
        <Route path="/admin/analytics" element={<ProtectedRoute><AnalyticsPage /></ProtectedRoute>} />
        <Route path="/admin/settings" element={<ProtectedRoute><SettingsPage /></ProtectedRoute>} />
        <Route path="/admin/ai-settings" element={<ProtectedRoute><AISettingsPage /></ProtectedRoute>} />
        <Route path="/admin/assets" element={<ProtectedRoute><AssetsPage /></ProtectedRoute>} />
        <Route path="/admin/security" element={<ProtectedRoute allowRequiredPasswordChange><AccountSecurityPage /></ProtectedRoute>} />
        <Route path="*" element={<Navigate to="/admin/login" replace />} />
      </Routes>
    </BrowserRouter>
  )
}

export default App
