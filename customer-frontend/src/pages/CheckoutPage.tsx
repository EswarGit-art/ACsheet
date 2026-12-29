import { Fragment, useEffect, useMemo, useState, type FormEvent } from 'react'
import { NavLink, useNavigate, useSearchParams } from 'react-router-dom'
import { PageFrame, PageHeading } from '../components/Layout'
import { useStore } from '../context/storeContextDef'
import {
  createRazorpayOrder,
  getCheckoutConfig,
  normalizePhoneInput,
  placeOrder,
  previewCheckout,
  resolveAssetUrl,
  verifyRazorpayPayment,
  type CheckoutConfig,
  type CheckoutPreview,
  type PaymentOption,
} from '../services/api'

const INDIAN_MOBILE_RE = /^[6-9]\d{9}$/
const INDIAN_PIN_RE = /^[1-9]\d{5}$/

declare global {
  interface Window {
    Razorpay?: new (options: Record<string, unknown>) => { open: () => void }
  }
}

function loadRazorpayScript(): Promise<boolean> {
  if (window.Razorpay) return Promise.resolve(true)
  return new Promise((resolve) => {
    const script = document.createElement('script')
    script.src = 'https://checkout.razorpay.com/v1/checkout.js'
    script.onload = () => resolve(true)
    script.onerror = () => resolve(false)
    document.body.appendChild(script)
  })
}

function PaymentMethodIcon({ id }: { id: string }) {
  if (id === 'razorpay_upi') return <span className="pay-icon" aria-hidden="true">UPI</span>
  if (id === 'razorpay_debit_card') return <span className="pay-icon" aria-hidden="true">DC</span>
  if (id === 'razorpay_credit_card') return <span className="pay-icon" aria-hidden="true">CC</span>
  if (id === 'manual_upi') return <span className="pay-icon" aria-hidden="true">UPI</span>
  if (id === 'cod') return <span className="pay-icon" aria-hidden="true">₹</span>
  return <span className="pay-icon" aria-hidden="true">SHOP</span>
}

