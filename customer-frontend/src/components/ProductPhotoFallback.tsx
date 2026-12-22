export function ProductPhotoFallback({ label = 'this product' }: { label?: string }) {
  return (
    <div className="product-photo-fallback" role="img" aria-label={`Photo not yet available for ${label}`}>
      <span>OMKARA STEEL ROOFING</span>
      <strong>Product photo coming soon</strong>
      <small>Ask us for verified product details</small>
    </div>
  )
}
