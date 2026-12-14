# JustVoxel website

Static product website for https://justvoxel.org. No runtime dependencies, CDN scripts, analytics or backend. A small build-time workflow renders the canonical installation guide and edition details. Website source only; appliance development remains in [justvoxel](https://github.com/home-server-project/justvoxel).

## Local preview and build

The homepage is ordinary static HTML. The complete site, including `/install/` and `/editions/`, is generated into `_site` by the same builder used in CI. Use an existing clone of the public product repository with its `main` branch checked out and Python 3.12 or newer:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r scripts/requirements.txt
python -m unittest discover -s scripts -p 'test_*.py'
python scripts/build-install-guide.py \
  --source-dir /path/to/justvoxel/docs \
  --revision "$(git -C /path/to/justvoxel rev-parse HEAD)" \
  --output _site
python -m http.server 8000 --directory _site
```

Use an unmodified upstream checkout. The output directory must not already exist. Visit http://localhost:8000/, http://localhost:8000/install/ and http://localhost:8000/editions/. Both documentation pages highlight the active section while scrolling. Screenshot gallery has keyboard navigation and normal image links when JavaScript is disabled.

## Content and assets

- Product facts and download target come from the [canonical README](https://github.com/home-server-project/justvoxel/blob/main/README.md) and [installer guide](https://github.com/home-server-project/justvoxel/blob/main/docs/INSTALLER.md), reviewed December 13, 2026. The installation guide and [edition details](https://github.com/home-server-project/justvoxel/blob/main/docs/VARIANTS.md) are generated directly from canonical Markdown; the other documentation and release history are linked rather than duplicated. The ISO is hosted on SourceForge.
- Screenshots supplied by the project owner on December 13, 2026. `storage-network.webp` and `remote-access.webp` have irreversible opaque redactions for deployment-specific identifiers. Original unsanitized screenshots are not included in this repository package.
- `assets/logo.png` is a 28x28 crop of the actual JustVoxel UI mark from the supplied setup screenshot, used at native size for the local preview. The approved preview uses this mark. An optional future logo improvement can use the official original from `justvoxel/docs/images/justvoxel-logo.png` (blob 3221ef7b0e8865242c920325137332e95089da2d), resized/cropped as appropriate for the small brand mark. The build environment could not download the binary original.

## Deployment

The included `.github/workflows/deploy.yml` is the only publishing workflow. In the website repository, open Settings > Pages and select **GitHub Actions** as the source. Use the workflow's manual dispatch for the initial deployment once Pages is enabled. The workflow runs on pushes to `main`, manual dispatches on `main`, and at minute 17 every six hours (UTC). Scheduled runs may be delayed by GitHub; public-repository schedules can be disabled after 60 days without repository activity.

Each run checks out the website and retrieves `docs/INSTALLER.md` and `docs/VARIANTS.md` from the product repository's `main` branch using a read-only checkout. It runs unit tests and builds a new `_site` artifact with the same source commit reference on both documentation pages, then deploys that artifact. The generated HTML is not committed. A failed checkout or generation prevents deployment and leaves the prior successful publication in place. No PAT, self-hosted runner, upstream workflow changes, or runtime GitHub request is needed. The build job has read-only contents access; the deployment job has only the Pages and OIDC permissions.

Verify `justvoxel.org` in the GitHub organization Pages settings first; use GitHub's generated TXT record and retain it. Configure the custom domain in the website repository's Pages settings, add DNS at the domain provider, and enable Enforce HTTPS after the certificate is available. The existing `CNAME` file is informational only: GitHub ignores it when deploying with a custom Actions workflow. Follow [GitHub's custom-domain guide](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/managing-a-custom-domain-for-your-github-pages-site) and [custom-workflow guide](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages). Check both the apex and `www` after propagation.

The ISO is linked, not embedded or mirrored. Refresh screenshots and feature descriptions as the product changes. The homepage otherwise remains independent of installer-guide updates.