export function CheckoutPage() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const isBuyNow = searchParams.get('mode') === 'buynow'
  const { cart, buyNowSelection, setBuyNowSelection, clearLocalCart, saveRecentOrder, showToast } = useStore()

  const [step, setStep] = useState<1 | 2 | 3 | 4 | 5>(1)

  // Step 1: Customer Details
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [phone, setPhone] = useState('')

  // Step 2: Delivery Address
  const [houseBuilding, setHouseBuilding] = useState('')
  const [street, setStreet] = useState('')
  const [area, setArea] = useState('')
  const [city, setCity] = useState('')
  const [district, setDistrict] = useState('')
  const [stateName, setStateName] = useState('Tamil Nadu')
  const [pinCode, setPinCode] = useState('')
  const [deliveryInstructions, setDeliveryInstructions] = useState('')

  // Step 3 & 4: Delivery & Payment
  const [deliveryMethod, setDeliveryMethod] = useState<string>('store_pickup')
  const [paymentMethod, setPaymentMethod] = useState<string>('')
  const [utrReference, setUtrReference] = useState('')
  const [notes, setNotes] = useState('')

  const [preview, setPreview] = useState<CheckoutPreview | null>(null)
  const [fallbackConfig, setFallbackConfig] = useState<CheckoutConfig | null>(null)
  const [resolvedPreviewKey, setResolvedPreviewKey] = useState('')
  const [error, setError] = useState('')
  const [placing, setPlacing] = useState(false)
  const [savedPlacedOrder, setSavedPlacedOrder] = useState<{
    id: string
    order_number: string
    access_token: string
    email_status?: string
    email_sent?: boolean
    requires_online_payment?: boolean
  } | null>(null)

  const [idempotencyKey] = useState(() => {
    if (typeof crypto !== 'undefined' && crypto.randomUUID) return crypto.randomUUID()
    return `chk-${Date.now()}-${Math.random().toString(36).slice(2)}`
  })

  const checkoutItems = useMemo(() => {
    if (isBuyNow && buyNowSelection) {
      return [
        {
          product_id: buyNowSelection.product.id,
          quantity: buyNowSelection.quantity,
          selected_options: buyNowSelection.selected_options,
        },
      ]
    }
    return cart.items.map((item) => ({
      product_id: item.product_id,
      quantity: item.quantity,
      selected_options: item.selected_options,
    }))
  }, [isBuyNow, buyNowSelection, cart.items])

  const configSubtotal = useMemo(() => {
    if (isBuyNow && buyNowSelection) {
      return Number(buyNowSelection.product.price ?? 0) * buyNowSelection.quantity
    }
    return cart.subtotal
  }, [isBuyNow, buyNowSelection, cart.subtotal])

  useEffect(() => {
    let active = true
    getCheckoutConfig(pinCode.trim() || undefined, deliveryMethod, configSubtotal)
      .then((cfg) => {
        if (active) setFallbackConfig(cfg)
      })
      .catch(() => null)
    return () => { active = false }
  }, [pinCode, deliveryMethod, configSubtotal])

  const previewKey = useMemo(
    () => JSON.stringify({ checkoutItems, deliveryMethod, pin: pinCode.trim() }),
    [checkoutItems, deliveryMethod, pinCode],
  )
  const loadingPreview = checkoutItems.length > 0 && resolvedPreviewKey !== previewKey

  useEffect(() => {
    if (checkoutItems.length === 0) return
    let active = true
    previewCheckout({
      items: checkoutItems,
      delivery_method: deliveryMethod,
      pin_code: pinCode.trim() || null,
    })
      .then((data) => {
        if (!active) return
        setPreview(data)
        if (!data.delivery_options.some((d) => d.id === deliveryMethod && d.eligible)) {
          const firstEligible = data.delivery_options.find((d) => d.eligible)
          if (firstEligible) setDeliveryMethod(firstEligible.id)
        }
        setPaymentMethod((current) => {
          if (current && data.payment_options.some((p) => p.id === current && p.eligible)) {
            return current
          }
          return data.payment_options.find((p) => p.eligible)?.id ?? ''
        })
      })
      .catch((err) => {
        if (active) {
          setPreview(null)
          setError(err instanceof Error ? err.message : 'Could not validate checkout preview.')
        }
      })
      .finally(() => {
        if (active) setResolvedPreviewKey(previewKey)
      })
    return () => { active = false }
  }, [checkoutItems, deliveryMethod, pinCode, previewKey])

  if (checkoutItems.length === 0) {
    return (
      <PageFrame className="checkout-page">
        <div className="empty-state">
          <p className="eyebrow">Checkout</p>
          <h2>Your cart is empty.</h2>
          <p>Add purchasable roofing products to your cart before starting checkout.</p>
          <NavLink className="primary-action" to="/products">Browse Products</NavLink>
        </div>
      </PageFrame>
    )
  }

  const deliveryOptions = preview?.delivery_options ?? fallbackConfig?.delivery_options ?? []
  const paymentOptions: PaymentOption[] = preview?.payment_options ?? fallbackConfig?.payment_options ?? []
  const onlineOptions = paymentOptions.filter((o) => o.group === 'online' || o.provider === 'razorpay')
  const offlineOptions = paymentOptions.filter((o) => o.group === 'offline' || (o.provider !== 'razorpay'))

  const chosenDelivery = deliveryOptions.find((d) => d.id === deliveryMethod)
  const chosenPayment = paymentOptions.find((p) => p.id === paymentMethod)

  const validateCustomerStep = (): boolean => {
    const cleanPhone = normalizePhoneInput(phone)
    if (fullName.trim().length < 2) {
      setError('Please enter your full name.')
      return false
    }
    if (!email.includes('@') || !email.split('@')[1]?.includes('.')) {
      setError('Please enter a valid email address for order confirmation.')
      return false
    }
    if (!INDIAN_MOBILE_RE.test(cleanPhone)) {
      setError('Enter a valid 10-digit Indian mobile number starting with 6-9.')
      return false
    }
    setError('')
    return true
  }

  const validateAddressStep = (): boolean => {
    const cleanPin = pinCode.replace(/\s+/g, '')
    if (!houseBuilding.trim() || !street.trim() || !city.trim() || !stateName.trim()) {
      setError('Please complete house/building, street, city, and state.')
      return false
    }
    if (!INDIAN_PIN_RE.test(cleanPin)) {
      setError('Enter a valid 6-digit Indian PIN code.')
      return false
    }
    setError('')
    return true
  }

  const handleStep1Continue = (event: FormEvent) => {
    event.preventDefault()
    if (validateCustomerStep()) setStep(2)
  }

  const handleStep2Continue = (event: FormEvent) => {
    event.preventDefault()
    if (validateAddressStep()) setStep(3)
  }

  const handlePaymentStepContinue = () => {
    if (!chosenPayment || !chosenPayment.eligible) return
    if (paymentMethod === 'manual_upi' && !/^[A-Za-z0-9][A-Za-z0-9-]{5,63}$/.test(utrReference.trim())) {
      setError('Enter a valid UTR or transaction reference before continuing.')
      return
    }
    setError('')
    setStep(5)
  }

  const handlePlaceOrder = async () => {
    setError('')
    if (!validateCustomerStep()) {
      setStep(1)
      return
    }
    if (deliveryMethod !== 'store_pickup' && !validateAddressStep()) {
      setStep(2)
      return
    }
    if (!chosenPayment || !chosenPayment.eligible) {
      setError('Select an active and eligible payment method before placing your order.')
      setStep(4)
      return
    }
    if (paymentMethod === 'manual_upi' && !/^[A-Za-z0-9][A-Za-z0-9-]{5,63}$/.test(utrReference.trim())) {
      setError('Enter a valid UTR or transaction reference before placing your order.')
      setStep(4)
      return
    }

    const cleanPhone = normalizePhoneInput(phone)
    const cleanPin = pinCode.replace(/\s+/g, '')
    const hasAddress = Boolean(houseBuilding.trim() && street.trim() && city.trim() && INDIAN_PIN_RE.test(cleanPin))

    setPlacing(true)
    try {
      let activeOrder = savedPlacedOrder
      if (!activeOrder) {
        const order = await placeOrder({
          customer: {
            full_name: fullName.trim(),
            email: email.trim().toLowerCase(),
            phone: cleanPhone,
          },
          address: hasAddress
            ? {
                house_building: houseBuilding.trim(),
                street: street.trim(),
                area: area.trim() || null,
                city: city.trim(),
                district: district.trim() || null,
                state: stateName.trim(),
                pin_code: cleanPin,
                delivery_instructions: deliveryInstructions.trim() || null,
              }
            : null,
          items: checkoutItems,
          delivery_method: deliveryMethod,
          payment_method: paymentMethod,
          utr_reference: paymentMethod === 'manual_upi' ? utrReference.trim() : null,
          notes: notes.trim() || null,
          idempotency_key: idempotencyKey,
        })

        const token = order.access_token || ''
        if (token) {
          saveRecentOrder({
            id: order.id,
            order_number: order.order_number,
            access_token: token,
            created_at: order.created_at,
            total_amount: Number(order.total_amount),
            email_status: order.email_status,
          })
        }
        activeOrder = {
          id: order.id,
          order_number: order.order_number,
          access_token: token,
          email_status: order.email_status,
          email_sent: order.email_sent,
          requires_online_payment: order.requires_online_payment,
        }
        if (token) {
          setSavedPlacedOrder(activeOrder)
        }
      }

      const token = activeOrder.access_token
      if (activeOrder.requires_online_payment && token) {
        const loaded = await loadRazorpayScript()
        if (!loaded || !window.Razorpay) {
          throw new Error('Razorpay checkout script could not be loaded. Use Track Order with your order number to retry.')
        }
        const rzOrder = await createRazorpayOrder(activeOrder.id, token)
        await new Promise<void>((resolve, reject) => {
          const rzp = new window.Razorpay!({
            key: rzOrder.key_id,
            amount: rzOrder.amount,
            currency: rzOrder.currency,
            name: 'OMKARA STEEL ROOFING',
            description: `Order ${rzOrder.order_number}`,
            order_id: rzOrder.razorpay_order_id,
            prefill: {
              name: fullName.trim(),
              email: email.trim().toLowerCase(),
              contact: cleanPhone,
            },
            handler: async (resp: {
              razorpay_order_id: string
              razorpay_payment_id: string
              razorpay_signature: string
            }) => {
              try {
                await verifyRazorpayPayment({
                  order_id: activeOrder!.id,
                  access_token: token,
                  razorpay_order_id: resp.razorpay_order_id,
                  razorpay_payment_id: resp.razorpay_payment_id,
                  razorpay_signature: resp.razorpay_signature,
                })
                resolve()
              } catch (verErr) {
                reject(verErr)
              }
            },
            modal: {
              ondismiss: () => {
                reject(new Error('Payment modal closed before completion. Your order is saved as Pending Confirmation.'))
              },
            },
          })
          rzp.open()
        })
      }

      if (isBuyNow) {
        setBuyNowSelection(null)
      } else {
        clearLocalCart()
      }
      navigate(`/order-confirmation/${activeOrder.id}?token=${encodeURIComponent(token)}`, {
        replace: true,
        state: { emailStatus: activeOrder.email_status, emailSent: activeOrder.email_sent },
      })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Order could not be placed.')
      showToast(err instanceof Error ? err.message : 'Checkout error')
    } finally {
      setPlacing(false)
    }
  }

  const renderPaymentCard = (opt: PaymentOption) => (
    <Fragment key={opt.id}>
      <label
        className={`payment-option-card ${paymentMethod === opt.id ? 'selected' : ''} ${!opt.eligible ? 'disabled' : ''}`}
      >
        <input
          type="radio"
          name="payment_method"
          disabled={!opt.eligible}
          checked={paymentMethod === opt.id}
          onChange={() => {
            setPaymentMethod(opt.id)
            setError('')
          }}
        />
        <PaymentMethodIcon id={opt.id} />
        <div className="payment-card-body">
          <div className="radio-title-row">
            <strong>{opt.label}</strong>
            <span className={`stock-pill ${opt.eligible ? 'in-stock' : 'out-stock'}`}>{opt.status_label}</span>
          </div>
          <p className="pending-note">{opt.description}</p>
        </div>
      </label>
      {paymentMethod === 'manual_upi' && opt.id === 'manual_upi' ? (
        <div className="panel-card manual-upi-payment-details">
          <p className="eyebrow">Manual UPI Payment</p>
          {opt.qr_image_url ? (
            <img
              src={resolveAssetUrl(opt.qr_image_url)}
              alt="Business UPI payment QR code"
              style={{ display: 'block', width: 'min(100%, 260px)', margin: '12px auto', objectFit: 'contain' }}
            />
          ) : null}
          <p><strong>UPI ID:</strong> <code>{opt.upi_id}</code></p>
          <button
            type="button"
            className="secondary-action dark-outline small-btn"
            onClick={async () => {
              try {
                if (!navigator.clipboard?.writeText) throw new Error('Clipboard access is unavailable.')
                await navigator.clipboard.writeText(opt.upi_id || '')
                showToast('UPI ID copied.')
              } catch {
                setError('Could not copy the UPI ID. Please copy it manually.')
              }
            }}
          >
            Copy UPI ID
          </button>
          <p><strong>Google Pay number:</strong> {opt.mobile}</p>
          <p><strong>Receiver:</strong> {opt.receiver_name}</p>
          <p className="pending-note" style={{ whiteSpace: 'pre-wrap' }}>{opt.instructions}</p>
          <label className="stacked-label">
            UTR / Transaction reference
            <input
              type="text"
              autoComplete="off"
              minLength={6}
              maxLength={64}
              pattern="[A-Za-z0-9][A-Za-z0-9-]{5,63}"
              required
              value={utrReference}
              onChange={(event) => {
                setUtrReference(event.target.value)
                setError('')
              }}
              placeholder="Enter the reference shown by your UPI app"
            />
          </label>
          <p className="pending-note" role="status">
            Payment remains pending until the business verifies this reference. Entering a reference does not mark the order as paid.
          </p>
        </div>
      ) : null}
    </Fragment>
  )

  return (
    <PageFrame className="checkout-page">
      <PageHeading
        eyebrow="Guest Checkout · No Sign-In Required"
        title="Complete Your Order"
        text="Enter your contact and delivery details below. All prices, stock, delivery, and taxes are verified by the backend."
      />

      <div className="checkout-stepper" aria-label="Checkout progress">
        {[
          [1, '1. Customer Info'],
          [2, '2. Delivery Address'],
          [3, '3. Delivery Method'],
          [4, '4. Payment Method'],
          [5, '5. Review & Place Order'],
        ].map(([num, label]) => (
          <button
            key={num}
            type="button"
            className={`step-pill ${step === num ? 'active' : step > Number(num) ? 'done' : ''}`}
            onClick={() => setStep(num as 1 | 2 | 3 | 4 | 5)}
          >
            {label}
          </button>
        ))}
      </div>

      {error ? <div className="alert-banner" role="alert">{error}</div> : null}

      <div className="checkout-layout">
        <div className="checkout-main-col">
          {/* STEP 1: CUSTOMER INFORMATION */}
          <section className={`checkout-step-card ${step === 1 ? 'expanded' : ''}`}>
            <header className="step-head" onClick={() => setStep(1)}>
              <div>
                <p className="eyebrow">Section A</p>
                <h2>Customer Information</h2>
                {step !== 1 && fullName ? (
                  <small className="pending-note">{fullName} · {email} · {phone}</small>
                ) : null}
              </div>
              <span className="step-toggle">{step === 1 ? 'Active' : 'Edit'}</span>
            </header>
            {step === 1 ? (
              <form className="step-body" onSubmit={handleStep1Continue}>
                <div className="address-form-grid">
                  <label className="wide">
                    Full Name
                    <input required value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Enter your full name" />
                  </label>
                  <label>
                    Email Address
                    <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" />
                  </label>
                  <label>
                    Indian Mobile Number (10 digits)
                    <input type="tel" required value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="e.g. 9876543210" />
                  </label>
                </div>
                <p className="pending-note" style={{ marginTop: 10 }}>Used only for order confirmation and delivery coordination. No account or password is created.</p>
                <div className="step-actions">
                  <button type="submit" className="primary-action">Continue to Delivery Address</button>
                </div>
              </form>
            ) : null}
          </section>

          {/* STEP 2: DELIVERY ADDRESS */}
          <section className={`checkout-step-card ${step === 2 ? 'expanded' : ''}`}>
            <header className="step-head" onClick={() => setStep(2)}>
              <div>
                <p className="eyebrow">Section B</p>
                <h2>Delivery Address</h2>
                {step !== 2 && city && pinCode ? (
                  <small className="pending-note">{houseBuilding}, {street}, {city}{district ? `, ${district}` : ''} — {pinCode}</small>
                ) : null}
              </div>
              <span className="step-toggle">{step === 2 ? 'Active' : 'Edit'}</span>
            </header>
            {step === 2 ? (
              <form className="step-body" onSubmit={handleStep2Continue}>
                <div className="address-form-grid">
                  <label>House / Building / Plot<input required value={houseBuilding} onChange={(e) => setHouseBuilding(e.target.value)} placeholder="Door no., building or site name" /></label>
                  <label>Street / Road<input required value={street} onChange={(e) => setStreet(e.target.value)} placeholder="Street or main road" /></label>
                  <label>Area / Locality<input value={area} onChange={(e) => setArea(e.target.value)} placeholder="Locality or landmark" /></label>
                  <label>City / Town<input required value={city} onChange={(e) => setCity(e.target.value)} placeholder="e.g. Kalligudi" /></label>
                  <label>District<input value={district} onChange={(e) => setDistrict(e.target.value)} placeholder="e.g. Madurai" /></label>
                  <label>State<input required value={stateName} onChange={(e) => setStateName(e.target.value)} /></label>
                  <label>PIN Code (6-digit)<input required maxLength={6} value={pinCode} onChange={(e) => setPinCode(e.target.value)} placeholder="e.g. 625701" /></label>
                  <label className="wide">Delivery Instructions (Optional)<input value={deliveryInstructions} onChange={(e) => setDeliveryInstructions(e.target.value)} placeholder="Truck access, gate timings, unloading contact" /></label>
                </div>
                <div className="step-actions">
                  <button type="submit" className="primary-action">Continue to Delivery Method</button>
                </div>
              </form>
            ) : null}
          </section>

          {/* STEP 3: DELIVERY METHOD */}
          <section className={`checkout-step-card ${step === 3 ? 'expanded' : ''}`}>
            <header className="step-head" onClick={() => setStep(3)}>
              <div>
                <p className="eyebrow">Section C</p>
                <h2>Delivery Method</h2>
                {step !== 3 && chosenDelivery ? <small className="pending-note">{chosenDelivery.label}</small> : null}
              </div>
              <span className="step-toggle">{step === 3 ? 'Active' : 'Edit'}</span>
            </header>
            {step === 3 ? (
              <div className="step-body">
                <div className="radio-card-list">
                  {deliveryOptions.map((opt) => (
                    <label key={opt.id} className={`radio-card ${deliveryMethod === opt.id ? 'selected' : ''} ${!opt.eligible ? 'disabled' : ''}`}>
                      <input
                        type="radio"
                        name="delivery_method"
                        disabled={!opt.eligible}
                        checked={deliveryMethod === opt.id}
                        onChange={() => setDeliveryMethod(opt.id)}
                      />
                      <div style={{ flex: 1 }}>
                        <div className="radio-title-row">
                          <strong>{opt.label}</strong>
                          <span>{opt.charge_confirmed ? (opt.charge === 0 ? 'FREE' : `₹${opt.charge.toLocaleString('en-IN')}`) : 'Confirm with shop'}</span>
                        </div>
                        <p className="pending-note">{opt.description}</p>
                      </div>
                    </label>
                  ))}
                </div>
                <div className="step-actions">
                  <button type="button" className="primary-action" onClick={() => setStep(4)}>Continue to Payment Method</button>
                </div>
              </div>
            ) : null}
          </section>

          {/* STEP 4: PAYMENT METHOD */}
          <section className={`checkout-step-card ${step === 4 ? 'expanded' : ''}`}>
            <header className="step-head" onClick={() => setStep(4)}>
              <div>
                <p className="eyebrow">Section D</p>
                <h2>Payment Method</h2>
                {step !== 4 && chosenPayment ? <small className="pending-note">{chosenPayment.label}</small> : null}
              </div>
              <span className="step-toggle">{step === 4 ? 'Active' : 'Edit'}</span>
            </header>
            {step === 4 ? (
              <div className="step-body">
                <div className="payment-groups">
                  <div className="payment-group-block">
                    <p className="eyebrow">Online Payment (Razorpay Gateway)</p>
                    <div className="radio-card-list">
                      {onlineOptions.map(renderPaymentCard)}
                    </div>
                  </div>
                  <div className="payment-group-block">
                    <p className="eyebrow">Offline Payment</p>
                    <div className="radio-card-list">
                      {offlineOptions.map(renderPaymentCard)}
                    </div>
                  </div>
                </div>
                {!paymentOptions.some((p) => p.eligible) ? (
                  <p className="error-text" style={{ marginTop: 12 }}>
                    No eligible payment option is currently enabled. Ask the business to configure an available payment method.
                  </p>
                ) : null}
                {error ? <p className="error-text" role="alert">{error}</p> : null}
                <div className="step-actions">
                  <button
                    type="button"
                    className="primary-action"
                    disabled={!chosenPayment || !chosenPayment.eligible}
                    onClick={handlePaymentStepContinue}
                  >
                    Review Order
                  </button>
                </div>
              </div>
            ) : null}
          </section>

          {/* STEP 5: ORDER REVIEW & PLACE ORDER */}
          <section className={`checkout-step-card ${step === 5 ? 'expanded' : ''}`}>
            <header className="step-head" onClick={() => setStep(5)}>
              <div>
                <p className="eyebrow">Section E</p>
                <h2>Order Review & Place Order</h2>
              </div>
              <span className="step-toggle">{step === 5 ? 'Active' : 'Open'}</span>
            </header>
            {step === 5 ? (
              <div className="step-body">
                <div className="review-grid">
                  <div>
                    <div className="review-head-row">
                      <p className="eyebrow">Customer Details</p>
                      <button type="button" className="text-link-btn" onClick={() => setStep(1)}>Edit</button>
                    </div>
                    <p><strong>{fullName || 'Missing'}</strong><br />{email || 'Missing'}<br />{phone || 'Missing'}</p>
                  </div>
                  <div>
                    <div className="review-head-row">
                      <p className="eyebrow">Delivery Address</p>
                      <button type="button" className="text-link-btn" onClick={() => setStep(2)}>Edit</button>
                    </div>
                    {deliveryMethod === 'store_pickup' && !houseBuilding ? (
                      <p>Store Pickup — 121/2A, Unnipatti Main Road, Kalligudi.</p>
                    ) : (
                      <p>{houseBuilding}, {street}{area ? `, ${area}` : ''}<br />{city}{district ? `, ${district}` : ''}, {stateName} — {pinCode}</p>
                    )}
                  </div>
                </div>

                <div className="review-grid" style={{ marginTop: 14 }}>
                  <div>
                    <div className="review-head-row">
                      <p className="eyebrow">Delivery Method</p>
                      <button type="button" className="text-link-btn" onClick={() => setStep(3)}>Edit</button>
                    </div>
                    <p><strong>{chosenDelivery?.label || deliveryMethod}</strong></p>
                  </div>
                  <div>
                    <div className="review-head-row">
                      <p className="eyebrow">Selected Payment</p>
                      <button type="button" className="text-link-btn" onClick={() => setStep(4)}>Edit</button>
                    </div>
                    <p><strong>{chosenPayment?.label || 'Not selected'}</strong></p>
                    {paymentMethod === 'manual_upi' ? (
                      <p className="pending-note">UTR submitted: <strong>{utrReference.trim()}</strong> · Awaiting business verification</p>
                    ) : null}
                  </div>
                </div>

                <div style={{ marginTop: 16 }}>
                  <p className="eyebrow">Ordered Items</p>
                  <div className="checkout-items-list">
                    {(preview?.items ?? []).map((item, idx) => (
                      <div key={`${item.product_id}-${idx}`} className="checkout-line">
                        <div>
                          <strong>{item.product_name}</strong>
                          <div className="pending-note">
                            Qty: {item.quantity} × ₹{Number(item.unit_price).toLocaleString('en-IN')}
                            {Object.keys(item.selected_options || {}).length > 0
                              ? ` · ${Object.entries(item.selected_options).map(([k, v]) => `${k}: ${v}`).join(', ')}`
                              : ''}
                          </div>
                        </div>
                        <strong>₹{Number(item.total_price).toLocaleString('en-IN')}</strong>
                      </div>
                    ))}
                  </div>
                </div>

                <label className="stacked-label" style={{ marginTop: 14 }}>
                  Order Notes / Sheet Cut Instructions (Optional)
                  <textarea rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Any unloading or delivery note" />
                </label>

                <div className="step-actions">
                  <button
                    type="button"
                    className="primary-action full-width"
                    disabled={placing || !chosenPayment?.eligible}
                    onClick={handlePlaceOrder}
                  >
                    {placing
                      ? 'Placing Secure Order...'
                      : paymentMethod === 'manual_upi'
                        ? `Submit Reference & Place Order (₹${Number(preview?.totals.total_amount ?? cart.estimated_total).toLocaleString('en-IN')})`
                        : paymentMethod === 'cod' || paymentMethod === 'pay_at_shop'
                        ? `Place Order (${chosenPayment?.label} · ₹${Number(preview?.totals.total_amount ?? cart.estimated_total).toLocaleString('en-IN')})`
                        : `Pay & Place Order (${chosenPayment?.label} · ₹${Number(preview?.totals.total_amount ?? cart.estimated_total).toLocaleString('en-IN')})`}
                  </button>
                </div>
              </div>
            ) : null}
          </section>
        </div>

        <aside className="cart-summary-card">
          <p className="eyebrow">Authoritative Breakdown</p>
          <h2>Order Summary</h2>
          {loadingPreview && !preview ? (
            <p className="pending-note">Verifying prices and stock...</p>
          ) : (
            <dl className="summary-rows">
              <div><dt>Subtotal ({preview?.items.length ?? cart.items.length} item(s))</dt><dd>₹{Number(preview?.totals.subtotal ?? cart.subtotal).toLocaleString('en-IN')}</dd></div>
              {preview?.totals.discount_amount ? (
                <div><dt>Store Discount</dt><dd>-₹{Number(preview.totals.discount_amount).toLocaleString('en-IN')}</dd></div>
              ) : null}
              <div>
                <dt>Delivery Charge</dt>
                <dd>{preview ? (preview.totals.delivery_charge_confirmed ? `₹${Number(preview.totals.delivery_charge).toLocaleString('en-IN')}` : 'Confirmed by shop') : 'Calculated at step 3'}</dd>
              </div>
              <div>
                <dt>{preview?.totals.tax_enabled ? `${preview.totals.tax_label} (${preview.totals.tax_rate_percent}%)` : (cart.tax_enabled ? `${cart.tax_label} (${cart.tax_rate_percent}%)` : 'Tax')}</dt>
                <dd>{preview?.totals.tax_enabled ? `₹${Number(preview.totals.tax_amount).toLocaleString('en-IN')}` : (cart.tax_enabled ? `₹${Number(cart.tax_amount).toLocaleString('en-IN')}` : 'Not configured')}</dd>
              </div>
              <div>
                <dt>Payment Method</dt>
                <dd>{chosenPayment ? chosenPayment.label : 'Select in Step 4'}</dd>
              </div>
              <div className="summary-total">
                <dt>Total Payable</dt>
                <dd>₹{Number(preview?.totals.total_amount ?? cart.estimated_total).toLocaleString('en-IN')}</dd>
              </div>
            </dl>
          )}
          <NavLink className="secondary-action dark-outline full-width" to="/cart">Back to Cart</NavLink>
        </aside>
      </div>
    </PageFrame>
  )
}
