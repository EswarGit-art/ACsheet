import { useEffect } from 'react'

const SITE_URL = 'https://omkarasheet.vercel.app'
const DEFAULT_IMAGE = `${SITE_URL}/assets/business/omkara-logo.jpeg`

export type PageMetadataProps = {
  title: string
  description: string
  canonicalPath: string
  robots?: 'index, follow' | 'noindex, follow' | 'noindex, nofollow'
  image?: string
}

function setMeta(attribute: 'name' | 'property', key: string, value: string) {
  let element = document.head.querySelector<HTMLMetaElement>(`meta[${attribute}="${key}"]`)
  if (!element) {
    element = document.createElement('meta')
    element.setAttribute(attribute, key)
    document.head.append(element)
  }
  element.content = value
}

export function PageMetadata({
  title,
  description,
  canonicalPath,
  robots = 'index, follow',
  image = DEFAULT_IMAGE,
}: PageMetadataProps) {
  useEffect(() => {
    const canonicalUrl = new URL(canonicalPath, SITE_URL).href
    const imageUrl = new URL(image, SITE_URL).href

    document.title = title
    setMeta('name', 'description', description)
    setMeta('name', 'robots', robots)
    setMeta('property', 'og:title', title)
    setMeta('property', 'og:description', description)
    setMeta('property', 'og:url', canonicalUrl)
    setMeta('property', 'og:image', imageUrl)
    setMeta('name', 'twitter:title', title)
    setMeta('name', 'twitter:description', description)
    setMeta('name', 'twitter:image', imageUrl)

    let canonical = document.head.querySelector<HTMLLinkElement>('link[rel="canonical"]')
    if (!canonical) {
      canonical = document.createElement('link')
      canonical.rel = 'canonical'
      document.head.append(canonical)
    }
    canonical.href = canonicalUrl
  }, [title, description, canonicalPath, robots, image])

  return null
}
