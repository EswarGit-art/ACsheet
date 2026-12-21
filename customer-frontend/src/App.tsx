import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { ChatWidget } from './components/Layout'
import { StoreProvider } from './context/StoreContext'
import { CartPage } from './pages/CartPage'
import { CategoriesPage, ComparePage, GalleryPage, ProductDetailPage, ProductsPage } from './pages/CatalogPages'
import { CheckoutPage } from './pages/CheckoutPage'
import { HomePage } from './pages/HomePage'
import { AboutPage, AIAssistantPage, ContactPage, NotFoundPage, QuotationPage } from './pages/InfoPages'
import { OrderConfirmationPage, TrackOrderPage } from './pages/OrderPages'

function App() {
  return (
    <BrowserRouter>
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
