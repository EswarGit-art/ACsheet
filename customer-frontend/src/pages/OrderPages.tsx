import { useEffect, useState, type FormEvent } from 'react'
import { NavLink, useLocation, useParams, useSearchParams } from 'react-router-dom'
import { PageFrame, PageHeading } from '../components/Layout'
import { useStore } from '../context/storeContextDef'
import {
  cancelGuestOrder,
  getGuestOrderDetail,
  lookupGuestOrder,
  resolveAssetUrl,
  type OrderDetail,
} from '../services/api'

const TRACKING_STEPS = [
  { key: 'pending_confirmation', label: '1. Order Placed' },
  { key: 'confirmed', label: '2. Order Confirmed' },
  { key: 'processing', label: '3. Processing' },
  { key: 'ready_for_dispatch', label: '4. Ready for Dispatch' },
  { key: 'shipped', label: '5. Shipped' },
  { key: 'out_for_delivery', label: '6. Out for Delivery' },
  { key: 'delivered', label: '7. Delivered' },
]

function normalizeTrackingStep(status: string): string {
  if (status === 'pending') return 'pending_confirmation'
  if (status === 'completed') return 'delivered'
  return status
}

function OrderDetailsCard({
  order,
  token,
  onOrderUpdated,
}: {
  order: OrderDetail
  token: string
  onOrderUpdated: (next: OrderDetail) => void
}) {
  const { showToast } = useStore()
  const [cancelling, setCancelling] = useState(false)

  const handleCancel = async () => {
    if (!confirm(`Cancel order ${order.order_number}?`)) return
    setCancelling(true)
    try {
      await cancelGuestOrder(order.id, token, 'Cancelled by customer')
      showToast('Order cancelled and inventory restored.')
      onOrderUpdated(await getGuestOrderDetail(order.id, token))
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Could not cancel order.')
    } finally {
      setCancelling(false)
    }
  }

  const normalizedStatus = normalizeTrackingStep(order.status)
  const currentStepIdx = TRACKING_STEPS.findIndex((s) => s.key === normalizedStatus)

  return (
    <>
      <div className="account-header-row" style={{ marginTop: 12 }}>
        <div>
          <p className="eyebrow">Order #{order.order_number}</p>
          <h2>{order.status_label}</h2>
          <p className="pending-note">
            Placed on {new Date(order.created_at).toLocaleString()} · Payment: <strong>{order.payment_status}</strong> ({order.payment_method?.toUpperCase() ?? 'NOT RECORDED'})
          </p>
        </div>
        {order.can_cancel ? (
          <button type="button" className="secondary-action dark-outline" disabled={cancelling} onClick={handleCancel}>
            {cancelling ? 'Cancelling...' : 'Cancel Order'}
          </button>
        ) : null}
      </div>

      {order.status === 'cancelled' ? (
        <div className="alert-banner">
          <strong>Order Cancelled</strong>{order.cancellation_reason ? ` — ${order.cancellation_reason}` : ''}
        </div>
      ) : (
        <section className="panel-card" style={{ marginBottom: 20 }}>
          <p className="eyebrow">Order Tracking (Internal Fulfilment Status)</p>
          <div className="tracking-stepper">
            {TRACKING_STEPS.map((st, idx) => (
              <div key={st.key} className={`tracking-node ${idx <= currentStepIdx ? 'reached' : ''} ${idx === currentStepIdx ? 'current' : ''}`}>
                <span className="node-dot">{idx <= currentStepIdx ? '✓' : idx + 1}</span>
                <strong>{st.label}</strong>
              </div>
            ))}
          </div>
        </section>
      )}

      <div className="account-grid">
        <section className="panel-card">
          <p className="eyebrow">Ordered Items</p>
          <h2>Items ({order.items.length})</h2>
          <div className="checkout-items-list">
            {order.items.map((item) => (
              <div key={item.id} className="checkout-line">
                <div style={{ display: 'flex', gap: 12, alignItems: 'center' }}>
                  {item.image_url ? (
                    <img src={resolveAssetUrl(item.image_url)} alt={item.product_name} style={{ width: 56, height: 56, objectFit: 'cover', border: '1px solid #ded8cd' }} />
                  ) : null}
                  <div>
                    <strong>{item.product_name}</strong>
                    <div className="pending-note">Qty: {item.quantity} × ₹{Number(item.unit_price).toLocaleString('en-IN')}</div>
                    {item.selected_options && Object.keys(item.selected_options).length > 0 ? (
                      <div className="pending-note">{Object.entries(item.selected_options).map(([k, v]) => `${k}: ${v}`).join(' · ')}</div>
                    ) : null}
                  </div>
                </div>
                <strong>₹{Number(item.total_price).toLocaleString('en-IN')}</strong>
              </div>
            ))}
          </div>
          <dl className="summary-rows" style={{ marginTop: 18 }}>
            <div><dt>Subtotal</dt><dd>₹{Number(order.subtotal).toLocaleString('en-IN')}</dd></div>
            <div><dt>Delivery Charge</dt><dd>₹{Number(order.delivery_charge).toLocaleString('en-IN')}</dd></div>
            <div><dt>Tax</dt><dd>₹{Number(order.tax_amount).toLocaleString('en-IN')}</dd></div>
            {order.discount_amount > 0 ? <div><dt>Discount</dt><dd>-₹{Number(order.discount_amount).toLocaleString('en-IN')}</dd></div> : null}
            <div className="summary-total"><dt>Final Total</dt><dd>₹{Number(order.total_amount).toLocaleString('en-IN')}</dd></div>
          </dl>
        </section>

        <section className="panel-card">
          <p className="eyebrow">Contact, Delivery & Payment</p>
          <h2>Fulfilment Details</h2>
          <div style={{ marginBottom: 14 }}>
            <strong>Customer</strong>
            <p className="pending-note">
              {order.customer_name || 'Guest'} · {order.customer_email || ''} · {order.customer_phone || ''}
            </p>
          </div>
          <div style={{ marginBottom: 14 }}>
            <strong>Delivery Address ({order.delivery_method})</strong>
            {order.delivery_address_snapshot?.pickup ? (
              <p className="pending-note">Store Pickup — OMKARA STEEL ROOFING, 121/2A, Unnipatti Main Road, Kalligudi.</p>
            ) : order.delivery_address_snapshot ? (
              <p className="pending-note">
                {String(order.delivery_address_snapshot.house_building ?? '')}, {String(order.delivery_address_snapshot.street ?? '')}
                {order.delivery_address_snapshot.area ? `, ${String(order.delivery_address_snapshot.area)}` : ''}<br />
                {String(order.delivery_address_snapshot.city ?? '')}
                {order.delivery_address_snapshot.district ? `, ${String(order.delivery_address_snapshot.district)}` : ''}, {String(order.delivery_address_snapshot.state ?? '')} — {String(order.delivery_address_snapshot.pin_code ?? '')}
              </p>
            ) : null}
            {order.delivery_information ? (
              <p className="pending-note"><strong>Delivery Info:</strong> {order.delivery_information}</p>
            ) : null}
            {order.expected_delivery_date ? (
              <p className="pending-note"><strong>Expected Delivery Date:</strong> {new Date(order.expected_delivery_date).toLocaleDateString()}</p>
            ) : null}
          </div>

          <div style={{ marginBottom: 16 }}>
            <strong>Payment Records</strong>
            {order.payments.map((p) => (
              <div key={p.id} className="payment-record-box">
                <div>Method: <strong>{p.provider.toUpperCase()} / {p.payment_method.toUpperCase()}</strong> · Status: <span className="status-chip">{p.status}</span></div>
                <div>Amount: ₹{Number(p.amount).toLocaleString('en-IN')} {p.currency}</div>
                {p.utr_reference ? <div>UTR / Transaction reference: <code>{p.utr_reference}</code></div> : null}
                {order.payment_method === 'manual_upi' && p.manual_verification_status === 'pending' ? (
                  <p className="pending-note" role="status">Payment is awaiting business verification. Your order will remain unpaid until verified.</p>
                ) : null}
                {order.payment_method === 'manual_upi' && p.manual_verification_status === 'verified' ? (
                  <p className="success-text" role="status">
                    Manual UPI payment verified{p.manual_reviewed_at ? ` on ${new Date(p.manual_reviewed_at).toLocaleString()}` : ''}.
                  </p>
                ) : null}
                {order.payment_method === 'manual_upi' && p.manual_verification_status === 'rejected' ? (
                  <p className="error-text" role="status">The submitted payment reference was rejected. Contact the business before making another payment.</p>
                ) : null}
                {p.gateway_payment_id ? <div>Gateway Reference: <code>{p.gateway_payment_id}</code></div> : null}
              </div>
            ))}
          </div>

          <div>
            <strong>Status History</strong>
            <div className="history-timeline">
              {order.status_history.map((h) => (
                <div key={h.id} className="history-item">
                  <div><strong>{h.status_label}</strong> <small>({h.actor_type})</small></div>
                  {h.note ? <p className="pending-note">{h.note}</p> : null}
                  <small>{new Date(h.created_at).toLocaleString()}</small>
                </div>
              ))}
            </div>
          </div>
        </section>
      </div>
    </>
  )
}

