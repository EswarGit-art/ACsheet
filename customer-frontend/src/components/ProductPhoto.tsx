import { useState } from 'react'
import { resolveAssetUrl } from '../services/api'
import { ProductPhotoFallback } from './ProductPhotoFallback'

export function ProductPhoto({ src, alt, label }: { src?: string; alt: string; label: string }) {
  const resolvedSrc = src ? resolveAssetUrl(src) : ''
  const [failedSrc, setFailedSrc] = useState('')
  const imageSrc = resolvedSrc && resolvedSrc !== failedSrc ? resolvedSrc : ''

  if (!imageSrc) return <ProductPhotoFallback label={label} />

  return (
    <img
      src={imageSrc}
      alt={alt}
      loading="lazy"
      decoding="async"
      onError={() => setFailedSrc(imageSrc)}
    />
  )
}
