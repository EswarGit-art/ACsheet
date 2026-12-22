export type ProductCategoryReference = {
  slug: string
  name: string
  description: string
  image: string
  imageAlt: string
  sourceName?: string
  sourceUrl?: string
  note: string
}

export const OFFICIAL_BRANDS = ['TATA', 'JSW Steel', 'Jindal Steel', 'Colour Shine', 'Tiger Brand']

export const CATEGORY_REFERENCES: ProductCategoryReference[] = [
  {
    slug: 'colour-coated-roofing-sheets',
    name: 'Colour Coated Roofing Sheets',
    description: 'Colour-coated metal roofing sheets in available profiles and colours. Confirm the current options, thickness and price for your project.',
    image: '/assets/products/color-coated-profile.jpg',
    imageAlt: 'Profiled colour coated metal roofing sheets; illustrative reference',
    sourceName: 'chris robert / Unsplash',
    sourceUrl: 'https://unsplash.com/photos/brown-wooden-wall-under-blue-sky-during-daytime-ms07HdgOZow',
    note: 'Illustrative reference · not OMKARA inventory',
  },
  {
    slug: 'tata-profile-sheets',
    name: 'TATA Profile Sheets',
    description: 'TATA-branded profiled roofing sheets. Confirm available profiles, thickness options and pricing before ordering.',
    image: '/assets/products/illustrations/tata-profile.svg',
    imageAlt: 'Technical trapezoidal steel sheet profile diagram',
    note: 'Technical profile diagram · owner photos pending',
  },
  {
    slug: 'tile-indian-tile-sheets',
    name: 'Tile Profile / Indian Tile Sheets',
    description: 'Metal roofing sheets with a tile-style profile. Ask us to confirm available designs, colours and product details.',
    image: '/assets/products/illustrations/tile-profile.svg',
    imageAlt: 'Technical Indian tile metal roofing sheet diagram',
    note: 'Technical profile diagram · owner photos pending',
  },
  {
    slug: 'linear-profile-sheets',
    name: 'Linear Profile Sheets',
    description: 'Linear-profile roofing sheets for projects that call for a clean, regular roof pattern. Confirm the available profile and finish.',
    image: '/assets/products/illustrations/linear-profile.svg',
    imageAlt: 'Technical linear standing-seam profile sheet diagram',
    note: 'Technical profile diagram · owner photos pending',
  },
  {
    slug: 'upvc-sheets',
    name: 'UPVC Sheets',
    description: 'UPVC roofing sheets for building and roofing projects. Confirm product details and suitability for your application with our team.',
    image: '/assets/products/illustrations/upvc-sheet.svg',
    imageAlt: 'Technical UPVC corrugated roofing sheet diagram',
    note: 'Technical profile diagram · owner photos pending',
  },
  {
    slug: 'ms-pipes',
    name: 'MS Pipes',
    description: 'MS pipes for roofing structures and other fabrication requirements. Sizes, availability and pricing are confirmed on enquiry.',
    image: '/assets/products/ms-steel-pipes.jpg',
    imageAlt: 'Stacked steel pipes; illustrative reference',
    sourceName: 'the blowup / Unsplash',
    sourceUrl: 'https://unsplash.com/photos/gray-plastic-cups-on-wooden-table-lqx_D7xIZ2o',
    note: 'Illustrative reference · not OMKARA inventory',
  },
  {
    slug: 'puf-roofing-sheets',
    name: 'PUF Roofing Sheets',
    description: 'PUF roofing sheets for projects requiring an insulated roofing product. Ask us to confirm construction, available options and suitability.',
    image: '/assets/products/illustrations/puf-panel.svg',
    imageAlt: 'Technical PUF insulated sandwich roof panel cross-section diagram',
    note: 'Technical cross-section · owner photos pending',
  },
  {
    slug: 'polycarbonate-sheets',
    name: 'Polycarbonate Sheets',
    description: 'Translucent polycarbonate sheets for roofing and daylighting applications. Confirm the available type and installation requirements.',
    image: '/assets/products/illustrations/polycarbonate-sheet.svg',
    imageAlt: 'Technical polycarbonate daylight sheet diagram',
    note: 'Technical profile diagram · owner photos pending',
  },
  {
    slug: 'ventilator-fans',
    name: 'Ventilator Fans',
    description: 'Ventilator fans for roof ventilation. Ask us about available models and suitability for your building.',
    image: '/assets/products/roof-ventilator.jpg',
    imageAlt: 'Roof-mounted turbine ventilator; illustrative reference',
    sourceName: 'Guille B / Unsplash',
    sourceUrl: 'https://unsplash.com/photos/a-roof-ventilator-on-top-of-a-building-under-construction-TiDbh0K2Is4',
    note: 'Illustrative reference · not OMKARA inventory',
  },
  {
    slug: 'zinc-and-aluminium-screws',
    name: 'Zinc and Aluminium Roofing Screws',
    description: 'Zinc and aluminium roofing screws for sheet fixing. Confirm the compatible fastener for your roofing material.',
    image: '/assets/products/roofing-screw-reference.jpg',
    imageAlt: 'Metal roofing screw fastener; illustrative reference',
    sourceName: 'FlyD / Unsplash',
    sourceUrl: 'https://unsplash.com/photos/silver-screw-on-white-table-b-x9iFcCkb8',
    note: 'Fastener reference · not OMKARA inventory',
  },
]

export const GALLERY_REFERENCES: ProductCategoryReference[] = [
  ...CATEGORY_REFERENCES,
  {
    slug: 'roof-tile-surface-reference',
    name: 'Roof Tile Surface Reference',
    description: 'Architectural roof-tile surface reference only; not a metal sheet stock photo.',
    image: '/assets/products/tile-profile-reference.jpg',
    imageAlt: 'Dark grey roof tiles; licensed illustrative reference',
    sourceName: 'Michael Jasmund / Unsplash',
    sourceUrl: 'https://unsplash.com/photos/dark-grey-roof-tiles-pattern-m_vEaZizd2s',
    note: 'Roof-tile surface · not sheet stock',
  },
]