export function OrderConfirmationPage() {
  const { id } = useParams()
  const [searchParams] = useSearchParams()
  const location = useLocation()
  const token = searchParams.get('token') ?? ''
  const navState = (location.state as { emailStatus?: string; emailSent?: boolean } | null) ?? null
  const [order, setOrder] = useState<OrderDetail | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!id || !token) {
      return
    }
    let active = true
    getGuestOrderDetail(id, token)
      .then((data) => { if (active) setOrder(data) })
      .catch((err) => { if (active) setError(err instanceof Error ? err.message : 'Order details could not be loaded.') })
    return () => { active = false }
  }, [id, token])

  if (!token) {
    return (
      <PageFrame>
        <div className="empty-state" role="alert">
          <p className="eyebrow">Secure Order Access</p>
          <h2>Order access token is required.</h2>
          <p>Use the Track Order page with your Order Number and email or mobile number.</p>
          <NavLink className="primary-action" to="/track-order">Track Your Order</NavLink>
        </div>
      </PageFrame>
    )
  }

  return (
    <PageFrame className="order-confirmation-page">
      {error ? (
        <div className="empty-state" role="alert"><p className="eyebrow">Error</p><h2>Order unavailable</h2><p>{error}</p><NavLink className="primary-action" to="/track-order">Track Order</NavLink></div>
      ) : !order ? (
        <div className="loading-panel">Loading order confirmation...</div>
      ) : (
        <div className="confirmation-card">
          <p className="eyebrow">Order Received</p>
          <h1>Thank you, {order.customer_name || 'Customer'}. Order {order.order_number}</h1>
          {navState?.emailStatus ? (
            <p className={navState.emailSent ? 'success-text' : 'pending-note'}>
              {navState.emailStatus}
            </p>
          ) : (
            <p className="pending-note">Save your order number <strong>{order.order_number}</strong> and bookmark this page to track your order anytime.</p>
          )}

          <OrderDetailsCard order={order} token={token} onOrderUpdated={setOrder} />

          <div className="detail-actions" style={{ marginTop: 24 }}>
            <NavLink className="primary-action" to="/products">Continue Shopping</NavLink>
            <NavLink className="secondary-action dark-outline" to="/track-order">Track Another Order</NavLink>
          </div>
        </div>
      )}
    </PageFrame>
  )
}

