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
- `_cv/cv.tex`: the CV. `bin/build_cv.py` compiles it into `/assets/pdf/Kyriakos_CV.pdf`, and `bin/cv_from_latex.py` turns it into the `/cv/` page.
- `_layouts/`, `_includes/`, `_sass/`, `_plugins/`: theme templates, styles, and Jekyll plugins.
- `bin/`: build and maintenance scripts.

### Browser features

The pages use a few newer browser features. Each is an enhancement: a browser without it shows the page as before.

- **Page transitions:** moving between pages cross-fades the content while the navbar stays still (cross-document view transitions, `@view-transition` in `_sass/_modern.scss`). Switching the theme reveals the new one as a circle from the toggle button (`toggleThemeFromButton` in `_includes/scripts/theme.js`). Both are off with the system's reduced-motion setting.
- **Instant navigation:** hovering or pressing a link to another page of the site prerenders it (Speculation Rules, in `_layouts/default.liquid`).
- **Reading progress:** the bar under the navbar is a CSS scroll-driven animation, with a small script fallback (`_includes/scripts/progressBar.liquid`).
- **Layout:** publication entries adapt to the list's width with a container query, the BibTeX panel opens to its natural height (`interpolate-size`), and headings and paragraphs avoid lone last words (`text-wrap`).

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
python bin/cv_from_latex.py _cv/cv.tex _data/cv_tex.json
bundle exec jekyll serve --livereload
```

For the pre-commit hook (Prettier and ESLint on staged files), also run `npm ci` once (Node 24).

### Building the CV

`python bin/build_cv.py` compiles `_cv/cv.tex` into `_cv/cv.pdf`, copies it to `assets/pdf/Kyriakos_CV.pdf` and regenerates the `/cv/` page data, so a running local site shows both. With `--watch` it rebuilds on every save of a file in `_cv/`; keep the PDF open in a viewer that reloads changed files, such as SumatraPDF or VS Code. Adobe Reader locks the file and makes rebuilds fail.

It uses an installed TeX Live or MiKTeX if there is one, and otherwise Docker with TeX Live's official image, `texlive/texlive`, which the deploy workflow uses too (Docker Desktop must be running; the first build downloads about 2.7 GB). LaTeX errors are printed with their line in `cv.tex`; `--verbose` shows LaTeX's full output.

## Deployment

Pushing to `master` runs `.github/workflows/deploy.yml`, which:

1. compiles `_cv/cv.tex` into the CV PDF with `bin/build_cv.py` (cached until `_cv/` changes) and generates the `/cv/` page data from it,
2. builds the site with `JEKYLL_ENV=production bundle exec jekyll build`,
3. purges unused CSS and inlines each page's critical CSS (`bin/inline-critical-css.mjs`),
4. adds a strict `script-src` to each page's Content-Security-Policy (`bin/csp-hashes.mjs`, see below),
5. publishes `_site/` to the `gh-pages` branch. On pull requests it skips this and uploads the built site as an artifact instead.

The workflow only runs when a path that affects the built site changes. GitHub Pages serves `gh-pages` at kpsarakis.com behind Cloudflare.

### Response headers

GitHub Pages can't set response headers, so Cloudflare adds them. They live in the Cloudflare dashboard, not in this repository:

- **SSL/TLS → Edge Certificates → HSTS:** `Strict-Transport-Security: max-age=31536000`, with the No-Sniff option on (`X-Content-Type-Options: nosniff`). Subdomains and preload are off.
- **Rules → Transform Rules → Response Header Transform Rule** on all requests, setting:
  - `Content-Security-Policy: frame-ancestors 'self'` (`'self'`, not `'none'`: `/cv/` embeds the CV PDF in an iframe),
  - `Permissions-Policy: camera=(), microphone=(), geolocation=()`,
  - `Referrer-Policy: strict-origin-when-cross-origin`.

The rest of the CSP (`upgrade-insecure-requests`, `object-src`, `base-uri`, `form-action`) is a `<meta>` tag in `_includes/metadata.liquid`. After the build, `bin/csp-hashes.mjs` adds `script-src` to it, page by page: `'self'`, the SHA-256 hash of each inline `<script>` as served, the URL of any third-party script the page loads, and Cloudflare's Web Analytics beacon, which Cloudflare adds at the edge. Anything else is blocked, including inline event handlers (`onclick="..."`) and `javascript:` URLs; the script fails the build if a page has one, so write handlers in a script file with `addEventListener`. A local `jekyll serve` doesn't run it, so check script changes in a pull request's built site or with a production build. Cloudflare's Bot Fight Mode also adds an inline bot-detection script that changes on every response, so no hash can allow it: the browser console shows it as blocked on every page. That is expected and harmless; Cloudflare only uses the result in custom WAF rules.

HSTS matters during an origin certificate reissue (see Checks): while the Cloudflare proxy is off and GitHub is still provisioning the certificate, returning visitors get a certificate error instead of falling back to HTTP. Do the reissue quickly.

## Routine updates

- **Citations:** the weekly `update_citation.yml` workflow refreshes the Scopus and OpenAlex totals in `_data/total_citations.yml`, then redeploys the site. Scopus uses an Elsevier API key stored as the `SCOPUS_API_KEY` repository secret. Google Scholar blocks GitHub's runners, so its per-paper counts in `_data/citations.yml` and its totals are updated by running the script locally: `pip install -r requirements.txt`, then `python bin/update_citations.py` (set `SCOPUS_API_KEY` to include Scopus). ResearchGate has no API, so its totals are updated by hand.
- **New paper:** add a BibTeX entry with `abbr`, `pdf`, and `google_scholar_id`.
- **CV:** edit `_cv/cv.tex`, check it with `python bin/build_cv.py --watch`, and push. Write jobs, degrees and teaching with the `\cvjob`, `\cvteaching` and `\cvdegree` commands defined at the top of the file; other sections can use itemize lists and plain paragraphs. The PDF and the `/cv/` page both update, and "Last updated" shows the date of the last commit to `_cv/`. If `bin/cv_from_latex.py` meets something it can't put on the web page, the build fails and names the line. The web page links to Publications instead of repeating that section.

## Checks

GitHub Actions also run:

- Prettier and ESLint on every push and pull request,
- a link check on the repository (on push) and on the deployed site (after each deploy),
- a daily check that the GitHub Pages origin certificate behind Cloudflare isn't about to expire; on failure, the log lists the steps to reissue it,
- an axe accessibility audit, on manual trigger.

Dependabot (`.github/dependabot.yml`) opens monthly update PRs for GitHub Actions, gems, and npm packages. Gem versions are pinned in `Gemfile.lock` (Bundler 2.6, the version Ruby 3.4 ships), so every build uses the gems the last update was tested with; Dependabot's PRs update the lock and build the site before you merge.

`INSTALL.md`, `CUSTOMIZE.md`, and `FAQ.md` are upstream al-folio docs kept for reference; they may not match this repository.

## License

The code is under the MIT license inherited from al-folio; see [LICENSE](LICENSE).
