import { useEffect, useRef, useState, type ChangeEvent, type FormEvent, type ReactNode } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import AdminShell from '../components/AdminShell'
import { adminApi, changeAdminPassword, resolveAssetUrl, verifyAdminSession, type ApiError } from '../services/api'

const ORDER_STATUS_OPTIONS = [
  ['pending_confirmation', 'Pending Confirmation'],
  ['confirmed', 'Confirmed'],
  ['processing', 'Processing'],
  ['ready_for_dispatch', 'Ready for Dispatch'],
  ['shipped', 'Shipped'],
  ['out_for_delivery', 'Out for Delivery'],
  ['delivered', 'Delivered'],
  ['cancelled', 'Cancelled'],
] as const

const ORDER_STATUS_LABELS: Record<string, string> = {
  pending: 'Pending Confirmation',
  pending_confirmation: 'Pending Confirmation',
  confirmed: 'Confirmed',
  processing: 'Processing',
  ready_for_dispatch: 'Ready for Dispatch',
  shipped: 'Shipped',
  out_for_delivery: 'Out for Delivery',
  delivered: 'Delivered',
  completed: 'Delivered',
  cancelled: 'Cancelled',
}

function EmptyState({ title, text }: { title: string; text: string }) {
  return (
    <section className="empty-state">
      <p className="eyebrow">Database state</p>
      <h2>{title}</h2>
      <p>{text}</p>
    </section>
  )
}

function Modal({ open, title, onClose, children }: { open: boolean; title: string; onClose: () => void; children: ReactNode }) {
  if (!open) return null
  return (
    <div className="modal-backdrop" role="presentation" onMouseDown={onClose}>
      <section className="modal-panel" role="dialog" aria-modal="true" onMouseDown={(event) => event.stopPropagation()}>
        <header><div><p className="eyebrow">Verified management action</p><h2>{title}</h2></div><button type="button" onClick={onClose}>×</button></header>
        {children}
      </section>
    </div>
  )
}

function Toast({ message }: { message: string }) {
  return message ? <div className="toast" role="status">{message}</div> : null
}