export function TrackOrderPage() {
  const { recentOrders } = useStore()
  const [orderNumber, setOrderNumber] = useState('')
  const [contact, setContact] = useState('')
  const [foundOrder, setFoundOrder] = useState<OrderDetail | null>(null)
  const [activeToken, setActiveToken] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const handleLookup = async (event: FormEvent) => {
    event.preventDefault()
    setError('')
    setLoading(true)
    try {
      const res = await lookupGuestOrder(orderNumber.trim(), contact.trim())
      setFoundOrder(res)
      setActiveToken(res.access_token || '')
    } catch (err) {
      setFoundOrder(null)
      setError(err instanceof Error ? err.message : 'Order not found.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <PageFrame className="orders-page">
      <PageHeading
        eyebrow="Guest Order Tracking"
        title="Track Your Order"
        text="Enter your Order Number and the email address or mobile number used at checkout — no login required."
      />

      <div className="track-grid">
        <form className="panel-card stacked-form" onSubmit={handleLookup}>
          <p className="eyebrow">Order Lookup</p>
          <label>
            Order Number
            <input required value={orderNumber} onChange={(e) => setOrderNumber(e.target.value)} placeholder="e.g. ORD-20261221-1A2B3C4D" />
          </label>
          <label>
            Email Address or 10-Digit Mobile
            <input required value={contact} onChange={(e) => setContact(e.target.value)} placeholder="Email or mobile used at checkout" />
          </label>
          {error ? <p className="error-text" role="alert">{error}</p> : null}
          <button type="submit" className="primary-action" disabled={loading}>
            {loading ? 'Searching...' : 'Track Order'}
          </button>
        </form>

        <section className="panel-card">
          <p className="eyebrow">Recent Orders on This Browser</p>
          <h2>Quick Access</h2>
          {recentOrders.length === 0 ? (
            <p className="pending-note">Orders you place on this device will appear here for one-click tracking.</p>
          ) : (
            <div className="orders-list">
              {recentOrders.map((ro) => (
                <div key={ro.id} className="checkout-line">
                  <div>
                    <strong>{ro.order_number}</strong>
                    <div className="pending-note">₹{Number(ro.total_amount).toLocaleString('en-IN')} · {new Date(ro.created_at).toLocaleDateString()}</div>
                  </div>
                  <NavLink className="secondary-action dark-outline small-btn" to={`/order-confirmation/${ro.id}?token=${encodeURIComponent(ro.access_token)}`}>
                    View Order
                  </NavLink>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      {foundOrder ? (
        <div className="panel-card" style={{ marginTop: 24 }}>
          <OrderDetailsCard order={foundOrder} token={activeToken} onOrderUpdated={setFoundOrder} />
        </div>
      ) : null}
    </PageFrame>
  )
}
