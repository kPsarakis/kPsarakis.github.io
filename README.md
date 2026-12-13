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
- `_cv/cv.tex`: the CV. The deploy workflow compiles it into `/assets/pdf/Kyriakos_CV.pdf` and `bin/cv_from_latex.py` turns it into the `/cv/` page.
- `_layouts/`, `_includes/`, `_sass/`, `_plugins/`: theme templates, styles, and Jekyll plugins.
- `bin/`: build and maintenance scripts.

Page front matter supports `meta_description`, which sets the search and link-preview description without rendering a visible subtitle (`description` does both).

## Running locally

With Docker:

```bash
docker compose up
```

The site is served at <http://localhost:8080> and rebuilds on change.

Without Docker (Ruby 3.3, Python 3.13):

```bash
bundle install
pip install -r requirements.txt
python bin/cv_from_latex.py _cv/cv.tex _data/cv_tex.json
bundle exec jekyll serve --livereload
```

For the pre-commit hook (Prettier and ESLint on staged files), also run `npm ci` once.

Rerun `cv_from_latex.py` after editing `_cv/cv.tex` (Docker runs it on start). The CV PDF is only compiled in CI; to build it locally, run `latexmk -pdf cv.tex` in `_cv/` with a TeX Live install.

## Deployment

Pushing to `master` runs `.github/workflows/deploy.yml`, which:

1. compiles `_cv/cv.tex` into the CV PDF (cached until a file in `_cv/` changes) and generates the `/cv/` page data from it,
2. builds the site with `JEKYLL_ENV=production bundle exec jekyll build`,
3. purges unused CSS and inlines each page's critical CSS (`bin/inline-critical-css.mjs`),
4. publishes `_site/` to the `gh-pages` branch. On pull requests it skips this and uploads the built site as an artifact instead.

The workflow only runs when a path that affects the built site changes. GitHub Pages serves `gh-pages` at kpsarakis.com behind Cloudflare.

## Routine updates

- **Citations:** the weekly `update_citation.yml` workflow refreshes the Scopus and OpenAlex totals in `_data/total_citations.yml`, then redeploys the site. Scopus uses an Elsevier API key stored as the `SCOPUS_API_KEY` repository secret. Google Scholar blocks GitHub's runners, so its per-paper counts in `_data/citations.yml` and its totals are updated by running the script locally: `pip install -r requirements.txt`, then `python bin/update_citations.py` (set `SCOPUS_API_KEY` to include Scopus). ResearchGate has no API, so its totals are updated by hand.
- **New paper:** add a BibTeX entry with `abbr`, `pdf`, and `google_scholar_id`.
- **CV:** edit `_cv/cv.tex` and push. Write jobs, degrees and teaching with the `\cvjob`, `\cvteaching` and `\cvdegree` commands defined at the top of the file; other sections can use itemize lists and plain paragraphs. The PDF and the `/cv/` page both update, and "Last updated" shows the date of the last commit to `_cv/`. If `bin/cv_from_latex.py` meets something it can't put on the web page, the build fails and names the line. The web page links to Publications instead of repeating that section.

## Checks

GitHub Actions also run:

- Prettier and ESLint on every push and pull request,
- a link check on the repository (on push) and on the deployed site (after each deploy),
- a daily check that the GitHub Pages origin certificate behind Cloudflare isn't about to expire; on failure, the log lists the steps to reissue it,
- an axe accessibility audit, on manual trigger.

`INSTALL.md`, `CUSTOMIZE.md`, and `FAQ.md` are upstream al-folio docs kept for reference; they may not match this repository.

## License

The code is under the MIT license inherited from al-folio; see [LICENSE](LICENSE).