function useApi<T>(loader: () => Promise<T>) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [reloadIndex, setReloadIndex] = useState(0)
  const loaderRef = useRef(loader)
  useEffect(() => {
    loaderRef.current = loader
  }, [loader])
  const reload = () => {
    setLoading(true)
    setError('')
    setReloadIndex((current) => current + 1)
  }
  useEffect(() => {
    let active = true
    loaderRef.current()
      .then((result) => { if (active) setData(result) })
      .catch((issue) => { if (active) setError(issue instanceof Error ? issue.message : 'Request failed') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [reloadIndex])
  return { data, error, loading, reload }
}

type DashboardData = {
  products: number
  low_stock_products?: number
  customers: number
  quotations: number
  pending_quotations: number
  orders: number
  total_orders?: number
  pending_orders?: number
  confirmed_orders?: number
  revenue_paid?: number
  pending_payments?: number
  recent_orders?: Array<{
    id: string
    order_number: string
    customer_name: string
    total_amount: number
    status: string
    status_label?: string
    payment_status: string
    payment_method?: string | null
    created_at: string
  }>
  source: string
}

export function DashboardPage() {
  const dashboard = useApi<DashboardData>(() => adminApi.dashboard())
  const d = dashboard.data
  const cards = [
    ['Total Orders', String(d?.total_orders ?? d?.orders ?? 0), 'All recorded orders'],
    ['Pending Orders', String(d?.pending_orders ?? 0), 'Awaiting confirmation'],
    ['Confirmed Orders', String(d?.confirmed_orders ?? 0), 'Confirmed for fulfilment'],
    ['Verified Revenue', `₹${Number(d?.revenue_paid ?? 0).toLocaleString('en-IN')}`, 'Paid / collected orders only'],
    ['Pending Payments', `₹${Number(d?.pending_payments ?? 0).toLocaleString('en-IN')}`, 'Unpaid active orders'],
    ['Total Products', String(d?.products ?? 0), 'Catalogue items'],
    ['Low-Stock Alerts', String(d?.low_stock_products ?? 0), 'At or below threshold'],
    ['Pending Quotations', String(d?.pending_quotations ?? 0), 'Awaiting quotation review'],
  ]
  return (
    <AdminShell title="Business overview" eyebrow="OMKARA STEEL ROOFING">
      {dashboard.loading ? <EmptyState title="Loading verified metrics" text="The dashboard is reading real database totals." /> : dashboard.error ? (
        <EmptyState title="Database unavailable" text={dashboard.error} />
      ) : (
        <>
          <div className="summary-grid">
            {cards.map(([label, value, sub]) => (
              <article className="summary-card" key={label}>
                <p>{label}</p>
                <strong>{value}</strong>
                <small>{d?.source === 'database' ? sub : 'Pending database integration'}</small>
              </article>
            ))}
          </div>
          <div className="dashboard-grid">
            <section className="dashboard-panel">
              <header><p className="eyebrow">Fulfilment</p><h2>Recent orders</h2></header>
              {!d?.recent_orders || d.recent_orders.length === 0 ? (
                <EmptyState title="No orders yet" text="Confirmed and pending customer orders will appear here." />
              ) : (
                <div className="table-shell">
                  <table>
                    <thead><tr><th>Order</th><th>Customer</th><th>Total</th><th>Status</th><th>Payment</th></tr></thead>
                    <tbody>
                      {d.recent_orders.map((order) => (
                        <tr key={order.id}>
                          <td><Link to={`/admin/orders?inspect=${encodeURIComponent(order.id)}`}><strong>{order.order_number}</strong></Link></td>
                          <td>{order.customer_name}</td>
                          <td>₹{Number(order.total_amount).toLocaleString('en-IN')}</td>
                          <td><span className="status-chip">{order.status_label || ORDER_STATUS_LABELS[order.status] || order.status}</span></td>
                          <td>{order.payment_status}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
            <section className="dashboard-panel">
              <header><p className="eyebrow">Quick actions</p><h2>Management</h2></header>
              <div className="quick-actions">
                <Link to="/admin/products">Manage products <span>→</span></Link>
                <Link to="/admin/orders">Manage orders <span>→</span></Link>
                <Link to="/admin/payments">Payment records <span>→</span></Link>
                <Link to="/admin/inventory">Check inventory <span>→</span></Link>
                <Link to="/admin/quotations">Review quotations <span>→</span></Link>
                <Link to="/admin/settings">Business settings <span>→</span></Link>
              </div>
            </section>
          </div>
        </>
      )}
      <OwnerSchemaDiagnostic />
    </AdminShell>
  )
}

function OwnerSchemaDiagnostic() {
  const [isOwner, setIsOwner] = useState(false)
  const [checkingOwner, setCheckingOwner] = useState(true)
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState<Awaited<ReturnType<typeof adminApi.schemaDiagnostic>> | null>(null)
  const [error, setError] = useState<ApiError | null>(null)

  useEffect(() => {
    let active = true
    verifyAdminSession()
      .then((session) => {
        if (active) setIsOwner(session.profile?.role === 'owner')
      })
      .catch(() => {
        if (active) setIsOwner(false)
      })
      .finally(() => {
        if (active) setCheckingOwner(false)
      })
    return () => { active = false }
  }, [])

  if (checkingOwner || !isOwner) return null

  const runDiagnostic = async () => {
    setLoading(true)
    setResult(null)
    setError(null)
    try {
      setResult(await adminApi.schemaDiagnostic())
    } catch (issue) {
      const apiIssue: ApiError = issue instanceof Error ? issue : new Error('Diagnostic request failed.')
      setError(apiIssue)
    } finally {
      setLoading(false)
    }
  }

  const errorMessage = error?.status === 401
    ? 'Authentication failed or the session expired. Sign in again, then retry.'
    : error?.status === 403
      ? 'Access denied. This diagnostic action is available to the owner account only.'
      : error?.status === 404
        ? 'The diagnostic endpoint was not found. Confirm the backend deployment is current.'
        : error?.status === 500
          ? 'The backend encountered an internal error while inspecting schema.'
          : error
            ? 'The diagnostic request failed.'
            : ''

  return (
    <section className="dashboard-panel" style={{ marginTop: 16 }}>
      <header>
        <div>
          <p className="eyebrow">Temporary owner diagnostic</p>
          <h2>Production schema check</h2>
        </div>
        <button className="secondary-button" type="button" onClick={runDiagnostic} disabled={loading}>
          {loading ? 'Checking schema…' : 'Run schema diagnostic'}
        </button>
      </header>
      <div style={{ padding: 20 }} aria-live="polite">
        {error ? (
          <>
            <p className="form-error" role="alert">
              {error.status ? `HTTP ${error.status}: ` : ''}{errorMessage}
            </p>
            <pre style={{ whiteSpace: 'pre-wrap', overflowX: 'auto', maxHeight: 420, background: '#171717', color: '#f6f2e9', padding: 16 }}>
              {JSON.stringify(error.responseBody ?? { detail: error.message }, null, 2)}
            </pre>
          </>
        ) : result ? (
          <pre style={{ whiteSpace: 'pre-wrap', overflowX: 'auto', maxHeight: 520, background: '#171717', color: '#f6f2e9', padding: 16 }}>
            {JSON.stringify(result, null, 2)}
          </pre>
        ) : (
          <p>Run this read-only check for the catalog, orders, enquiries, and checkout schema. Apply only migrations reported missing after reviewing the live database state.</p>
        )}
      </div>
    </section>
  )
}

type Category = { id: string; name: string; slug: string; description?: string; image_url?: string; display_order?: number; is_active: boolean }

const ALLOWED_CATEGORY_IMAGE_TYPES = new Set(['image/jpeg', 'image/jpg', 'image/png', 'image/webp'])
const MAX_CATEGORY_IMAGE_BYTES = 5 * 1024 * 1024

export function CategoriesPage() {
  const categories = useApi<Category[]>(() => adminApi.categories())
  const [modal, setModal] = useState(false)
  const [editing, setEditing] = useState<Category | null>(null)
  const [categoryImageUrl, setCategoryImageUrl] = useState('')
  const [uploadingImage, setUploadingImage] = useState(false)
  const [uploadError, setUploadError] = useState('')
  const [previewFailed, setPreviewFailed] = useState(false)
  const [toast, setToast] = useState('')
  const categoryFileInputRef = useRef<HTMLInputElement | null>(null)

  const openAdd = () => {
    setEditing(null)
    setCategoryImageUrl('')
    setUploadError('')
    setPreviewFailed(false)
    setModal(true)
  }
  const openEdit = (category: Category) => {
    setEditing(category)
    setCategoryImageUrl(category.image_url ?? '')
    setUploadError('')
    setPreviewFailed(false)
    setModal(true)
  }
  const closeModal = () => {
    if (uploadingImage) return
    setModal(false)
    setUploadError('')
  }
  const handleCategoryImageUpload = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    setUploadError('')
    if (!ALLOWED_CATEGORY_IMAGE_TYPES.has((file.type || '').toLowerCase())) {
      setUploadError('Only JPEG, PNG, and WebP images are supported.')
      return
    }
    if (file.size === 0) {
      setUploadError('Uploaded file is empty.')
      return
    }
    if (file.size > MAX_CATEGORY_IMAGE_BYTES) {
      setUploadError('Image size must not exceed 5 MB.')
      return
    }
    setUploadingImage(true)
    try {
      const result = await adminApi.uploadCategoryImage(file)
      setCategoryImageUrl(result.url)
      setPreviewFailed(false)
      setToast(`Category image uploaded (${result.storage_mode === 'supabase_storage' ? 'Supabase Storage' : 'Backend Storage'}).`)
    } catch (issue) {
      const message = issue instanceof Error ? issue.message : 'Category image upload failed.'
      setUploadError(message)
      setToast(message)
    } finally {
      setUploadingImage(false)
    }
  }
  const removeCategoryImage = () => {
    setCategoryImageUrl('')
    setUploadError('')
    setPreviewFailed(false)
  }
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (uploadingImage) return
    const form = new FormData(event.currentTarget)
    const trimmedImageUrl = categoryImageUrl.trim()
    const payload = {
      name: String(form.get('name')),
      slug: String(form.get('slug')),
      description: String(form.get('description') || '') || null,
      image_url: trimmedImageUrl || null,
      display_order: Number(form.get('display_order') || 0),
      is_active: form.get('is_active') === 'on',
    }
    try {
      if (editing) await adminApi.updateCategory(editing.id, payload)
      else await adminApi.createCategory(payload)
      setModal(false)
      setToast(editing ? 'Category updated.' : 'Category created.')
      categories.reload()
    } catch (issue) {
      setToast(issue instanceof Error ? issue.message : 'Category action failed.')
    }
  }
  return (
    <AdminShell title="Category management" eyebrow="Catalogue structure" action={<button className="copper-button" type="button" onClick={openAdd}>+ Add category</button>}>
      {categories.loading ? <EmptyState title="Loading categories" text="Reading verified category records." /> : categories.error ? <EmptyState title="Categories unavailable" text={categories.error} /> : categories.data?.length === 0 ? (
        <EmptyState title="No categories configured" text="No verified category records are published." />
      ) : (
        <div className="table-shell">
          <table>
            <thead><tr><th>Order</th><th>Image</th><th>Name</th><th>Slug</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>
              {categories.data?.map((category) => (
                <tr key={category.id}>
                  <td>{category.display_order ?? 0}</td>
                  <td>
                    {category.image_url ? (
                      <img
                        src={resolveAssetUrl(category.image_url)}
                        alt={category.name}
                        style={{ width: 44, height: 34, objectFit: 'cover', border: '1px solid #ded8cd', display: 'block' }}
                        onError={(e) => { e.currentTarget.style.display = 'none' }}
                      />
                    ) : (
                      <span className="pending-note">—</span>
                    )}
                  </td>
                  <td><strong>{category.name}</strong></td>
                  <td>{category.slug}</td>
                  <td><span className="status-chip">{category.is_active ? 'Active' : 'Inactive'}</span></td>
                  <td>
                    <div className="row-actions">
                      <button type="button" onClick={() => openEdit(category)}>Edit</button>
                      <button type="button" onClick={async () => {
                        if (!confirm(`Delete ${category.name}?`)) return
                        try {
                          await adminApi.deleteCategory(category.id)
                          categories.reload()
                          setToast('Category deleted.')
                        } catch (issue) {
                          setToast(issue instanceof Error ? issue.message : 'Delete failed.')
                        }
                      }}>Delete</button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Modal open={modal} title={editing ? 'Edit category' : 'Add category'} onClose={closeModal}>
        <form className="admin-form" onSubmit={submit}>
          <label>Category name<input name="name" required defaultValue={editing?.name ?? ''} /></label>
          <label>Slug<input name="slug" required defaultValue={editing?.slug ?? ''} /></label>
          <label>Display order<input name="display_order" type="number" defaultValue={editing?.display_order ?? 0} /></label>
          <label>
            Image URL (optional)
            <input
              name="image_url"
              value={categoryImageUrl}
              onChange={(event) => {
                setCategoryImageUrl(event.target.value)
                setPreviewFailed(false)
              }}
              placeholder="Upload below or paste image URL"
              disabled={uploadingImage}
            />
          </label>
          <div className="wide">
            <label style={{ display: 'block', marginBottom: 6 }}>
              Upload Category Image (JPEG / PNG / WebP, max 5 MB)
              <input
                ref={categoryFileInputRef}
                type="file"
                accept="image/jpeg,image/png,image/webp"
                onChange={handleCategoryImageUpload}
                disabled={uploadingImage}
              />
            </label>
            {uploadingImage ? <p className="pending-note" role="status">Uploading category image...</p> : null}
            {uploadError ? <p className="error-text" role="alert">{uploadError}</p> : null}
            {categoryImageUrl.trim() ? (
              <div style={{ marginTop: 10 }}>
                <div className="image-preview">
                  {previewFailed ? (
                    <p className="pending-note" style={{ padding: 16 }}>Preview unavailable for this image URL.</p>
                  ) : (
                    <img
                      src={resolveAssetUrl(categoryImageUrl.trim())}
                      alt="Category preview"
                      onError={() => setPreviewFailed(true)}
                    />
                  )}
                </div>
                <div className="row-actions" style={{ marginTop: 8 }}>
                  <button
                    type="button"
                    disabled={uploadingImage}
                    onClick={() => categoryFileInputRef.current?.click()}
                  >
                    Replace image
                  </button>
                  <button
                    type="button"
                    disabled={uploadingImage}
                    onClick={removeCategoryImage}
                  >
                    Remove image
                  </button>
                </div>
              </div>
            ) : null}
          </div>
          <label className="wide">Description<textarea name="description" rows={4} defaultValue={editing?.description ?? ''} /></label>
          <label className="wide toggle-row"><span><strong>Active</strong><small>Allow public catalogue visibility</small></span><input name="is_active" type="checkbox" defaultChecked={editing?.is_active ?? true} /></label>
          <div className="form-actions wide"><button className="secondary-button" type="button" onClick={closeModal} disabled={uploadingImage}>Cancel</button><button className="copper-button" type="submit" disabled={uploadingImage}>{uploadingImage ? 'Uploading...' : 'Save category'}</button></div>
        </form>
      </Modal>
      <Toast message={toast} />
    </AdminShell>
  )
}

type Product = {
  id: string
  product_name: string
  slug: string
  sku?: string
  unit?: string
  category_id?: string
  category_name?: string
  brand?: string
  thickness?: number
  length?: number
  width?: number
  colour?: string
  price?: number
  description?: string
  image_url?: string
  stock_quantity: number
  low_stock_threshold?: number
  is_available: boolean
  is_purchasable?: boolean
  is_active: boolean
  variants?: { colours?: string[]; thicknesses?: string[]; lengths?: string[] }
}

type ProductImage = {
  id: string
  product_id: string
  image_url: string
  alt_text?: string
  sort_order: number
  is_primary: boolean
}

function parseCsvList(raw: FormDataEntryValue | null): string[] {
  return String(raw ?? '')
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean)
}

export function ProductsPage() {
  const products = useApi<Product[]>(() => adminApi.products())
  const categories = useApi<Category[]>(() => adminApi.categories())
  const [search, setSearch] = useState('')
  const [modal, setModal] = useState(false)
  const [editing, setEditing] = useState<Product | null>(null)
  const [uploadedImageUrl, setUploadedImageUrl] = useState('')
  const [uploading, setUploading] = useState(false)
  const [galleryProduct, setGalleryProduct] = useState<Product | null>(null)
  const [galleryImages, setGalleryImages] = useState<ProductImage[]>([])
  const [galleryLoading, setGalleryLoading] = useState(false)
  const [toast, setToast] = useState('')

  const visible = products.data?.filter((product) =>
    `${product.product_name} ${product.brand ?? ''} ${product.sku ?? ''}`.toLowerCase().includes(search.toLowerCase()),
  ) ?? []

  const openAdd = () => {
    setEditing(null)
    setUploadedImageUrl('')
    setModal(true)
  }
  const openEdit = (product: Product) => {
    setEditing(product)
    setUploadedImageUrl(product.image_url ?? '')
    setModal(true)
  }

  const openGallery = async (product: Product) => {
    setGalleryProduct(product)
    setGalleryLoading(true)
    try {
      const imgs = await adminApi.productImages(product.id)
      setGalleryImages(imgs)
    } catch (issue) {
      setToast(issue instanceof Error ? issue.message : 'Could not load product gallery.')
    } finally {
      setGalleryLoading(false)
    }
  }

  const handlePrimaryImageUpload = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    if (!file) return
    setUploading(true)
    try {
      const result = await adminApi.uploadImage(file)
      setUploadedImageUrl(result.url)
      setToast(`Image uploaded (${result.storage_mode === 'supabase_storage' ? 'Supabase Storage' : 'Backend Storage'}).`)
    } catch (issue) {
      setToast(issue instanceof Error ? issue.message : 'Image upload failed.')
    } finally {
      setUploading(false)
    }
  }

  const handleGalleryUpload = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    if (!file || !galleryProduct) return
    setUploading(true)
    try {
      const uploaded = await adminApi.uploadImage(file)
      await adminApi.addProductImage(galleryProduct.id, {
        image_url: uploaded.url,
        alt_text: galleryProduct.product_name,
        is_primary: galleryImages.length === 0,
      })
      const imgs = await adminApi.productImages(galleryProduct.id)
      setGalleryImages(imgs)
      products.reload()
      setToast('Gallery image added.')
    } catch (issue) {
      setToast(issue instanceof Error ? issue.message : 'Gallery upload failed.')
    } finally {
      setUploading(false)
    }
  }

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const variants: Record<string, string[]> = {}
    const colours = parseCsvList(form.get('variant_colours'))
    const thicknesses = parseCsvList(form.get('variant_thicknesses'))
    const lengths = parseCsvList(form.get('variant_lengths'))
    if (colours.length > 0) variants.colours = colours
    if (thicknesses.length > 0) variants.thicknesses = thicknesses
    if (lengths.length > 0) variants.lengths = lengths

    const payload = {
      category_id: String(form.get('category_id') || '') || null,
      product_name: String(form.get('product_name')),
      slug: String(form.get('slug')),
      sku: String(form.get('sku') || '') || null,
      unit: String(form.get('unit') || 'sheet'),
      brand: String(form.get('brand') || '') || null,
      thickness: form.get('thickness') ? Number(form.get('thickness')) : null,
      length: form.get('length') ? Number(form.get('length')) : null,
      width: form.get('width') ? Number(form.get('width')) : null,
      colour: String(form.get('colour') || '') || null,
      price: form.get('price') ? Number(form.get('price')) : null,
      description: String(form.get('description') || '') || null,
      image_url: uploadedImageUrl.trim() || String(form.get('image_url') || '').trim() || null,
      low_stock_threshold: Number(form.get('low_stock_threshold') || 10),
      is_available: form.get('is_available') === 'on',
      is_purchasable: form.get('is_purchasable') === 'on',
      is_active: form.get('is_active') === 'on',
      variants,
    }
    try {
      if (editing) await adminApi.updateProduct(editing.id, payload)
      else await adminApi.createProduct(payload)
      setModal(false)
      setToast(editing ? 'Product updated.' : 'Product created.')
      products.reload()
    } catch (issue) {
      setToast(issue instanceof Error ? issue.message : 'Product action failed.')
    }
  }

  return (
    <AdminShell title="Product management" eyebrow="Catalogue" action={<button className="copper-button" type="button" onClick={openAdd}>+ Add product</button>}>
      <div className="toolbar"><label className="search-wide">Search<input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search verified products, SKU or brand" /></label></div>
      {products.loading ? <EmptyState title="Loading products" text="Reading verified product records." /> : products.error ? <EmptyState title="Products unavailable" text={products.error} /> : visible.length === 0 ? (
        <EmptyState title="No products published" text="Create product records only after verified product information is available." />
      ) : (
        <div className="table-shell">
          <table>
            <thead><tr><th>Product</th><th>Category</th><th>Price</th><th>Stock</th><th>Checkout</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>
              {visible.map((product) => (
                <tr key={product.id}>
                  <td><strong>{product.product_name}</strong>{product.brand ? <div style={{ fontSize: 10 }}>{product.brand}</div> : null}</td>
                  <td>{product.category_name || 'Pending'}</td>
                  <td>{product.price != null ? `₹${Number(product.price).toLocaleString('en-IN')}` : 'Price on Request'}</td>
                  <td>{product.stock_quantity}</td>
                  <td><span className="status-chip">{product.is_purchasable ? 'Purchasable' : 'Enquiry Only'}</span></td>
                  <td><span className="status-chip">{product.is_available ? 'Available' : 'Unavailable'}</span></td>
                  <td>
                    <div className="row-actions">
                      <button type="button" onClick={() => openEdit(product)}>Edit</button>
                      <button type="button" onClick={() => openGallery(product)}>Gallery</button>
                      <button type="button" onClick={async () => {
                        if (!confirm(`Delete or deactivate ${product.product_name}?`)) return
                        try {
                          const res = await adminApi.deleteProduct(product.id)
                          products.reload()
                          setToast(res.status === 'deactivated' ? 'Product deactivated (has historical orders/movements).' : 'Product deleted.')
                        } catch (issue) {
                          setToast(issue instanceof Error ? issue.message : 'Delete failed.')
                        }
                      }}>Delete</button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Modal open={modal} title={editing ? 'Edit product' : 'Add product'} onClose={() => setModal(false)}>
        <form className="admin-form" onSubmit={submit}>
          <label>Product name<input name="product_name" required defaultValue={editing?.product_name ?? ''} /></label>
          <label>Slug<input name="slug" required defaultValue={editing?.slug ?? ''} /></label>
          <label>SKU<input name="sku" defaultValue={editing?.sku ?? ''} placeholder="e.g. OMK-CCS-045" /></label>
          <label>Unit<input name="unit" defaultValue={editing?.unit ?? 'sheet'} placeholder="sheet / piece / box / meter" /></label>
          <label>Category<select name="category_id" defaultValue={editing?.category_id ?? ''}><option value="">Pending</option>{categories.data?.map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}</select></label>
          <label>Brand<input name="brand" defaultValue={editing?.brand ?? ''} /></label>
          <label>Thickness (mm)<input name="thickness" type="number" step="0.01" defaultValue={editing?.thickness ?? ''} /></label>
          <label>Length (ft)<input name="length" type="number" step="0.01" defaultValue={editing?.length ?? ''} /></label>
          <label>Width (ft)<input name="width" type="number" step="0.01" defaultValue={editing?.width ?? ''} /></label>
          <label>Default Colour<input name="colour" defaultValue={editing?.colour ?? ''} /></label>
          <label>Price (₹)<input name="price" type="number" step="0.01" min="0" defaultValue={editing?.price ?? ''} placeholder="Leave blank for Price on Request" /></label>
          <label>Low-stock threshold<input name="low_stock_threshold" type="number" min="0" defaultValue={editing?.low_stock_threshold ?? 10} /></label>
          <label className="wide">Selectable Colours (comma-separated)<input name="variant_colours" defaultValue={(editing?.variants?.colours ?? []).join(', ')} placeholder="e.g. Royal Blue, Brick Red, Charcoal Grey" /></label>
          <label>Selectable Thicknesses (comma-separated)<input name="variant_thicknesses" defaultValue={(editing?.variants?.thicknesses ?? []).join(', ')} placeholder="e.g. 0.35 mm, 0.40 mm, 0.45 mm" /></label>
          <label>Selectable Lengths (comma-separated)<input name="variant_lengths" defaultValue={(editing?.variants?.lengths ?? []).join(', ')} placeholder="e.g. 8 ft, 10 ft, 12 ft" /></label>
          <label className="wide">Description<textarea name="description" rows={3} defaultValue={editing?.description ?? ''} /></label>
          <label className="wide">
            Primary Image URL
            <input name="image_url" value={uploadedImageUrl} onChange={(event) => setUploadedImageUrl(event.target.value)} placeholder="Upload below or paste verified image URL" />
          </label>
          <label className="wide">
            Upload Primary Product Photo (JPEG / PNG / WebP, max 5 MB)
            <input type="file" accept="image/jpeg,image/png,image/webp" onChange={handlePrimaryImageUpload} disabled={uploading} />
          </label>
          {uploadedImageUrl ? (
            <div className="image-preview wide"><img src={resolveAssetUrl(uploadedImageUrl)} alt="Product preview" /></div>
          ) : null}
          <p className="pending-note wide">Stock quantity ({editing?.stock_quantity ?? 0}) is managed solely through Inventory Management movements for audit safety.</p>
          <label className="wide toggle-row"><span><strong>Available</strong><small>Show product in public storefront</small></span><input name="is_available" type="checkbox" defaultChecked={editing?.is_available ?? false} /></label>
          <label className="wide toggle-row"><span><strong>Online Checkout (Purchasable)</strong><small>Allow Add to Cart and Checkout (requires verified price)</small></span><input name="is_purchasable" type="checkbox" defaultChecked={editing?.is_purchasable ?? false} /></label>
          <label className="wide toggle-row"><span><strong>Active</strong><small>Keep product active in the database</small></span><input name="is_active" type="checkbox" defaultChecked={editing?.is_active ?? true} /></label>
          <div className="form-actions wide"><button className="secondary-button" type="button" onClick={() => setModal(false)}>Cancel</button><button className="copper-button" type="submit" disabled={uploading}>Save product</button></div>
        </form>
      </Modal>

      <Modal open={Boolean(galleryProduct)} title={`Product Gallery — ${galleryProduct?.product_name ?? ''}`} onClose={() => setGalleryProduct(null)}>
        <div className="admin-form">
          <label className="wide">
            Upload New Gallery Photo
            <input type="file" accept="image/jpeg,image/png,image/webp" onChange={handleGalleryUpload} disabled={uploading} />
          </label>
          {galleryLoading ? (
            <p className="wide">Loading gallery images...</p>
          ) : galleryImages.length === 0 ? (
            <p className="wide pending-note">No gallery images added yet for this product.</p>
          ) : (
            <div className="wide" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(160px, 1fr))', gap: 12 }}>
              {galleryImages.map((img) => (
                <div key={img.id} style={{ border: '1px solid #ded8cd', padding: 8 }}>
                  <img src={resolveAssetUrl(img.image_url)} alt={img.alt_text || 'Product'} style={{ width: '100%', height: 110, objectFit: 'cover' }} />
                  <div className="row-actions" style={{ marginTop: 8 }}>
                    {!img.is_primary ? (
                      <button type="button" onClick={async () => {
                        if (!galleryProduct) return
                        await adminApi.setPrimaryProductImage(galleryProduct.id, img.id)
                        setGalleryImages(await adminApi.productImages(galleryProduct.id))
                        products.reload()
                        setToast('Primary image updated.')
                      }}>Set Primary</button>
                    ) : <span className="status-chip">Primary</span>}
                    <button type="button" onClick={async () => {
                      if (!galleryProduct) return
                      await adminApi.deleteProductImage(galleryProduct.id, img.id)
                      setGalleryImages(await adminApi.productImages(galleryProduct.id))
                      products.reload()
                      setToast('Image removed.')
                    }}>Remove</button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </Modal>
      <Toast message={toast} />
    </AdminShell>
  )
}

type Customer = { id: string; full_name: string; phone?: string; email?: string; address?: string; city?: string; created_at?: string }
type CustomerDetail = {
  customer: Customer
  addresses: Array<{ id: string; full_name: string; phone: string; house_building: string; street: string; area?: string; city: string; state: string; pin_code: string; is_default: boolean }>
  orders: Array<{ id: string; order_number: string; order_date: string; total_amount: number; status: string; status_label?: string; payment_status: string; payment_method?: string | null }>
}

export function CustomersPage() {
  const customers = useApi<Customer[]>(() => adminApi.customers())
  const [search, setSearch] = useState('')
  const [detail, setDetail] = useState<CustomerDetail | null>(null)
  const [toast, setToast] = useState('')
  const visible = customers.data?.filter((customer) =>
    `${customer.full_name} ${customer.phone ?? ''} ${customer.email ?? ''}`.toLowerCase().includes(search.toLowerCase()),
  ) ?? []
  return (
    <AdminShell title="Customer management" eyebrow="Customer directory">
      <div className="toolbar"><label className="search-wide">Search<input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search name, phone or email" /></label></div>
      {customers.loading ? <EmptyState title="Loading customers" text="Reading customer records." /> : customers.error ? <EmptyState title="Customers unavailable" text={customers.error} /> : visible.length === 0 ? <EmptyState title="No customer records" text="No verified customer records are available." /> : (
        <div className="table-shell">
          <table>
            <thead><tr><th>Name</th><th>Phone</th><th>Email</th><th>City</th><th>Actions</th></tr></thead>
            <tbody>
              {visible.map((customer) => (
                <tr key={customer.id}>
                  <td><strong>{customer.full_name}</strong></td>
                  <td>{customer.phone || 'Pending'}</td>
                  <td>{customer.email || 'Pending'}</td>
                  <td>{customer.city || 'Pending'}</td>
                  <td>
                    <div className="row-actions">
                      <button type="button" onClick={async () => {
                        try {
                          setDetail(await adminApi.customerDetail(customer.id))
                        } catch (issue) {
                          setToast(issue instanceof Error ? issue.message : 'Could not load customer details.')
                        }
                      }}>View Profile</button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Modal open={Boolean(detail)} title={detail?.customer.full_name ?? 'Customer details'} onClose={() => setDetail(null)}>
        {detail ? (
          <div style={{ padding: 24, display: 'grid', gap: 18 }}>
            <div>
              <p className="eyebrow">Contact</p>
              <p>Phone: {detail.customer.phone || 'Not provided'} · Email: {detail.customer.email || 'Not provided'}</p>
            </div>
            <div>
              <p className="eyebrow">Saved Addresses ({detail.addresses.length})</p>
              {detail.addresses.length === 0 ? <p className="pending-note">No saved delivery addresses.</p> : detail.addresses.map((a) => (
                <div key={a.id} style={{ border: '1px solid #ded8cd', padding: 10, marginTop: 8 }}>
                  <strong>{a.full_name}</strong> ({a.phone}) {a.is_default ? '· Default' : ''}
                  <div>{a.house_building}, {a.street}{a.area ? `, ${a.area}` : ''}, {a.city}, {a.state} - {a.pin_code}</div>
                </div>
              ))}
            </div>
            <div>
              <p className="eyebrow">Order History ({detail.orders.length})</p>
              {detail.orders.length === 0 ? <p className="pending-note">No orders placed yet.</p> : (
                <table>
                  <thead><tr><th>Order</th><th>Total</th><th>Status</th><th>Payment</th></tr></thead>
                  <tbody>
                    {detail.orders.map((o) => (
                      <tr key={o.id}><td><strong>{o.order_number}</strong></td><td>₹{Number(o.total_amount).toLocaleString('en-IN')}</td><td>{o.status_label || o.status}</td><td>{o.payment_status}</td></tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </div>
        ) : null}
      </Modal>
      <Toast message={toast} />
    </AdminShell>
  )
}

type InventoryData = {
  status: string
  detail?: string
  products: Array<{ id: string; product_name: string; slug: string; sku?: string; stock_quantity: number; low_stock_threshold?: number; is_available: boolean }>
  movements: Array<{ id: string; product_id: string; product_name?: string; movement_type: string; quantity: number; previous_quantity: number; new_quantity: number; reason?: string; created_at: string }>
}

export function InventoryPage() {
  const inventory = useApi<InventoryData>(() => adminApi.inventory())
  const [modal, setModal] = useState(false)
  const [toast, setToast] = useState('')
  const lowStock = inventory.data?.products.filter((p) => p.stock_quantity <= (p.low_stock_threshold ?? 10)) ?? []
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const payload = {
      product_id: String(form.get('product_id')),
      movement_type: String(form.get('movement_type')),
      quantity: Number(form.get('quantity')),
      reason: String(form.get('reason') || '') || null,
    }
    try {
      await adminApi.addInventoryMovement(payload)
      setModal(false)
      setToast('Inventory movement recorded.')
      inventory.reload()
    } catch (issue) {
      setToast(issue instanceof Error ? issue.message : 'Inventory update failed.')
    }
  }
  return (
    <AdminShell title="Inventory management" eyebrow="Stock operations" action={<button className="copper-button" type="button" onClick={() => setModal(true)}>Stock adjustment</button>}>
      {inventory.loading ? <EmptyState title="Loading inventory" text="Reading product stock and movement records." /> : inventory.error ? <EmptyState title="Inventory unavailable" text={inventory.error} /> : inventory.data?.status === 'pending' ? <EmptyState title="Inventory schema pending" text={inventory.data.detail ?? 'Migration 006 is not applied.'} /> : (
        <>
          {lowStock.length > 0 ? (
            <section className="dashboard-panel" style={{ marginBottom: 16 }}>
              <header><p className="eyebrow">Attention required</p><h2>Low-stock alerts ({lowStock.length})</h2></header>
              <div className="status-list">
                {lowStock.map((p) => (
                  <div key={p.id}><span>{p.product_name}</span><strong>{p.stock_quantity} remaining (threshold {p.low_stock_threshold ?? 10})</strong></div>
                ))}
              </div>
            </section>
          ) : null}
          {inventory.data?.products.length === 0 ? <EmptyState title="No inventory records" text="No verified stock records are available." /> : (
            <div className="table-shell">
              <table>
                <thead><tr><th>Product</th><th>SKU</th><th>Stock</th><th>Threshold</th><th>Availability</th></tr></thead>
                <tbody>
                  {inventory.data?.products.map((product) => (
                    <tr key={product.id}>
                      <td><strong>{product.product_name}</strong></td>
                      <td>{product.sku || '—'}</td>
                      <td>{product.stock_quantity}</td>
                      <td>{product.low_stock_threshold ?? 10}</td>
                      <td><span className="status-chip">{product.is_available ? 'Available' : 'Unavailable'}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <section className="dashboard-panel" style={{ marginTop: 16 }}>
            <header><p className="eyebrow">History</p><h2>Recent movements</h2></header>
            {inventory.data?.movements.length === 0 ? <EmptyState title="No movement history" text="No inventory movements have been recorded." /> : (
              <div className="table-shell">
                <table>
                  <thead><tr><th>Product</th><th>Type</th><th>Quantity</th><th>Before</th><th>After</th><th>Reason</th></tr></thead>
                  <tbody>
                    {inventory.data?.movements.map((movement) => (
                      <tr key={movement.id}>
                        <td><strong>{movement.product_name || movement.product_id}</strong></td>
                        <td>{movement.movement_type}</td>
                        <td>{movement.quantity}</td>
                        <td>{movement.previous_quantity}</td>
                        <td>{movement.new_quantity}</td>
                        <td>{movement.reason || '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
      <Modal open={modal} title="Stock adjustment" onClose={() => setModal(false)}>
        <form className="admin-form" onSubmit={submit}>
          <label className="wide">Product<select name="product_id" required>{inventory.data?.products.map((product) => <option key={product.id} value={product.id}>{product.product_name}</option>)}</select></label>
          <label>Movement<select name="movement_type"><option value="stock_in">Stock in</option><option value="stock_out">Stock out</option><option value="adjustment">Adjustment (set exact stock)</option></select></label>
          <label>Quantity<input name="quantity" type="number" min="0" required /></label>
          <label className="wide">Reason<textarea name="reason" rows={3} required /></label>
          <div className="form-actions wide"><button className="secondary-button" type="button" onClick={() => setModal(false)}>Cancel</button><button className="copper-button" type="submit">Save movement</button></div>
        </form>
      </Modal>
      <Toast message={toast} />
    </AdminShell>
  )
}

type Quotation = { id: string; quotation_number: string; quotation_date: string; total_amount: number; status?: string | null; full_name: string; phone: string; linked_order_number?: string | null }

const QUOTATION_STATUS_LABELS: Record<string, string> = {
  draft: 'Draft',
  pending: 'Pending',
  approved: 'Approved',
  rejected: 'Rejected',
  expired: 'Expired',
}

export function QuotationsPage() {
  const quotations = useApi<Quotation[]>(() => adminApi.quotations())
  const [toast, setToast] = useState('')
  const [convertingId, setConvertingId] = useState('')

  const convertQuotation = async (quotation: Quotation) => {
    if (!window.confirm(`Convert approved quotation ${quotation.quotation_number} into an order? The customer must confirm delivery and payment details before fulfilment.`)) return
    setConvertingId(quotation.id)
    try {
      const result = await adminApi.convertQuotationToOrder(quotation.id)
      quotations.reload()
      setToast(result.already_converted
        ? `This quotation is already linked to order ${result.order.order_number}.`
        : `Order ${result.order.order_number} created successfully.`)
    } catch (issue) {
      setToast(issue instanceof Error ? issue.message : 'Could not convert quotation to an order.')
    } finally {
      setConvertingId('')
    }
  }
  return (
    <AdminShell title="Quotation management" eyebrow="Sales enquiries">
      {quotations.loading ? <EmptyState title="Loading quotations" text="Reading quotation records." /> : quotations.error ? <EmptyState title="Quotations unavailable" text={quotations.error} /> : quotations.data?.length === 0 ? <EmptyState title="No quotations available" text="No quotation records have been received." /> : (
        <div className="table-shell"><table><thead><tr><th>Reference</th><th>Customer</th><th>Phone</th><th>Total</th><th>Status</th><th>Order</th></tr></thead><tbody>{quotations.data?.map((quotation) => {
          const statusKey = quotation.status?.trim().toLowerCase() ?? ''
          const statusLabel = QUOTATION_STATUS_LABELS[statusKey] ?? (quotation.status?.trim() || 'Unknown')
          return (
            <tr key={quotation.id}>
              <td><strong>{quotation.quotation_number}</strong></td>
              <td>{quotation.full_name}</td>
              <td>{quotation.phone}</td>
              <td>₹{Number(quotation.total_amount).toLocaleString('en-IN')}</td>
              <td>
                <span className="status-chip">{statusLabel}</span>
                <select
                  className="table-select"
                  aria-label={`Change status for quotation ${quotation.quotation_number}`}
                  value=""
                  onChange={async (event) => {
                    try {
                      await adminApi.updateQuotationStatus(quotation.id, event.target.value)
                      quotations.reload()
                      setToast('Quotation status updated.')
                    } catch (issue) {
                      setToast(issue instanceof Error ? issue.message : 'Status update failed.')
                    }
                  }}
                >
                  <option value="" disabled>Change status</option>
                  {Object.entries(QUOTATION_STATUS_LABELS).map(([value, label]) => (
                    <option key={value} value={value}>{label}</option>
                  ))}
                </select>
              </td>
              <td>{quotation.linked_order_number ? <strong>{quotation.linked_order_number}</strong> : statusKey === 'approved' ? <button type="button" disabled={convertingId !== ''} onClick={() => void convertQuotation(quotation)}>{convertingId === quotation.id ? 'Converting…' : 'Convert to Order'}</button> : '—'}</td>
            </tr>
          )
        })}</tbody></table></div>
      )}
      <Toast message={toast} />
    </AdminShell>
  )
}

type Order = {
  id: string
  order_number: string
  quotation_number?: string | null
  order_date: string
  total_amount: number
  status: string
  status_label?: string
  payment_status: string
  payment_method?: string | null
  delivery_method?: string
  full_name: string
  phone: string
}

type OrderDetail = {
  id: string
  order_number: string
  order_date: string
  subtotal: number
  delivery_charge: number
  tax_amount: number
  discount_amount: number
  total_amount: number
  status: string
  status_label: string
  payment_status: string
  payment_method: string | null
  delivery_method: string
  delivery_address_snapshot?: Record<string, string | boolean | null>
  expected_delivery_date?: string | null
  delivery_info?: string | null
  cancellation_reason?: string | null
  cancelled_at?: string | null
  customer_name: string
  customer_phone?: string
  customer_email?: string
  notes?: string
  items: Array<{ id: string; product_name: string; quantity: number; unit_price: number; total_price: number; selected_options?: Record<string, string> }>
  status_history: Array<{ id: string; status: string; status_label: string; note?: string; actor_type: string; created_at: string }>
  payments: Array<{
    id: string
    provider: string
    payment_method: string
    gateway_order_id?: string | null
    gateway_payment_id?: string | null
    amount: number
    status: string
    collected_by?: string | null
    collected_by_name?: string | null
    collected_at?: string | null
    metadata?: Record<string, unknown> | null
    utr_reference?: string | null
    manual_verification_status?: string
    manual_reviewed_by?: string | null
    manual_reviewed_at?: string | null
    manual_review_note?: string | null
  }>
}

function formatPaymentMethodLabel(method?: string | null): string {
  if (!method) return 'Not recorded'
  if (method === 'cod' || method === 'cash_on_delivery') return 'COD'
  if (method === 'pay_at_shop') return 'Pay at Shop'
  if (method === 'manual_upi') return 'Manual UPI'
  if (method === 'razorpay_upi') return 'Razorpay UPI'
  if (method === 'razorpay_debit_card') return 'Razorpay Debit Card'
  if (method === 'razorpay_credit_card') return 'Razorpay Credit Card'
  if (method === 'razorpay_card') return 'Razorpay Card'
  if (method === 'enquiry') return 'Enquiry'
  return method
}

export function OrdersPage() {
  const orders = useApi<Order[]>(() => adminApi.orders())
  const [searchParams, setSearchParams] = useSearchParams()
  const [detail, setDetail] = useState<OrderDetail | null>(null)
  const [reviewingPaymentId, setReviewingPaymentId] = useState('')
  const [reviewNote, setReviewNote] = useState('')
  const [confirmCollectOpen, setConfirmCollectOpen] = useState(false)
  const [collectConfirmed, setCollectConfirmed] = useState(false)
  const [collectNote, setCollectNote] = useState('')
  const [collectingOrderId, setCollectingOrderId] = useState('')
  const [collectError, setCollectError] = useState('')
  const [toast, setToast] = useState('')
  const inspectParam = searchParams.get('inspect')

  const resetCollectState = () => {
    setConfirmCollectOpen(false)
    setCollectConfirmed(false)
    setCollectNote('')
    setCollectError('')
  }

  const openDetail = async (id: string) => {
    try {
      setReviewNote('')
      resetCollectState()
      setDetail(await adminApi.orderDetail(id))
    } catch (issue) {
      setToast(issue instanceof Error ? issue.message : 'Could not load order details.')
    }
  }

  useEffect(() => {
    if (!inspectParam) return
    let active = true
    adminApi.orderDetail(inspectParam)
      .then((data) => {
        if (active) {
          setReviewNote('')
          resetCollectState()
          setDetail(data)
        }
      })
      .catch((issue) => {
        if (active) setToast(issue instanceof Error ? issue.message : 'Could not load order details.')
      })
      .finally(() => {
        if (active) {
          const next = new URLSearchParams(searchParams)
          next.delete('inspect')
          setSearchParams(next, { replace: true })
        }
      })
    return () => { active = false }
  }, [inspectParam, searchParams, setSearchParams])

  const submitOfflineCollection = async (target: OrderDetail, outstandingAmount: number) => {
    if (!collectConfirmed) return
    setCollectingOrderId(target.id)
    setCollectError('')
    try {
      const collectionMethod = target.payment_method === 'cod' ? 'cash_on_delivery' : 'pay_at_shop'
      await adminApi.collectCod(target.id, {
        amount_collected: outstandingAmount,
        collection_method: collectionMethod,
        note: collectNote.trim() || undefined,
      })
      setToast(
        target.payment_method === 'pay_at_shop'
          ? `Pay at Shop payment of ₹${outstandingAmount.toLocaleString('en-IN')} recorded as collected.`
          : `COD payment of ₹${outstandingAmount.toLocaleString('en-IN')} recorded as collected.`,
      )
      resetCollectState()
      orders.reload()
      await openDetail(target.id)
    } catch (issue) {
      const message = issue instanceof Error ? issue.message : 'Could not record payment collection.'
      setCollectError(message)
      setToast(message)
    } finally {
      setCollectingOrderId('')
    }
  }

  const reviewManualPayment = async (paymentId: string, orderNumber: string, decision: 'verified' | 'rejected') => {
    const label = decision === 'verified' ? 'Verify' : 'Reject'
    if (!window.confirm(`${label} the Manual UPI reference for order ${orderNumber}?`)) return
    setReviewingPaymentId(paymentId)
    try {
      await adminApi.reviewManualPayment(paymentId, decision, reviewNote.trim() || undefined)
      setToast(decision === 'verified' ? 'Manual UPI payment verified and order marked paid.' : 'Manual UPI reference rejected; order remains unpaid.')
      setReviewNote('')
      orders.reload()
      if (detail) await openDetail(detail.id)
    } catch (issue) {
      setToast(issue instanceof Error ? issue.message : 'Manual UPI review failed.')
    } finally {
      setReviewingPaymentId('')
    }
  }

  return (
    <AdminShell title="Order management" eyebrow="Fulfilment">
      {orders.loading ? <EmptyState title="Loading orders" text="Reading order records." /> : orders.error ? <EmptyState title="Orders unavailable" text={orders.error} /> : orders.data?.length === 0 ? <EmptyState title="No orders available" text="No order records have been placed yet." /> : (
        <div className="table-shell">
          <table>
            <thead><tr><th>Order</th><th>Customer</th><th>Method</th><th>Total</th><th>Status</th><th>Payment</th><th>Actions</th></tr></thead>
            <tbody>
              {orders.data?.map((order) => (
                <tr key={order.id}>
                  <td><strong>{order.order_number}</strong>{order.quotation_number ? <div style={{ fontSize: 10 }}>From quotation {order.quotation_number}</div> : null}</td>
                  <td>{order.full_name}<div style={{ fontSize: 10 }}>{order.phone}</div></td>
                  <td>{order.payment_method || 'Not recorded'}</td>
                  <td>₹{Number(order.total_amount).toLocaleString('en-IN')}</td>
                  <td>
                    <select
                      className="table-select"
                      disabled={order.status === 'cancelled'}
                      value={order.status === 'pending' ? 'pending_confirmation' : order.status === 'completed' ? 'delivered' : order.status}
                      onChange={async (event) => {
                        const nextStatus = event.target.value
                        if (nextStatus === 'cancelled' && !window.confirm(`Cancel order ${order.order_number} and restore its stock to inventory?`)) {
                          return
                        }
                        try {
                          await adminApi.updateOrderStatus(order.id, nextStatus, order.payment_status)
                          orders.reload()
                          setToast('Order status updated.')
                        } catch (issue) {
                          setToast(issue instanceof Error ? issue.message : 'Status update failed.')
                        }
                      }}
                    >
                      {ORDER_STATUS_OPTIONS.map(([val, label]) => <option key={val} value={val}>{label}</option>)}
                    </select>
                  </td>
                  <td><span className="status-chip">{order.payment_status}</span></td>
                  <td>
                    <div className="row-actions">
                      <button type="button" onClick={() => openDetail(order.id)}>Inspect</button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Modal open={Boolean(detail)} title={detail ? `Order ${detail.order_number}` : 'Order details'} onClose={() => setDetail(null)}>
        {detail ? (
          <div style={{ padding: 24, display: 'grid', gap: 18 }}>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
              <div>
                <p className="eyebrow">Customer</p>
                <strong>{detail.customer_name}</strong>
                <div>{detail.customer_phone || 'No phone'}</div>
                <div>{detail.customer_email || ''}</div>
              </div>
              <div>
                <p className="eyebrow">Delivery ({detail.delivery_method})</p>
                {detail.delivery_address_snapshot ? (
                  <div>
                    {detail.delivery_address_snapshot.pickup ? (
                      <span>Store Pickup at OMKARA STEEL ROOFING</span>
                    ) : (
                      <span>
                        {String(detail.delivery_address_snapshot.house_building ?? '')}, {String(detail.delivery_address_snapshot.street ?? '')}, {String(detail.delivery_address_snapshot.city ?? '')}, {String(detail.delivery_address_snapshot.state ?? '')} - {String(detail.delivery_address_snapshot.pin_code ?? '')}
                      </span>
                    )}
                  </div>
                ) : <span>No address snapshot</span>}
              </div>
            </div>

            <div>
              <p className="eyebrow">Items</p>
              <table>
                <thead><tr><th>Product</th><th>Options</th><th>Qty</th><th>Unit</th><th>Total</th></tr></thead>
                <tbody>
                  {detail.items.map((item) => (
                    <tr key={item.id}>
                      <td><strong>{item.product_name}</strong></td>
                      <td>{item.selected_options && Object.keys(item.selected_options).length > 0 ? Object.entries(item.selected_options).map(([k, v]) => `${k}: ${v}`).join(', ') : 'Standard'}</td>
                      <td>{item.quantity}</td>
                      <td>₹{Number(item.unit_price).toLocaleString('en-IN')}</td>
                      <td>₹{Number(item.total_price).toLocaleString('en-IN')}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="status-list" style={{ padding: 0 }}>
              <div><span>Subtotal</span><strong>₹{Number(detail.subtotal).toLocaleString('en-IN')}</strong></div>
              <div><span>Delivery Charge</span><strong>₹{Number(detail.delivery_charge).toLocaleString('en-IN')}</strong></div>
              <div><span>Tax</span><strong>₹{Number(detail.tax_amount).toLocaleString('en-IN')}</strong></div>
              <div><span>Discount</span><strong>-₹{Number(detail.discount_amount).toLocaleString('en-IN')}</strong></div>
              <div><span>Grand Total</span><strong>₹{Number(detail.total_amount).toLocaleString('en-IN')}</strong></div>
            </div>

            <div>
              <p className="eyebrow">Payments</p>
              <div className="status-list" style={{ padding: 0, marginBottom: 10 }}>
                <div><span>Payment Method</span><strong>{formatPaymentMethodLabel(detail.payment_method)}</strong></div>
                <div><span>Payment Status</span><span className="status-chip">{detail.payment_status === 'paid' ? 'Paid' : detail.payment_status === 'pending' ? 'Pending' : detail.payment_status}</span></div>
              </div>
              {detail.notes ? <p className="pending-note" style={{ marginBottom: 8 }}><strong>Order notes:</strong> {detail.notes}</p> : null}
              {detail.expected_delivery_date ? <p className="pending-note" style={{ marginBottom: 8 }}><strong>Expected delivery date:</strong> {new Date(detail.expected_delivery_date).toLocaleDateString()}</p> : null}
              {detail.delivery_info ? <p className="pending-note" style={{ marginBottom: 8 }}><strong>Delivery info:</strong> {detail.delivery_info}</p> : null}
              {detail.cancellation_reason ? <p className="form-error" style={{ marginBottom: 8 }}><strong>Cancelled:</strong> {detail.cancellation_reason}</p> : null}
              {detail.payments.length === 0 ? <p className="pending-note">No payment records linked to this order.</p> : null}
              {detail.payments.map((p) => {
                const collectionMethod = typeof p.metadata?.collection_method === 'string'
                  ? formatPaymentMethodLabel(p.metadata.collection_method)
                  : formatPaymentMethodLabel(p.payment_method)
                const collectionNote = typeof p.metadata?.collection_note === 'string' ? p.metadata.collection_note : ''
                return (
                <div key={p.id} style={{ border: '1px solid #ded8cd', padding: 10, marginTop: 6 }}>
                  <strong>{p.provider.toUpperCase()} / {formatPaymentMethodLabel(p.payment_method)}</strong> — Status: <span className="status-chip">{p.status === 'paid' ? 'Paid' : p.status === 'pending' ? 'Pending' : p.status}</span> — ₹{Number(p.amount).toLocaleString('en-IN')}
                  {p.status === 'paid' && (p.collected_at || p.collected_by_name) ? (
                    <div style={{ fontSize: 12, marginTop: 6 }}>
                      <strong>Paid / Collected</strong> ({collectionMethod})
                      {p.collected_by_name ? ` · by ${p.collected_by_name}` : p.collected_by ? ` · by ${p.collected_by}` : ''}
                      {p.collected_at ? ` · ${new Date(p.collected_at).toLocaleString()}` : ''}
                      {collectionNote ? <div style={{ marginTop: 2 }}>Note: {collectionNote}</div> : null}
                    </div>
                  ) : null}
                  {p.gateway_payment_id ? <div style={{ fontSize: 11, marginTop: 4 }}>Gateway Payment ID: {p.gateway_payment_id}</div> : null}
                  {p.utr_reference ? <div style={{ fontSize: 12, marginTop: 4 }}>UTR / Reference: <code>{p.utr_reference}</code></div> : null}
                  {p.manual_verification_status && p.manual_verification_status !== 'not_applicable' ? (
                    <div style={{ fontSize: 12, marginTop: 4 }}>
                      Manual Review: <span className="status-chip">{p.manual_verification_status}</span>
                      {p.manual_reviewed_at ? ` · ${new Date(p.manual_reviewed_at).toLocaleString()}` : ''}
                      {p.manual_review_note ? ` · ${p.manual_review_note}` : ''}
                    </div>
                  ) : null}
                  {p.provider === 'manual' && p.payment_method === 'upi' && p.manual_verification_status === 'pending' && detail.status !== 'cancelled' ? (
                    <div style={{ marginTop: 10, display: 'grid', gap: 8 }}>
                      <input
                        type="text"
                        maxLength={400}
                        value={reviewNote}
                        onChange={(event) => setReviewNote(event.target.value)}
                        placeholder="Optional review note"
                      />
                      <div className="row-actions">
                        <button type="button" disabled={reviewingPaymentId !== ''} onClick={() => void reviewManualPayment(p.id, detail.order_number, 'verified')}>
                          {reviewingPaymentId === p.id ? 'Saving…' : 'Verify Manual UPI'}
                        </button>
                        <button type="button" disabled={reviewingPaymentId !== ''} onClick={() => void reviewManualPayment(p.id, detail.order_number, 'rejected')}>
                          Reject Reference
                        </button>
                      </div>
                    </div>
                  ) : null}
                </div>
                )
              })}
              {(() => {
                const isOfflineOrder = detail.payment_method === 'cod' || detail.payment_method === 'pay_at_shop'
                const pendingPayment = detail.payments.find(
                  (p) => (p.provider === 'cod' || p.provider === 'manual')
                    && (p.payment_method === 'cod' || p.payment_method === 'pay_at_shop')
                    && p.status !== 'paid',
                )
                if (!isOfflineOrder || detail.payment_status === 'paid' || detail.status === 'cancelled' || !pendingPayment) {
                  return null
                }
                const outstandingAmount = Number(pendingPayment.amount ?? detail.total_amount)
                const isCod = detail.payment_method === 'cod'
                if (!confirmCollectOpen) {
                  return (
                    <button
                      className="copper-button"
                      style={{ marginTop: 12 }}
                      type="button"
                      onClick={() => {
                        setCollectConfirmed(false)
                        setCollectError('')
                        setConfirmCollectOpen(true)
                      }}
                    >
                      {isCod ? 'Mark COD as Collected' : 'Mark Pay at Shop as Collected'}
                    </button>
                  )
                }
                return (
                  <div
                    role="dialog"
                    aria-label={isCod ? 'Confirm COD Payment Collection' : 'Confirm Pay at Shop Collection'}
                    style={{ marginTop: 12, border: '1px solid #8c6239', background: '#faf6ef', padding: 14, display: 'grid', gap: 10 }}
                  >
                    <strong>{isCod ? 'Confirm COD Cash Collection' : 'Confirm Pay at Shop Collection'}</strong>
                    <div style={{ fontSize: 13 }}>
                      Order: <strong>{detail.order_number}</strong><br />
                      Outstanding Amount: <strong>₹{outstandingAmount.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</strong>
                    </div>
                    <label style={{ display: 'grid', gap: 4, fontSize: 12 }}>
                      Collection note (optional)
                      <input
                        type="text"
                        maxLength={300}
                        value={collectNote}
                        onChange={(event) => setCollectNote(event.target.value)}
                        placeholder="e.g. Cash received by delivery person"
                      />
                    </label>
                    <label style={{ display: 'flex', gap: 8, alignItems: 'center', fontSize: 13 }}>
                      <input
                        type="checkbox"
                        checked={collectConfirmed}
                        onChange={(event) => setCollectConfirmed(event.target.checked)}
                      />
                      <span>I confirm that the actual cash payment of ₹{outstandingAmount.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} has been received.</span>
                    </label>
                    {collectError ? <p className="form-error" role="alert" style={{ margin: 0 }}>{collectError}</p> : null}
                    <div className="row-actions">
                      <button
                        className="copper-button"
                        type="button"
                        disabled={!collectConfirmed || collectingOrderId !== ''}
                        onClick={() => void submitOfflineCollection(detail, outstandingAmount)}
                      >
                        {collectingOrderId === detail.id ? 'Recording…' : 'Confirm Payment Collected'}
                      </button>
                      <button
                        className="secondary-button"
                        type="button"
                        disabled={collectingOrderId !== ''}
                        onClick={resetCollectState}
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                )
              })()}
            </div>

            <div>
              <p className="eyebrow">Status History</p>
              {detail.status_history.map((h) => (
                <div key={h.id} style={{ fontSize: 12, borderBottom: '1px solid #ded8cd', padding: '6px 0' }}>
                  <strong>{h.status_label}</strong> ({h.actor_type}) — {h.note || ''} <small style={{ float: 'right' }}>{new Date(h.created_at).toLocaleString()}</small>
                </div>
              ))}
            </div>
          </div>
        ) : null}
      </Modal>
      <Toast message={toast} />
    </AdminShell>
  )
}

type PaymentRecord = {
  id: string
  order_number: string
  customer_name: string
  customer_phone?: string
  provider: string
  payment_method: string
  gateway_order_id?: string
  gateway_payment_id?: string
  amount: number
  currency: string
  status: string
  refund_status: string
  utr_reference?: string | null
  collected_by_name?: string | null
  collected_at?: string | null
  manual_verification_status?: string
  manual_reviewed_at?: string | null
  manual_reviewed_by_name?: string | null
  manual_review_note?: string | null
  created_at: string
}

export function PaymentsPage() {
  const payments = useApi<PaymentRecord[]>(() => adminApi.payments())
  const [toast, setToast] = useState('')
  const [reviewingPaymentId, setReviewingPaymentId] = useState('')
  const [reviewNotes, setReviewNotes] = useState<Record<string, string>>({})

  const reviewManualPayment = async (payment: PaymentRecord, decision: 'verified' | 'rejected') => {
    const action = decision === 'verified' ? 'verify' : 'reject'
    if (!window.confirm(`${action === 'verify' ? 'Verify' : 'Reject'} the Manual UPI reference for order ${payment.order_number}?`)) return
    setReviewingPaymentId(payment.id)
    try {
      await adminApi.reviewManualPayment(payment.id, decision, reviewNotes[payment.id]?.trim() || undefined)
      setToast(decision === 'verified' ? 'Manual UPI payment verified and order marked paid.' : 'Manual UPI reference rejected; order remains unpaid.')
      setReviewNotes((current) => {
        const next = { ...current }
        delete next[payment.id]
        return next
      })
      payments.reload()
    } catch (issue) {
      setToast(issue instanceof Error ? issue.message : 'Manual UPI review failed.')
    } finally {
      setReviewingPaymentId('')
    }
  }

  return (
    <AdminShell title="Payment records" eyebrow="Transactions">
      {payments.loading ? <EmptyState title="Loading payments" text="Reading verified payment records." /> : payments.error ? <EmptyState title="Payments unavailable" text={payments.error} /> : payments.data?.length === 0 ? (
        <EmptyState title="No payment records" text="Payment transactions will appear after orders are placed." />
      ) : (
        <div className="table-shell">
          <table>
            <thead><tr><th>Order</th><th>Customer</th><th>Provider / Method</th><th>Gateway / UTR Reference</th><th>Amount</th><th>Payment Status</th><th>Manual Review</th><th>Reviewed By</th><th>Actions</th></tr></thead>
            <tbody>
              {payments.data?.map((p) => (
                <tr key={p.id}>
                  <td><strong>{p.order_number}</strong></td>
                  <td>{p.customer_name}</td>
                  <td>{p.provider} ({p.payment_method})</td>
                  <td>{p.gateway_payment_id || p.gateway_order_id || p.utr_reference || '—'}</td>
                  <td>₹{Number(p.amount).toLocaleString('en-IN')}</td>
                  <td><span className="status-chip">{p.status}</span></td>
                  <td>{p.manual_verification_status === 'not_applicable' ? '—' : p.manual_verification_status || '—'}</td>
                  <td>
                    {p.manual_reviewed_by_name ? <div>{p.manual_reviewed_by_name}</div> : null}
                    {p.manual_reviewed_at ? <small>{new Date(p.manual_reviewed_at).toLocaleString()}</small> : null}
                    {!p.manual_reviewed_by_name && !p.manual_reviewed_at && p.collected_by_name ? <div>{p.collected_by_name}</div> : null}
                    {!p.manual_reviewed_by_name && !p.manual_reviewed_at && p.collected_at ? <small>{new Date(p.collected_at).toLocaleString()}</small> : null}
                    {!p.manual_reviewed_by_name && !p.manual_reviewed_at && !p.collected_by_name && !p.collected_at ? '—' : null}
                  </td>
                  <td>
                    {p.provider === 'manual' && p.payment_method === 'upi' && p.manual_verification_status === 'pending' ? (
                      <div style={{ display: 'grid', gap: 6 }}>
                        <input
                          type="text"
                          maxLength={400}
                          aria-label={`Review note for order ${p.order_number}`}
                          value={reviewNotes[p.id] ?? ''}
                          onChange={(event) => setReviewNotes((current) => ({ ...current, [p.id]: event.target.value }))}
                          placeholder="Optional note"
                        />
                        <div className="row-actions">
                          <button type="button" disabled={reviewingPaymentId !== ''} onClick={() => void reviewManualPayment(p, 'verified')}>
                            {reviewingPaymentId === p.id ? 'Saving…' : 'Verify'}
                          </button>
                          <button type="button" disabled={reviewingPaymentId !== ''} onClick={() => void reviewManualPayment(p, 'rejected')}>
                            Reject
                          </button>
                        </div>
                      </div>
                    ) : p.manual_review_note || p.refund_status !== 'none' ? (
                      <span>{p.manual_review_note || p.refund_status}</span>
                    ) : '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Toast message={toast} />
    </AdminShell>
  )
}

export function AnalyticsPage() {
  const dashboard = useApi<DashboardData>(() => adminApi.dashboard())
  return (
    <AdminShell title="Analytics" eyebrow="Business intelligence">
      {dashboard.loading ? <EmptyState title="Loading analytics" text="Reading verified database totals." /> : dashboard.error ? <EmptyState title="Analytics unavailable" text={dashboard.error} /> : (
        <div className="summary-grid four">
          <article className="summary-card"><p>Products</p><strong>{dashboard.data?.products ?? 0}</strong><small>Database total</small></article>
          <article className="summary-card"><p>Customers</p><strong>{dashboard.data?.customers ?? 0}</strong><small>Database total</small></article>
          <article className="summary-card"><p>Orders</p><strong>{dashboard.data?.orders ?? 0}</strong><small>Database total</small></article>
          <article className="summary-card"><p>Verified Revenue</p><strong>₹{Number(dashboard.data?.revenue_paid ?? 0).toLocaleString('en-IN')}</strong><small>Paid / collected</small></article>
        </div>
      )}
    </AdminShell>
  )
}

export function SettingsPage() {
  const settings = useApi<Record<string, unknown>>(() => adminApi.businessSettings())
  const [toast, setToast] = useState('')
  const [manualUpiQrUrl, setManualUpiQrUrl] = useState('')
  const [uploadingManualUpiQr, setUploadingManualUpiQr] = useState(false)
  const data = settings.data ?? {}
  const savedManualUpiQrUrl = String(data.manual_upi_qr_image_url ?? '')
  const effectiveManualUpiQrUrl = manualUpiQrUrl || savedManualUpiQrUrl
  const effectiveManualUpiQrPreview = effectiveManualUpiQrUrl
    ? resolveAssetUrl(effectiveManualUpiQrUrl)
    : ''

  const uploadManualUpiQr = async (event: ChangeEvent<HTMLInputElement>) => {
    const input = event.currentTarget
    const file = input.files?.[0]
    if (!file) return
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
      setToast('Choose a JPEG, PNG, or WebP QR image.')
      input.value = ''
      return
    }
    if (file.size <= 0 || file.size > 5 * 1024 * 1024) {
      setToast('QR image must be larger than 0 bytes and no larger than 5 MB.')
      input.value = ''
      return
    }

    setUploadingManualUpiQr(true)
    try {
      const uploaded = await adminApi.uploadPaymentQr(file)
      setManualUpiQrUrl(uploaded.url)
      setToast('QR image uploaded. Review the preview, then save settings.')
    } catch (issue) {
      setToast(issue instanceof Error ? issue.message : 'QR image upload failed.')
    } finally {
      setUploadingManualUpiQr(false)
      input.value = ''
    }
  }

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    try {
      await adminApi.updateBusinessSettings({
        shop_name: String(form.get('shop_name')),
        owner_name: String(form.get('owner_name') || '') || null,
        contact_number: String(form.get('contact_number') || '') || null,
        whatsapp_number: String(form.get('whatsapp_number') || '') || null,
        address: String(form.get('address') || '') || null,
        opening_hours: String(form.get('opening_hours') || '') || null,
        delivery_information: String(form.get('delivery_information') || '') || null,
        payment_information: String(form.get('payment_information') || '') || null,
        logo_url: String(form.get('logo_url') || '') || null,
        maps_url: String(form.get('maps_url') || '') || null,
        installation_policy: String(form.get('installation_policy') || '') || null,
        warranty_policy: String(form.get('warranty_policy') || '') || null,
        owner_confirmation_status: String(form.get('owner_confirmation_status') || '') || null,
        tax_enabled: form.get('tax_enabled') === 'on',
        tax_label: String(form.get('tax_label') || 'GST'),
        tax_rate_percent: Number(form.get('tax_rate_percent') || 0),
        gst_number: String(form.get('gst_number') || '') || null,
        pickup_enabled: form.get('pickup_enabled') === 'on',
        delivery_enabled: form.get('delivery_enabled') === 'on',
        delivery_charge: Number(form.get('delivery_charge') || 0),
        free_delivery_threshold: form.get('free_delivery_threshold') ? Number(form.get('free_delivery_threshold')) : null,
        serviceable_pincodes: String(form.get('serviceable_pincodes') || '') || null,
        cod_enabled: form.get('cod_enabled') === 'on',
        pay_at_shop_enabled: form.get('pay_at_shop_enabled') === 'on',
        cod_max_amount: form.get('cod_max_amount') ? Number(form.get('cod_max_amount')) : null,
        online_card_enabled: form.get('online_card_enabled') === 'on',
        upi_enabled: form.get('upi_enabled') === 'on',
        manual_upi_enabled: form.get('manual_upi_enabled') === 'on',
        manual_upi_qr_image_url: effectiveManualUpiQrUrl || null,
        manual_upi_id: String(form.get('manual_upi_id') || '') || null,
        manual_upi_mobile: String(form.get('manual_upi_mobile') || '') || null,
        manual_upi_receiver_name: String(form.get('manual_upi_receiver_name') || '') || null,
        manual_upi_instructions: String(form.get('manual_upi_instructions') || '') || null,
        discount_enabled: form.get('discount_enabled') === 'on',
        discount_percent: Number(form.get('discount_percent') || 0),
        allow_customer_cancellation_until: String(form.get('allow_customer_cancellation_until') || 'ready_for_dispatch'),
      })
      setToast('Business & checkout settings saved.')
      settings.reload()
    } catch (issue) {
      setToast(issue instanceof Error ? issue.message : 'Settings update failed.')
    }
  }
  return (
    <AdminShell title="Business settings" eyebrow="Shop & checkout profile">
      {settings.loading ? <EmptyState title="Loading settings" text="Reading verified business settings." /> : settings.error ? <EmptyState title="Settings unavailable" text={settings.error} /> : (
        <form className="settings-form" onSubmit={submit}>
          <section><header><p className="eyebrow">Identity</p><h2>Business information</h2></header><div className="settings-grid">
            <label>Shop name<input name="shop_name" defaultValue={String(data.shop_name ?? 'OMKARA STEEL ROOFING')} /></label>
            <label>Owner name<input name="owner_name" defaultValue={String(data.owner_name ?? 'M. Muthumari')} /></label>
            <label>Contact number<input name="contact_number" defaultValue={String(data.contact_number ?? '6380805468')} /></label>
            <label>WhatsApp number<input name="whatsapp_number" defaultValue={String(data.whatsapp_number ?? '8270479749')} /></label>
            <label className="wide">Business address<textarea name="address" rows={3} defaultValue={String(data.address ?? '121/2A, Unnipatti Main Road, Kalligudi.')} /></label>
            <label>Opening hours<input name="opening_hours" defaultValue={String(data.opening_hours ?? '9:00 AM – 7:00 PM')} /></label>
            <label>Maps URL<input name="maps_url" defaultValue={String(data.maps_url ?? '')} /></label>
            <label>Installation policy<input name="installation_policy" defaultValue={String(data.installation_policy ?? 'Customer scope')} /></label>
            <label>Logo URL<input name="logo_url" defaultValue={String(data.logo_url ?? '')} /></label>
            <label className="wide">Warranty policy<textarea name="warranty_policy" rows={2} defaultValue={String(data.warranty_policy ?? '5 to 20 years depending on the selected brand and product.')} /></label>
            <label className="wide">Owner confirmation status<input name="owner_confirmation_status" defaultValue={String(data.owner_confirmation_status ?? 'Pending confirmation')} /></label>
          </div></section>

          <section><header><p className="eyebrow">Tax & Discounts</p><h2>GST and order pricing rules</h2></header><div className="settings-grid">
            <label className="wide toggle-row"><span><strong>Enable Tax</strong><small>Calculate verified tax during cart & checkout</small></span><input name="tax_enabled" type="checkbox" defaultChecked={Boolean(data.tax_enabled)} /></label>
            <label>Tax label<input name="tax_label" defaultValue={String(data.tax_label ?? 'GST')} /></label>
            <label>Tax rate (%)<input name="tax_rate_percent" type="number" step="0.01" min="0" max="100" defaultValue={Number(data.tax_rate_percent ?? 0)} /></label>
            <label>GSTIN<input name="gst_number" defaultValue={String(data.gst_number ?? '')} placeholder="Optional GST registration number" /></label>
            <label>Order cancellation allowed until<select name="allow_customer_cancellation_until" defaultValue={String(data.allow_customer_cancellation_until ?? 'ready_for_dispatch')}>
              <option value="pending_confirmation">Pending Confirmation</option>
              <option value="confirmed">Confirmed</option>
              <option value="processing">Processing</option>
              <option value="ready_for_dispatch">Ready for Dispatch</option>
            </select></label>
            <label className="wide toggle-row"><span><strong>Enable Order Discount</strong><small>Apply official store-wide discount percentage</small></span><input name="discount_enabled" type="checkbox" defaultChecked={Boolean(data.discount_enabled)} /></label>
            <label>Discount (%)<input name="discount_percent" type="number" step="0.01" min="0" max="100" defaultValue={Number(data.discount_percent ?? 0)} /></label>
          </div></section>

          <section><header><p className="eyebrow">Delivery & Serviceability</p><h2>Shipping & pickup configuration</h2></header><div className="settings-grid">
            <label className="wide toggle-row"><span><strong>Allow Store Pickup</strong><small>Customers can pick up at Kalligudi yard</small></span><input name="pickup_enabled" type="checkbox" defaultChecked={data.pickup_enabled !== false} /></label>
            <label className="wide toggle-row"><span><strong>Enable Standard Delivery</strong><small>Show configured delivery rate in checkout</small></span><input name="delivery_enabled" type="checkbox" defaultChecked={Boolean(data.delivery_enabled)} /></label>
            <label>Flat delivery charge (₹)<input name="delivery_charge" type="number" step="0.01" min="0" defaultValue={Number(data.delivery_charge ?? 0)} /></label>
            <label>Free delivery above (₹)<input name="free_delivery_threshold" type="number" step="0.01" min="0" defaultValue={data.free_delivery_threshold != null ? Number(data.free_delivery_threshold) : ''} /></label>
            <label className="wide">Serviceable PIN codes (comma-separated, supports prefix like 625*)<input name="serviceable_pincodes" defaultValue={String(data.serviceable_pincodes ?? '')} placeholder="e.g. 625701, 625001, 625*" /></label>
            <label className="wide">Delivery information note<textarea name="delivery_information" rows={2} defaultValue={String(data.delivery_information ?? '')} /></label>
          </div></section>

          <section><header><p className="eyebrow">Payments</p><h2>Payment methods & gateway readiness</h2></header><div className="settings-grid">
            <p className="pending-note wide">Backend Razorpay Credentials: <strong>{data.razorpay_gateway_configured ? 'Configured' : 'NOT CONFIGURED (set RAZORPAY_KEY_ID & RAZORPAY_KEY_SECRET in backend)'}</strong></p>
            <label className="wide toggle-row"><span><strong>Enable Cash on Delivery (COD)</strong><small>Allow eligible customers to pay on delivery</small></span><input name="cod_enabled" type="checkbox" defaultChecked={Boolean(data.cod_enabled)} /></label>
            <label className="wide toggle-row"><span><strong>Enable Pay at Shop (Store Pickup)</strong><small>Allow offline counter payment for Store Pickup orders</small></span><input name="pay_at_shop_enabled" type="checkbox" defaultChecked={Boolean(data.pay_at_shop_enabled)} /></label>
            <label>Max COD order amount (₹)<input name="cod_max_amount" type="number" step="0.01" min="0" defaultValue={data.cod_max_amount != null ? Number(data.cod_max_amount) : ''} /></label>
            <label className="wide toggle-row"><span><strong>Enable Debit/Credit Card (Razorpay)</strong><small>Active only when Razorpay backend keys are configured</small></span><input name="online_card_enabled" type="checkbox" defaultChecked={Boolean(data.online_card_enabled)} /></label>
            <label className="wide toggle-row"><span><strong>Enable UPI (Razorpay)</strong><small>Active only when Razorpay backend keys are configured</small></span><input name="upi_enabled" type="checkbox" defaultChecked={Boolean(data.upi_enabled)} /></label>
            <label className="wide">Payment information note<textarea name="payment_information" rows={2} defaultValue={String(data.payment_information ?? '')} /></label>
          </div></section>

          <section>
            <header><p className="eyebrow">Manual UPI</p><h2>Customer UPI payments</h2></header>
            <div className="settings-grid">
              <p className="pending-note wide">
                Manual UPI orders stay pending until an administrator verifies the submitted transaction reference.
              </p>
              <label className="wide toggle-row">
                <span><strong>Enable Manual UPI</strong><small>Show this payment option only when all required payment details are valid</small></span>
                <input name="manual_upi_enabled" type="checkbox" defaultChecked={Boolean(data.manual_upi_enabled)} />
              </label>
              <label className="wide">
                Upload GPay / UPI QR image
                <input
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  onChange={(event) => void uploadManualUpiQr(event)}
                  disabled={uploadingManualUpiQr}
                />
                <small>JPEG, PNG, or WebP; maximum 5 MB. The image is stored in Supabase Storage, not in the settings row.</small>
              </label>
              {uploadingManualUpiQr ? <p className="pending-note wide" role="status">Uploading QR image…</p> : null}
              {effectiveManualUpiQrPreview ? (
                <div className="wide">
                  <p className="eyebrow">QR preview</p>
                  <img
                    src={effectiveManualUpiQrPreview}
                    alt="Manual UPI QR preview"
                    style={{ width: 'min(100%, 260px)', maxHeight: 300, objectFit: 'contain', border: '1px solid var(--line)', background: '#fff', padding: 8 }}
                  />
                </div>
              ) : <p className="pending-note wide">No QR image uploaded.</p>}
              <label>UPI ID<input name="manual_upi_id" type="text" maxLength={160} defaultValue={String(data.manual_upi_id ?? '')} placeholder="business@upi" /></label>
              <label>Google Pay registered mobile<input name="manual_upi_mobile" type="tel" maxLength={32} defaultValue={String(data.manual_upi_mobile ?? '')} placeholder="9876543210" /></label>
              <label className="wide">Receiver / business name<input name="manual_upi_receiver_name" type="text" maxLength={160} defaultValue={String(data.manual_upi_receiver_name ?? '')} /></label>
              <label className="wide">Customer payment instructions<textarea name="manual_upi_instructions" rows={3} maxLength={1000} defaultValue={String(data.manual_upi_instructions ?? '')} /></label>
            </div>
          </section>

          <div className="form-actions"><button className="copper-button" type="submit" disabled={uploadingManualUpiQr}>Save settings</button></div>
        </form>
      )}
      <Toast message={toast} />
    </AdminShell>
  )
}

type Brand = {
  id: string
  name: string
  slug: string
  description?: string
  logo_url?: string
  is_active: boolean
}

export function BrandsPage() {
  const brands = useApi<Brand[]>(() => adminApi.brands())
  const [modal, setModal] = useState(false)
  const [editing, setEditing] = useState<Brand | null>(null)
  const [toast, setToast] = useState('')

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const payload = {
      name: String(form.get('name')),
      slug: String(form.get('slug')),
      description: String(form.get('description') || '') || null,
      logo_url: String(form.get('logo_url') || '') || null,
      is_active: form.get('is_active') === 'on',
    }
    try {
      if (editing) await adminApi.updateBrand(editing.id, payload)
      else await adminApi.createBrand(payload)
      setModal(false)
      setToast(editing ? 'Brand updated.' : 'Brand created.')
      brands.reload()
    } catch (issue) {
      setToast(issue instanceof Error ? issue.message : 'Brand action failed.')
    }
  }

  return (
    <AdminShell
      title="Brand management"
      eyebrow="Catalog identity"
      action={<button className="copper-button" type="button" onClick={() => { setEditing(null); setModal(true) }}>+ Add brand</button>}
    >
      {brands.loading ? (
        <EmptyState title="Loading brands" text="Reading verified brand records." />
      ) : brands.error ? (
        <EmptyState title="Brands unavailable" text={brands.error} />
      ) : brands.data?.length === 0 ? (
        <EmptyState title="No brands configured" text="Brands can be configured after the database schema is available." />
      ) : (
        <div className="table-shell">
          <table>
            <thead><tr><th>Brand</th><th>Slug</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>{brands.data?.map((brand) => (
              <tr key={brand.id}>
                <td><strong>{brand.name}</strong></td>
                <td>{brand.slug}</td>
                <td><span className="status-chip">{brand.is_active ? 'Active' : 'Inactive'}</span></td>
                <td>
                  <div className="row-actions">
                    <button type="button" onClick={() => { setEditing(brand); setModal(true) }}>Edit</button>
                    <button type="button" onClick={async () => {
                      if (!confirm(`Delete ${brand.name}?`)) return
                      try { await adminApi.deleteBrand(brand.id); brands.reload(); setToast('Brand deleted.') }
                      catch (issue) { setToast(issue instanceof Error ? issue.message : 'Delete failed.') }
                    }}>Delete</button>
                  </div>
                </td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      )}
      <Modal open={modal} title={editing ? 'Edit brand' : 'Add brand'} onClose={() => setModal(false)}>
        <form className="admin-form" onSubmit={submit}>
          <label>Brand name<input name="name" required defaultValue={editing?.name ?? ''} /></label>
          <label>Slug<input name="slug" required defaultValue={editing?.slug ?? ''} /></label>
          <label className="wide">Description<textarea name="description" rows={4} defaultValue={editing?.description ?? ''} /></label>
          <label className="wide">Logo URL<input name="logo_url" defaultValue={editing?.logo_url ?? ''} /></label>
          <label className="wide toggle-row">
            <span><strong>Active</strong><small>Display brand in the customer catalogue</small></span>
            <input name="is_active" type="checkbox" defaultChecked={editing?.is_active ?? true} />
          </label>
          <div className="form-actions wide">
            <button className="secondary-button" type="button" onClick={() => setModal(false)}>Cancel</button>
            <button className="copper-button" type="submit">Save brand</button>
          </div>
        </form>
      </Modal>
      <Toast message={toast} />
    </AdminShell>
  )
}

type Enquiry = {
  id: string
  full_name: string
  phone: string
  email?: string
  location?: string
  message: string
  status: string
  created_at: string
}

export function EnquiriesPage() {
  const enquiries = useApi<Enquiry[]>(() => adminApi.enquiries())
  const [toast, setToast] = useState('')
  return (
    <AdminShell title="Customer enquiries" eyebrow="Incoming requests">
      {enquiries.loading ? (
        <EmptyState title="Loading enquiries" text="Reading customer enquiry records." />
      ) : enquiries.error ? (
        <EmptyState title="Enquiries unavailable" text={enquiries.error} />
      ) : enquiries.data?.length === 0 ? (
        <EmptyState title="No enquiries" text="No customer enquiries have been received." />
      ) : (
        <div className="table-shell">
          <table>
            <thead><tr><th>Customer</th><th>Phone</th><th>Location</th><th>Status</th><th>Message</th></tr></thead>
            <tbody>{enquiries.data?.map((enquiry) => (
              <tr key={enquiry.id}>
                <td><strong>{enquiry.full_name}</strong></td>
                <td>{enquiry.phone}</td>
                <td>{enquiry.location || 'Pending'}</td>
                <td><select className="table-select" value={enquiry.status} onChange={async (event) => {
                  try {
                    await adminApi.updateEnquiryStatus(enquiry.id, event.target.value)
                    enquiries.reload()
                    setToast('Enquiry status updated.')
                  } catch (issue) {
                    setToast(issue instanceof Error ? issue.message : 'Enquiry status update failed.')
                  }
                }}><option value="pending">Pending</option><option value="contacted">Contacted</option><option value="closed">Closed</option></select></td>
                <td>{enquiry.message}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      )}
      <Toast message={toast} />
    </AdminShell>
  )
}

export function AssetsPage() {
  const [uploadedUrl, setUploadedUrl] = useState('')
  const [storageMode, setStorageMode] = useState('')
  const [toast, setToast] = useState('')
  return (
    <AdminShell title="Media and assets" eyebrow="Business imagery">
      <div className="settings-form">
        <section>
          <header><p className="eyebrow">Image Uploader</p><h2>Upload business or product media</h2></header>
          <div className="settings-grid">
            <label className="wide">Upload Image (JPEG, PNG, WebP · max 5 MB)
              <input type="file" accept="image/jpeg,image/png,image/webp" onChange={async (event) => {
                const file = event.target.files?.[0]
                if (!file) return
                try {
                  const res = await adminApi.uploadImage(file)
                  setUploadedUrl(res.url)
                  setStorageMode(res.storage_mode)
                  setToast('Image uploaded successfully.')
                } catch (issue) {
                  setToast(issue instanceof Error ? issue.message : 'Upload failed.')
                }
              }} />
            </label>
            {uploadedUrl ? (
              <>
                <p className="pending-note wide">Uploaded URL ({storageMode}): <code>{uploadedUrl}</code></p>
                <div className="image-preview wide"><img src={resolveAssetUrl(uploadedUrl)} alt="Uploaded asset" /></div>
              </>
            ) : (
              <p className="pending-note wide">Uploads store to Supabase Storage when configured, or to the backend uploads folder during local development.</p>
            )}
          </div>
        </section>
      </div>
      <Toast message={toast} />
    </AdminShell>
  )
}

export function AccountSecurityPage() {
  const [toast, setToast] = useState('')
  const [error, setError] = useState('')
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const firstLoginChangeRequired = searchParams.get('required') === '1'

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setToast('')
    setError('')
    const form = new FormData(event.currentTarget)
    const currentPassword = String(form.get('current_password') ?? '')
    const newPassword = String(form.get('new_password') ?? '')
    const confirmPassword = String(form.get('confirm_password') ?? '')
    if (newPassword.length < 12) {
      setError('New password must contain at least 12 characters.')
      return
    }
    if (newPassword !== confirmPassword) {
      setError('New password and confirmation do not match.')
      return
    }
    try {
      await changeAdminPassword(currentPassword, newPassword)
      setToast('Password changed securely.')
      event.currentTarget.reset()
      if (firstLoginChangeRequired) {
        navigate('/admin/dashboard', { replace: true })
      }
    } catch (issue) {
      setError(issue instanceof Error ? issue.message : 'Password change failed.')
    }
  }

  return (
    <AdminShell title="Account and security" eyebrow="Owner access">
      <form className="settings-form" onSubmit={submit}>
        <section>
          <header>
            <p className="eyebrow">{firstLoginChangeRequired ? 'Required before access' : 'Password'}</p>
            <h2>{firstLoginChangeRequired ? 'Set your permanent password' : 'Change administrator password'}</h2>
          </header>
          <div className="settings-grid">
            <label className="wide">Current password<input name="current_password" type="password" autoComplete="current-password" required /></label>
            <label>New password<input name="new_password" type="password" autoComplete="new-password" required minLength={12} /></label>
            <label>Confirm new password<input name="confirm_password" type="password" autoComplete="new-password" required minLength={12} /></label>
          </div>
        </section>
        {error ? <p className="form-error" role="alert">{error}</p> : null}
        <div className="form-actions"><button className="copper-button" type="submit">Change password</button></div>
      </form>
      <Toast message={toast} />
    </AdminShell>
  )
}

export function AISettingsPage() {
  const status = useApi<Record<string, unknown>>(() => adminApi.aiStatus())
  const [toast, setToast] = useState('')
  const testConnection = async () => {
    try {
      const result = await adminApi.aiTest()
      setToast(`Connection verified: ${result.provider} / ${result.model}`)
    } catch (issue) {
      setToast(issue instanceof Error ? issue.message : 'AI connection test failed.')
    }
  }
  return (
    <AdminShell title="AI configuration" eyebrow="Hosted provider">
      {status.loading ? <EmptyState title="Checking provider status" text="Reading backend-only AI configuration." /> : status.error ? <EmptyState title="AI status unavailable" text={status.error} /> : (
        <>
          <div className="ai-notice"><p className="eyebrow">Backend configuration</p><h2>{status.data?.configured ? 'Hosted AI is configured.' : 'AI configuration is pending.'}</h2><p>API keys remain backend-only and are never displayed by this interface.</p></div>
          <section className="settings-form"><section><div className="settings-grid">
            <label>Provider<input value={String(status.data?.provider ?? 'not_configured')} readOnly /></label>
            <label>Model<input value={String(status.data?.model ?? 'not_configured')} readOnly /></label>
            <label>API key status<input value={status.data?.api_key_configured ? 'Configured' : 'Not configured'} readOnly /></label>
            <label>Product context<input value="Database records queried per request; vector RAG not configured" readOnly /></label>
          </div></section></section>
          <div className="form-actions"><button className="secondary-button" type="button" onClick={testConnection} disabled={!status.data?.configured}>Test connection</button></div>
        </>
      )}
      <Toast message={toast} />
    </AdminShell>
  )
}
