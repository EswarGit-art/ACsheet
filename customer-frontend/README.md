# React + TypeScript + Vite

## Search indexing

The customer deployment publishes `public/robots.txt` and `public/sitemap.xml`.
Only the customer-facing content pages are listed; product-detail URLs are
omitted because the published catalogue is loaded dynamically. Route metadata
and canonical URLs are updated in the browser, and product metadata uses the
public product response.

This project is a client-rendered Vite SPA. Vercel serves the same initial HTML
shell for each route, so crawlers must render the JavaScript to see route and
product metadata/content. For more reliable per-product indexing, a future
pre-rendering or server-rendering change would be needed. No framework
migration is part of this SEO change.

After deploying, open Google Search Console, add
`https://omkarasheet.vercel.app/` as a URL-prefix property, complete Google's
ownership verification, submit
`https://omkarasheet.vercel.app/sitemap.xml`, and inspect the homepage and
important public pages. Ownership verification and indexing requests must be
completed by the site owner; this code change does not perform them.

## Local product photography

Add customer-owned product photos to `src/assets/products/` using the matching
category slug as the filename, for example `colour-coated-roofing-sheets.jpg`.
The catalogue discovers supported image files at build time. Published product
photos from the admin catalogue take priority; a local category photo is used
when no admin photo is set, and cards show a designed fallback when neither is
available. Images keep their original proportions.

This template provides a minimal setup to get React working in Vite with HMR and some Oxlint rules.

Currently, two official plugins are available:

- [@vitejs/plugin-react](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react) uses [Oxc](https://oxc.rs)
- [@vitejs/plugin-react-swc](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react-swc) uses [SWC](https://swc.rs/)

## React Compiler

The React Compiler is not enabled on this template because of its impact on dev & build performances. To add it, see [this documentation](https://react.dev/learn/react-compiler/installation).

## Expanding the Oxlint configuration

If you are developing a production application, we recommend enabling type-aware lint rules by installing `tsrs` and editing `.oxlintrc.json`:

```json
{
  "$schema": "./node_modules/oxlint/configuration_schema.json",
  "plugins": ["react", "typescript", "oxc"],
  "options": {
    "typeAware": true
  },
  "rules": {
    "react/rules-of-hooks": "error",
    "react/only-export-components": ["warn", { "allowConstantExport": true }]
  }
}
```

See the [Oxlint rules documentation](https://oxc.rs/docs/guide/usage/linter/rules) for the full list of rules and categories.
