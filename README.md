# kpsarakis.com

Source for my personal website, [kpsarakis.com](https://kpsarakis.com): about, publications, teaching, and CV.

The site is built with [Jekyll](https://jekyllrb.com/) and started as a fork of [al-folio](https://github.com/alshedivat/al-folio). It has since diverged too far to merge upstream (Bootstrap 5 migration, MDB dropped, custom styling, per-page critical CSS, …). Treat al-folio as a source of ideas only: port individual changes by hand instead of merging or rebasing.

## Repository layout

- `_pages/`: top-level pages. Template pages that aren't used (blog, news, people, repositories, dropdown) are kept but listed under `exclude` in `_config.yml`.
- `_bibliography/papers.bib`: the Publications page. Only published papers go here; preprints stay on Google Scholar. `google_scholar_id` links an entry to its citation count.
- `_data/citations.yml`: per-paper Google Scholar citation counts.
- `_data/total_citations.yml`: citation totals and h-index from Google Scholar, Scopus, OpenAlex, and ResearchGate.
- `_data/socials.yml`: social and research-profile links.
- `_projects/`: project pages.
- `assets/pdf/Kyriakos_CV.pdf`: the CV embedded on `/cv/`.
- `_layouts/`, `_includes/`, `_sass/`, `_plugins/`: theme templates, styles, and Jekyll plugins.
- `bin/`: build and maintenance scripts.

Page front matter supports `meta_description`, which sets the search and link-preview description without rendering a visible subtitle (`description` does both).

## Running locally

With Docker:

```bash
docker compose up
```

The site is served at <http://localhost:8080> and rebuilds on change.

Without Docker (Ruby 3.4, Python 3.13):

```bash
bundle install
pip install -r requirements.txt
bundle exec jekyll serve --livereload
```

For the pre-commit hook (Prettier and ESLint on staged files), also run `npm ci` once (Node 24).

## Deployment

Pushing to `master` runs `.github/workflows/deploy.yml`, which:

1. builds the site with `JEKYLL_ENV=production bundle exec jekyll build`,
2. purges unused CSS and inlines each page's critical CSS (`bin/inline-critical-css.mjs`),
3. publishes `_site/` to the `gh-pages` branch.

The workflow only runs when a path that affects the built site changes. GitHub Pages serves `gh-pages` at kpsarakis.com behind Cloudflare.

### Response headers

GitHub Pages can't set response headers, so Cloudflare adds them. They live in the Cloudflare dashboard, not in this repository:

- **SSL/TLS → Edge Certificates → HSTS:** `Strict-Transport-Security: max-age=31536000`, with the No-Sniff option on (`X-Content-Type-Options: nosniff`). Subdomains and preload are off.
- **Rules → Transform Rules → Response Header Transform Rule** on all requests, setting:
  - `Content-Security-Policy: frame-ancestors 'self'` (`'self'`, not `'none'`: `/cv/` embeds the CV PDF in an iframe),
  - `Permissions-Policy: camera=(), microphone=(), geolocation=()`,
  - `Referrer-Policy: strict-origin-when-cross-origin`.

The rest of the CSP (`upgrade-insecure-requests`, `object-src`, `base-uri`, `form-action`) is a `<meta>` tag in `_includes/metadata.liquid`.

HSTS matters during an origin certificate reissue (see Checks): while the Cloudflare proxy is off and GitHub is still provisioning the certificate, returning visitors get a certificate error instead of falling back to HTTP. Do the reissue quickly.

## Routine updates

- **Citations:** the weekly `update_citation.yml` workflow refreshes the Scopus and OpenAlex totals in `_data/total_citations.yml`, then redeploys the site. Scopus uses an Elsevier API key stored as the `SCOPUS_API_KEY` repository secret. Google Scholar blocks GitHub's runners, so its per-paper counts in `_data/citations.yml` and its totals are updated by running the script locally: `pip install -r requirements.txt`, then `python bin/update_citations.py` (set `SCOPUS_API_KEY` to include Scopus). ResearchGate has no API, so its totals are updated by hand.
- **New paper:** add a BibTeX entry with `abbr`, `pdf`, and `google_scholar_id`.
- **CV:** replace `assets/pdf/Kyriakos_CV.pdf`.

## Checks

GitHub Actions also run:

- Prettier and ESLint on every push and pull request,
- a link check on the repository (on push) and on the deployed site (after each deploy),
- a daily check that the GitHub Pages origin certificate behind Cloudflare isn't about to expire; on failure, the log lists the steps to reissue it,
- an axe accessibility audit, on manual trigger.

Dependabot (`.github/dependabot.yml`) opens monthly update PRs for GitHub Actions, gems, and npm packages.

`INSTALL.md`, `CUSTOMIZE.md`, and `FAQ.md` are upstream al-folio docs kept for reference; they may not match this repository.

## License

The code is under the MIT license inherited from al-folio; see [LICENSE](LICENSE).
