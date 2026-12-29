import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { ChatWidget } from './components/Layout'
import { PageMetadata } from './components/PageMetadata'
import { StoreProvider } from './context/StoreContext'
import { CartPage } from './pages/CartPage'
import { CategoriesPage, ComparePage, GalleryPage, ProductDetailPage, ProductsPage } from './pages/CatalogPages'
import { CheckoutPage } from './pages/CheckoutPage'
import { HomePage } from './pages/HomePage'
import { AboutPage, AIAssistantPage, ContactPage, NotFoundPage, QuotationPage } from './pages/InfoPages'
import { OrderConfirmationPage, TrackOrderPage } from './pages/OrderPages'

const pageMetadata = {
  '/': {
    title: 'OMKARA STEEL ROOFING | AC Sheets & Roofing Sheets',
    description: 'Explore roofing sheets and roofing products from OMKARA STEEL ROOFING. Browse product categories, view product images, request quotations and contact our business.',
  },
  '/products': {
    title: 'Roofing Sheets & AC Sheets Catalogue | OMKARA STEEL ROOFING',
    description: 'Browse published AC sheets, roofing sheets and other verified roofing products in the OMKARA STEEL ROOFING catalogue.',
  },
  '/categories': {
    title: 'Roofing Product Categories | OMKARA STEEL ROOFING',
    description: 'Explore categories from the published OMKARA STEEL ROOFING catalogue, including roofing sheets and related roofing products.',
  },
  '/about': {
    title: 'About OMKARA STEEL ROOFING | Roofing Products',
    description: 'Learn about OMKARA STEEL ROOFING and the roofing sheets, profiles and related products available from our business.',
  },
  '/gallery': {
    title: 'Roofing Sheets & Product Gallery | OMKARA STEEL ROOFING',
    description: 'View photos of published products in the OMKARA STEEL ROOFING catalogue and open product details.',
  },
  '/contact': {
    title: 'Contact OMKARA STEEL ROOFING | Product Enquiries',
    description: 'Contact OMKARA STEEL ROOFING about AC sheets, roofing sheets, product details and quotation requests.',
  },
  '/quote': {
    title: 'Request a Roofing Products Quote | OMKARA STEEL ROOFING',
    description: 'Request a quotation for published roofing products from OMKARA STEEL ROOFING.',
  },
  '/ai-assistant': {
    title: 'ROOFVERSE AI | OMKARA STEEL ROOFING Product Help',
    description: 'Ask ROOFVERSE AI about published OMKARA STEEL ROOFING products, categories and business information.',
  },
  '/compare': {
    title: 'Compare Roofing Products | OMKARA STEEL ROOFING',
    description: 'Compare verified specifications for published roofing products from OMKARA STEEL ROOFING.',
  },
  '/cart': {
    title: 'Shopping Cart | OMKARA STEEL ROOFING',
    description: 'Review items selected from the OMKARA STEEL ROOFING catalogue.',
  },
  '/checkout': {
    title: 'Checkout | OMKARA STEEL ROOFING',
    description: 'Complete your order from the OMKARA STEEL ROOFING customer website.',
  },
  '/track-order': {
    title: 'Track Your Order | OMKARA STEEL ROOFING',
    description: 'Look up an existing OMKARA STEEL ROOFING order using the order number and contact details used at checkout.',
  },
} satisfies Record<string, { title: string; description: string }>

function CustomerPageMetadata() {
  const { pathname, search } = useLocation()
  const normalizedPath = pathname.length > 1 ? pathname.replace(/\/+$/, '') : pathname

  if (/^\/products\/[^/]+$/.test(normalizedPath)) return null

  const page = pageMetadata[normalizedPath as keyof typeof pageMetadata]
  const privatePath = ['/cart', '/checkout', '/track-order'].includes(normalizedPath)
    || /^\/order-confirmation(?:\/|$)/.test(normalizedPath)
  const filteredCatalogue = normalizedPath === '/products' && Boolean(search)
  const metadata = page ?? {
    title: privatePath ? 'Order Confirmation | OMKARA STEEL ROOFING' : 'Page not found | OMKARA STEEL ROOFING',
    description: privatePath
      ? 'View the details of an order from OMKARA STEEL ROOFING.'
      : 'The requested page is not available on the OMKARA STEEL ROOFING website.',
  }

  return (
    <PageMetadata
      title={metadata.title}
      description={metadata.description}
      canonicalPath={normalizedPath}
      robots={privatePath || !page ? 'noindex, nofollow' : filteredCatalogue ? 'noindex, follow' : 'index, follow'}
    />
  )
}

function App() {
  return (
    <BrowserRouter>
      <CustomerPageMetadata />
      <StoreProvider>
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/products" element={<ProductsPage />} />
          <Route path="/products/:id" element={<ProductDetailPage />} />
          <Route path="/categories" element={<CategoriesPage />} />
          <Route path="/about" element={<AboutPage />} />
          <Route path="/gallery" element={<GalleryPage />} />
          <Route path="/contact" element={<ContactPage />} />
          <Route path="/cart" element={<CartPage />} />
          <Route path="/checkout" element={<CheckoutPage />} />
          <Route path="/order-confirmation/:id" element={<OrderConfirmationPage />} />
          <Route path="/track-order" element={<TrackOrderPage />} />
          <Route path="/orders" element={<Navigate to="/track-order" replace />} />
          <Route path="/compare" element={<ComparePage />} />
          <Route path="/ai-assistant" element={<AIAssistantPage />} />
          <Route path="/quote" element={<QuotationPage />} />
          <Route path="/quotation" element={<Navigate to="/quote" replace />} />
          <Route path="*" element={<NotFoundPage />} />
        </Routes>
        <ChatWidget />
      </StoreProvider>
    </BrowserRouter>
  )
}

export default App
