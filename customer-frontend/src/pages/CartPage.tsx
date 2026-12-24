import { useEffect } from 'react'
import { NavLink, useNavigate } from 'react-router-dom'
import { PageFrame, PageHeading } from '../components/Layout'
import { useStore } from '../context/storeContextDef'
import { resolveAssetUrl } from '../services/api'

export function CartPage() {
  const navigate = useNavigate()
  const { cart, cartLoading, cartValidationError, updateCartQuantity, removeCartItem, setBuyNowSelection, refreshCart, showToast } = useStore()

  useEffect(() => {
    if (cart.items.length > 0) {
      refreshCart()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const handleCheckout = () => {
    setBuyNowSelection(null)
    navigate('/checkout')
  }

  return (
    <PageFrame className="cart-page">
      <PageHeading
        eyebrow="Shopping cart"
        title={`Your Cart (${cart.item_count})`}
        text="Review your quantities. Prices and stock are confirmed with the backend during cart review and checkout."
      />

      {cart.warnings.length > 0 ? (
        <div className="alert-banner" role="alert">
          {cart.warnings.map((w, idx) => <div key={idx}>{w}</div>)}
        </div>
      ) : null}
      {cartValidationError ? <div className="alert-banner" role="alert">{cartValidationError}</div> : null}

      {cartLoading ? (
        <div className="loading-panel">Synchronizing cart with verified inventory...</div>
      ) : cart.items.length === 0 ? (
        <div className="empty-state">
          <p className="eyebrow">Empty cart</p>
          <h2>Your shopping cart is empty.</h2>
          <p>Browse our roofing sheets, MS pipes, PUF panels, ventilators, and fasteners to get started.</p>
          <NavLink className="primary-action" to="/products">Continue Shopping</NavLink>
        </div>
      ) : (
        <div className="cart-layout">
          <div className="cart-items-col">
            {cart.items.map((item) => (
              <article key={item.id} className="cart-item-card">
                <div className="cart-item-thumb">
                  {item.image_url ? (
                    <img src={resolveAssetUrl(item.image_url)} alt={item.product_name} />
                  ) : (
                    <div className="cart-thumb-empty">OMKARA</div>
                  )}
                </div>
                <div className="cart-item-info">
                  <p className="eyebrow">{item.category_name || 'Roofing Material'}{item.brand ? ` · ${item.brand}` : ''}</p>
                  <h3><NavLink to={`/products/${item.product_id}`}>{item.product_name}</NavLink></h3>
                  {item.selected_options && Object.keys(item.selected_options).length > 0 ? (
                    <div className="cart-options">
                      {Object.entries(item.selected_options).map(([k, v]) => (
                        <span key={k}>{k}: <strong>{v}</strong></span>
                      ))}
                    </div>
                  ) : null}
                  {item.issue ? <p className="error-text">{item.issue}</p> : null}
                  <div className="cart-item-controls">
                    <div className="qty-stepper">
                      <button
                        type="button"
                        aria-label="Decrease quantity"
                        onClick={() => {
                          updateCartQuantity(item.id, item.quantity - 1).catch((err) => showToast(err instanceof Error ? err.message : 'Update failed'))
                        }}
                      >
                        −
                      </button>
                      <input
                        type="number"
                        min={1}
                        max={Math.max(1, item.stock_quantity)}
                        value={item.quantity}
                        onChange={(e) => {
                          const next = Math.max(1, Number(e.target.value) || 1)
                          updateCartQuantity(item.id, next).catch((err) => showToast(err instanceof Error ? err.message : 'Update failed'))
                        }}
                      />
                      <button
                        type="button"
                        aria-label="Increase quantity"
                        disabled={item.quantity >= item.stock_quantity}
                        onClick={() => {
                          updateCartQuantity(item.id, item.quantity + 1).catch((err) => showToast(err instanceof Error ? err.message : 'Update failed'))
                        }}
                      >
                        +
                      </button>
                    </div>
                    <button
                      type="button"
                      className="text-danger-btn"
                      onClick={() => {
                        removeCartItem(item.id).catch((err) => showToast(err instanceof Error ? err.message : 'Remove failed'))
                      }}
                    >
                      Remove
                    </button>
                  </div>
                </div>
                <div className="cart-item-pricing">
                  <span>Unit: {item.unit_price != null ? `₹${Number(item.unit_price).toLocaleString('en-IN')}` : 'Pending'}</span>
                  <strong>{item.line_total != null ? `₹${Number(item.line_total).toLocaleString('en-IN')}` : 'Pending'}</strong>
                </div>
              </article>
            ))}
          </div>

          <aside className="cart-summary-card">
            <p className="eyebrow">Order summary</p>
            <h2>Price Details</h2>
            <dl className="summary-rows">
              <div><dt>Subtotal ({cart.item_count} items)</dt><dd>₹{Number(cart.subtotal).toLocaleString('en-IN')}</dd></div>
              <div>
                <dt>{cart.tax_enabled ? `${cart.tax_label} (${cart.tax_rate_percent}%)` : 'Tax'}</dt>
                <dd>{cart.tax_enabled ? `₹${Number(cart.tax_amount).toLocaleString('en-IN')}` : 'Not configured / confirmed at invoice'}</dd>
              </div>
              <div>
                <dt>Delivery Charge</dt>
                <dd>{cart.delivery_enabled && cart.delivery_charge != null ? `₹${Number(cart.delivery_charge).toLocaleString('en-IN')}` : 'Calculated at checkout'}</dd>
              </div>
              <div className="summary-total">
                <dt>Estimated Total</dt>
                <dd>₹{Number(cart.estimated_total).toLocaleString('en-IN')}</dd>
              </div>
            </dl>
            <p className="pending-note">All prices and inventory are re-verified by the backend during checkout.</p>
            <button
              type="button"
              className="primary-action full-width"
              disabled={cartLoading || Boolean(cartValidationError) || cart.items.some((i) => !i.can_checkout)}
              onClick={handleCheckout}
            >
              Proceed to Checkout
            </button>
            <NavLink className="secondary-action dark-outline full-width" to="/products" style={{ marginTop: 10 }}>
              Continue Shopping
            </NavLink>
          </aside>
        </div>
      )}
    </PageFrame>
  )
}
