# JustVoxel website

Static product website for https://justvoxel.org. The build publishes product documentation from the canonical JustVoxel repository and release notes from GitHub. The site has no backend or browser-side API requests. Appliance development remains in [justvoxel](https://github.com/home-server-project/justvoxel).

## Local preview and build

The homepage is ordinary static HTML. The CI builder generates the complete site in a new output directory, including `/docs/`, `/install/`, `/editions/`, `/releases/`, and `sitemap.xml`. Use Python 3.12 or newer, GitHub CLI, and an unmodified checkout of the public product repository's `main` branch.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r scripts/requirements.txt
python -m unittest discover -s scripts -p 'test_*.py'
gh api --paginate --slurp "repos/home-server-project/justvoxel/releases?per_page=100" > releases.json
python scripts/build-install-guide.py \
  --source-root /path/to/justvoxel \
  --revision "$(git -C /path/to/justvoxel rev-parse HEAD)" \
  --releases-json releases.json \
  --output _site
python -m http.server 8000 --directory _site
```

Visit http://localhost:8000/ for the homepage, http://localhost:8000/docs/ for documentation, and http://localhost:8000/releases/ for release history. Document and release navigation works without JavaScript. JavaScript highlights the active section while scrolling and adds keyboard controls to the screenshot gallery.

## Homepage translations

The homepage uses a single [index.html](index.html) with English copy for browsers that cannot load a translation. [i18n.js](i18n.js) uses the browser's language preferences on the first visit. The globe menu saves an explicit choice in local storage when available. Documentation, installation, edition, and release pages are synchronized separately.

- When changing homepage copy, update its English text or attribute in [index.html](index.html) and the matching key in [locales/en.json](locales/en.json). Update that key in each of the other 20 dictionaries. Use the same keys in every dictionary and keep brand names, software identifiers, and technical values consistent with the product.
- Bind new copy with `data-i18n` for direct text nodes or `data-i18n-alt`, `data-i18n-aria-label`, or `data-i18n-content` for attributes. Separate keys with spaces when direct text nodes are split by markup, in the order the text appears. Keep the markup in HTML. Screenshot links use `data-gallery-title-key` and an English `data-gallery-title` for the gallery title. Keep the `{title}` placeholder in `shots.enlarge` for the localized accessible label.
- The artifact builder checks the locale inventory and verifies that every dictionary has exactly the homepage's bound keys, with nonempty string values. The Python tests also cover publication and link behavior. The standalone JavaScript tests use Node's built-in runner.

```bash
node --test scripts/test_homepage_i18n.cjs
```

## Content and assets

- `CATEGORIES` in [the site builder](scripts/build-install-guide.py) defines the public documentation allowlist, display names, and routes. The builder renders those files from the same upstream commit and copies repository-relative images referenced by the rendered Markdown. The canonical README, development documentation, and other repository files remain on GitHub. The ISO is hosted on SourceForge.
- The release snapshot is an array of API response pages. The site shows published releases by publication date, labels prereleases, and gives each tag a permanent page. Release notes render the full Markdown body, including its original image tags and digests.
- Screenshots supplied by the project owner on December 13, 2026. `storage-network.webp` and `remote-access.webp` have irreversible opaque redactions for deployment-specific identifiers. Original unsanitized screenshots are not included in this repository package.
- `assets/logo.png` is a 28x28 crop of the actual JustVoxel UI mark from the supplied setup screenshot, used at native size for the local preview. The approved preview uses this mark. An optional future logo improvement can use the official original from `justvoxel/docs/images/justvoxel-logo.png` (blob 3221ef7b0e8865242c920325137332e95089da2d), resized/cropped as appropriate for the small brand mark. The build environment could not download the binary original.

## Deployment

The included `.github/workflows/deploy.yml` is the only publishing workflow. In the website repository, open Settings > Pages and select **GitHub Actions** as the source. Use the workflow's manual dispatch for the initial deployment once Pages is enabled. The workflow runs on pushes to `main`, manual dispatches on `main`, and at minute 17 every six hours (UTC). Scheduled runs may be delayed by GitHub; public-repository schedules can be disabled after 60 days without repository activity.

Each run takes one read-only checkout of the product repository's `main` branch, runs the unit tests, and retrieves every release API page with the workflow's read-only token. The builder records the checkout's exact commit on each document page, generates the sitemap, and checks local page links, heading fragments, and referenced assets before the workflow uploads the artifact. If checkout, release retrieval, rendering, or validation fails, the previous successful publication stays live. Generated HTML and release snapshots stay out of version control. The deployment job has only the Pages and OIDC permissions.

Verify `justvoxel.org` in the GitHub organization Pages settings first; use GitHub's generated TXT record and retain it. Configure the custom domain in the website repository's Pages settings, add DNS at the domain provider, and enable Enforce HTTPS after the certificate is available. The existing `CNAME` file is informational only: GitHub ignores it when deploying with a custom Actions workflow. Follow [GitHub's custom-domain guide](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/managing-a-custom-domain-for-your-github-pages-site) and [custom-workflow guide](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages). Check both the apex and `www` after propagation.

The ISO is linked, not embedded or mirrored. Refresh screenshots and feature descriptions as the product changes. The homepage otherwise remains independent of installer-guide updates.
