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
    imageAlt: 'Red profiled colour-coated metal roofing sheets; illustrative reference',
    sourceName: 'chris robert / Unsplash',
    sourceUrl: 'https://unsplash.com/photos/brown-wooden-wall-under-blue-sky-during-daytime-ms07HdgOZow',
    note: 'Illustrative reference · not OMKARA inventory',
  },
  {
    slug: 'tata-profile-sheets',
    name: 'TATA Profile Sheets',
    description: 'TATA-branded profiled roofing sheets. Confirm available profiles, thickness options and pricing before ordering.',
    image: '',
    imageAlt: 'TATA profile roofing sheet photograph pending verification',
    note: 'Verified TATA product photograph pending',
  },
  {
    slug: 'tile-indian-tile-sheets',
    name: 'Tile Profile / Indian Tile Sheets',
    description: 'Metal roofing sheets with a tile-style profile. Ask us to confirm available designs, colours and product details.',
    image: '',
    imageAlt: 'Metal tile-profile roofing sheet photograph pending verification',
    note: 'Verified metal tile-profile photograph pending',
  },
  {
    slug: 'linear-profile-sheets',
    name: 'Linear Profile Sheets',
    description: 'Linear-profile roofing sheets for projects that call for a clean, regular roof pattern. Confirm the available profile and finish.',
    image: '',
    imageAlt: 'Linear profile roofing sheet photograph pending verification',
    note: 'Verified linear-profile photograph pending',
  },
  {
    slug: 'upvc-sheets',
    name: 'UPVC Sheets',
    description: 'UPVC roofing sheets for building and roofing projects. Confirm product details and suitability for your application with our team.',
    image: '',
    imageAlt: 'UPVC roofing sheet photograph pending verification',
    note: 'Verified UPVC sheet photograph pending',
  },
  {
    slug: 'ms-pipes',
    name: 'MS Pipes',
    description: 'MS pipes for roofing structures and other fabrication requirements. Sizes, availability and pricing are confirmed on enquiry.',
    image: '',
    imageAlt: 'Square or rectangular mild-steel pipes photograph pending verification',
    note: 'Verified square or rectangular MS pipe photograph pending',
  },
  {
    slug: 'puf-roofing-sheets',
    name: 'PUF Roofing Sheets',
    description: 'PUF roofing sheets for projects requiring an insulated roofing product. Ask us to confirm construction, available options and suitability.',
    image: '',
    imageAlt: 'PUF insulated roofing panel photograph pending verification',
    note: 'Verified PUF panel photograph pending',
  },
  {
    slug: 'polycarbonate-sheets',
    name: 'Polycarbonate Sheets',
    description: 'Translucent polycarbonate sheets for roofing and daylighting applications. Confirm the available type and installation requirements.',
    image: '',
    imageAlt: 'Translucent polycarbonate roofing sheet photograph pending verification',
    note: 'Verified polycarbonate sheet photograph pending',
  },
  {
    slug: 'ventilator-fans',
    name: 'Ventilator Fans',
    description: 'Ventilator fans for roof ventilation. Ask us about available models and suitability for your building.',
    image: '/assets/products/roof-ventilator.jpg',
    imageAlt: 'Roof-mounted turbine ventilator on an industrial roof; illustrative reference',
    sourceName: 'Guille B / Unsplash',
    sourceUrl: 'https://unsplash.com/photos/a-roof-ventilator-on-top-of-a-building-under-construction-TiDbh0K2Is4',
    note: 'Illustrative reference · not OMKARA inventory',
  },
  {
    slug: 'zinc-and-aluminium-screws',
    name: 'Zinc and Aluminium Roofing Screws',
    description: 'Zinc and aluminium roofing screws for sheet fixing. Confirm the compatible fastener for your roofing material.',
    image: '',
    imageAlt: 'Zinc or aluminium roofing screw with washer photograph pending verification',
    note: 'Verified roofing fastener photograph pending',
  },
]

export const GALLERY_REFERENCES: ProductCategoryReference[] = [...CATEGORY_REFERENCES]
