#!/usr/bin/env python3
"""Build the static Pages artifact from an explicitly selected upstream revision."""
import argparse
import html
import re
import shutil
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1]
REPO = "https://github.com/home-server-project/justvoxel"
RAW = "https://raw.githubusercontent.com/home-server-project/justvoxel"
FILES = ("index.html", "style.css", "install.css", "script.js", "guide.js", "robots.txt", "sitemap.xml", ".nojekyll", "CNAME")

PAGES = {
    "INSTALLER.md": ("install", "Installation guide", "Install JustVoxel VM or HWS using the official installer guide."),
    "VARIANTS.md": ("editions", "Edition details", "Learn about the shared JustVoxel appliance and its VM and HWS capabilities."),
}


def render(markdown, revision, template, source_name="INSTALLER.md"):
    page_slug, title, description = PAGES[source_name]
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Expected an exact upstream commit SHA")
    if not markdown.strip() or len(markdown.encode("utf-8")) > 512 * 1024:
        raise ValueError("Missing or oversized documentation source")
    md = MarkdownIt("commonmark", {"html": False}).enable("table")
    # Raw HTML is escaped; do not render active content supplied by Markdown.
    env = {}
    tokens = md.parse(markdown, env)
    if not tokens or tokens[0].type != "heading_open" or tokens[0].tag != "h1":
        raise ValueError("Documentation must begin with a level-one heading")
    if not any(t.type == "paragraph_open" for t in tokens):
        raise ValueError("Documentation has no body content")
    source_url = f"{REPO}/blob/{revision}/docs/{source_name}"
    image_base = f"{RAW}/{revision}/docs/{source_name}"
    headings = []
    used = set()
    for i, token in enumerate(tokens):
        if token.type == "heading_open":
            name = tokens[i+1].content
            slug = re.sub(r"[^\w\- ]", "", name.lower()).replace(" ", "-").strip("-") or "section"
            candidate = slug
            counter = 1
            while candidate in used:
                candidate = f"{slug}-{counter}"
                counter += 1
            used.add(candidate)
            token.attrSet("id", candidate)
            if token.tag in ("h2", "h3"):
                headings.append((token.tag, candidate, name))
        for child in token.children or []:
            attr = {"link_open": "href", "image": "src"}.get(child.type)
            if not attr:
                continue
            value = child.attrGet(attr)
            if not value:
                continue
            parsed = urlsplit(value)
            if parsed.scheme and parsed.scheme.lower() not in ("http", "https", "mailto"):
                raise ValueError(f"Unsupported URL scheme: {parsed.scheme}")
            if value.startswith("//"):
                child.attrSet(attr, "https:" + value)
            elif value.startswith("#"):
                pass
            elif not parsed.scheme:
                child.attrSet(attr, urljoin(image_base if attr == "src" else source_url, value))
    if not headings:
        raise ValueError("Documentation has no sections")
    toc_entries = []
    for tag, slug, name in headings:
        css_class = ' class="subheading"' if tag == "h3" else ""
        toc_entries.append(f'<li{css_class}><a href="#{html.escape(slug, quote=True)}">{html.escape(name)}</a></li>')
    toc = '<ul>' + ''.join(toc_entries) + '</ul>'
    values = {
        "TITLE": html.escape(title, quote=True), "DESCRIPTION": html.escape(description, quote=True),
        "SLUG": page_slug, "SOURCE_NAME": html.escape(source_name, quote=True),
        "TOC": toc, "CONTENT": md.renderer.render(tokens, md.options, env),
        "SOURCE_URL": html.escape(source_url, quote=True),
        "COMMIT_URL": f"{REPO}/commit/{revision}", "SHORT_SHA": revision[:12],
    }
    # Single substitution pass avoids interpreting placeholders in upstream text.
    return re.sub(r"\{\{([A-Z_]+)\}\}", lambda match: values[match[1]], template)


def build(source_dir, revision, output):
    output = output.resolve()
    if output.exists():
        raise ValueError("Output must not already exist; use a new directory")
    template = (ROOT / "templates/install.html").read_text(encoding="utf-8")
    rendered = {
        page[0]: render((source_dir / source_name).read_text(encoding="utf-8"), revision, template, source_name)
        for source_name, page in PAGES.items()
    }
    # The artifact is an allowlist, not the repository or upstream checkout.
    output.mkdir(parents=True)
    for name in FILES:
        shutil.copy2(ROOT / name, output / name)
    shutil.copytree(ROOT / "assets", output / "assets")
    for slug, content in rendered.items():
        (output / slug).mkdir()
        (output / slug / "index.html").write_text(content, encoding="utf-8")
    print(f"Built {output} from JustVoxel commit {revision}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "_site")
    args = parser.parse_args()
    build(args.source_dir, args.revision, args.output)


if __name__ == "__main__":
    main()
