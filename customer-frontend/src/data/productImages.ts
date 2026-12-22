const LOCAL_PRODUCT_IMAGES = import.meta.glob<string>(
  '../assets/products/*.{avif,gif,jpeg,jpg,png,webp}',
  { eager: true, import: 'default', query: '?url' },
)

function slugify(value: string): string {
  return value.toLowerCase().trim().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')
}

export function getLocalProductImage(categorySlug: string): string | undefined {
  const normalizedCategorySlug = slugify(categorySlug)
  const image = Object.entries(LOCAL_PRODUCT_IMAGES).find(([path]) => {
    const fileName = path.split('/').pop()?.replace(/\.[^.]+$/, '') || ''
    const normalizedName = slugify(fileName)
    return normalizedName === normalizedCategorySlug || normalizedName.startsWith(`${normalizedCategorySlug}-`)
  })
  return image?.[1]
}
