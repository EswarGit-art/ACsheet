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

export const CATEGORY_REFERENCES: ProductCategoryReference[] = [
  {
    slug: 'colour-coated-roofing-sheets',
    name: 'Colour Coated Roofing Sheets',
    description: 'Pre-painted galvanized and galvalume profiled metal sheets for industrial, commercial, and residential roofing.',
    image: '/assets/products/color-coated-profile.jpg',
    imageAlt: 'Profiled colour coated metal roofing sheets; illustrative reference',
    sourceName: 'chris robert / Unsplash',
    sourceUrl: 'https://unsplash.com/photos/brown-wooden-wall-under-blue-sky-during-daytime-ms07HdgOZow',
    note: 'Illustrative reference · not OMKARA inventory',
  },
  {
    slug: 'tata-profile-sheets',
    name: 'Tata Profile Sheets',
    description: 'Trapezoidal steel roofing profiles. Brand availability, gauge, and pricing are shown when verified in the catalogue.',
    image: '/assets/products/illustrations/tata-profile.svg',
    imageAlt: 'Technical trapezoidal steel sheet profile diagram',
    note: 'Technical profile diagram · owner photos pending',
  },
  {
    slug: 'tile-indian-tile-sheets',
    name: 'Tile / Indian Tile Sheets',
    description: 'Stepped-wave metal roofing sheets crafted to combine traditional tile aesthetics with steel durability.',
    image: '/assets/products/illustrations/tile-profile.svg',
    imageAlt: 'Technical Indian tile metal roofing sheet diagram',
    note: 'Technical profile diagram · owner photos pending',
  },
  {
    slug: 'linear-profile-sheets',
    name: 'Linear Profile Sheets',
    description: 'Clean architectural standing-rib roofing and cladding profiles for modern warehouses and commercial facades.',
    image: '/assets/products/illustrations/linear-profile.svg',
    imageAlt: 'Technical linear standing-seam profile sheet diagram',
    note: 'Technical profile diagram · owner photos pending',
  },
  {
    slug: 'upvc-sheets',
    name: 'UPVC Sheets',
    description: 'Corrosion-resistant, heat-insulated UPVC roofing sheets suited for coastal, chemical, and industrial sheds.',
    image: '/assets/products/illustrations/upvc-sheet.svg',
    imageAlt: 'Technical UPVC corrugated roofing sheet diagram',
    note: 'Technical profile diagram · owner photos pending',
  },
  {
    slug: 'ms-pipes',
    name: 'MS Pipes',
    description: 'Mild steel structural tubes and purlin pipes for roof trusses, rafters, and shed framing.',
    image: '/assets/products/ms-steel-pipes.jpg',
    imageAlt: 'Stacked steel pipes; illustrative reference',
    sourceName: 'the blowup / Unsplash',
    sourceUrl: 'https://unsplash.com/photos/gray-plastic-cups-on-wooden-table-lqx_D7xIZ2o',
    note: 'Illustrative reference · not OMKARA inventory',
  },
  {
    slug: 'puf-roofing-sheets',
    name: 'PUF Roofing Sheets',
    description: 'Polyurethane-foam insulated sandwich roof panels engineered for thermal and acoustic efficiency.',
    image: '/assets/products/illustrations/puf-panel.svg',
    imageAlt: 'Technical PUF insulated sandwich roof panel cross-section diagram',
    note: 'Technical cross-section · owner photos pending',
  },
  {
    slug: 'polycarbonate-sheets',
    name: 'Polycarbonate Sheets',
    description: 'UV-protected translucent skylight and daylighting sheets for industrial sheds, pergolas, and canopies.',
    image: '/assets/products/illustrations/polycarbonate-sheet.svg',
    imageAlt: 'Technical polycarbonate daylight sheet diagram',
    note: 'Technical profile diagram · owner photos pending',
  },
  {
    slug: 'ventilator-fans',
    name: 'Ventilator Fans',
    description: 'Wind-driven industrial roof turbine ventilators for continuous hot-air extraction without electricity.',
    image: '/assets/products/roof-ventilator.jpg',
    imageAlt: 'Roof-mounted turbine ventilator; illustrative reference',
    sourceName: 'Guille B / Unsplash',
    sourceUrl: 'https://unsplash.com/photos/a-roof-ventilator-on-top-of-a-building-under-construction-TiDbh0K2Is4',
    note: 'Illustrative reference · not OMKARA inventory',
  },
  {
    slug: 'zinc-and-aluminium-screws',
    name: 'Zinc and Aluminium Screws',
    description: 'Self-drilling roofing fasteners with EPDM sealing washers in zinc and aluminium coatings.',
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
