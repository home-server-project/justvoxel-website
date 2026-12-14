#!/usr/bin/env python3
"""Build and validate the static Pages artifact from JustVoxel sources."""
import argparse
import html
import json
import posixpath
import re
import shutil
import unicodedata
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple
from urllib.parse import quote, unquote, urljoin, urlsplit, urlunsplit
from xml.etree import ElementTree

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://justvoxel.org"
REPO = "https://github.com/home-server-project/justvoxel"
RAW = "https://raw.githubusercontent.com/home-server-project/justvoxel"
HOMEPAGE_LOCALES = (
    "en", "fr-CA", "fr-FR", "de", "pl", "pt-BR", "es-419", "es-ES", "it", "nl",
    "sv", "nb", "da", "tr", "id", "uk", "ru", "zh-Hans", "zh-Hant", "ja", "ko",
)
FILES = (
    "index.html", "style.css", "install.css", "script.js", "i18n.js", "guide.js",
    "robots.txt", ".nojekyll", "CNAME",
    *(f"locales/{locale}.json" for locale in HOMEPAGE_LOCALES),
)
DOCS = "/docs/"
RELEASES = "/releases/"
IMAGE_SUFFIXES = {".avif", ".gif", ".ico", ".jpeg", ".jpg", ".png", ".webp"}
EXTERNAL_LINK_ATTRIBUTES = {"target": "_blank", "rel": "noopener noreferrer"}


class Document(NamedTuple):
    source: str
    title: str
    route: str


CATEGORIES = {
    "Getting started": (
        Document("docs/INSTALLER.md", "Installation guide", "/install/"),
        Document("docs/VARIANTS.md", "Edition details", "/editions/"),
    ),
    "Minecraft": (
        Document("docs/server-software.md", "Minecraft server software", "/docs/server-software/"),
        Document("docs/plugin-workspace.md", "Plugins & Mods workspace", "/docs/plugin-workspace/"),
        Document("docs/minecraft-network.md", "Minecraft Network", "/docs/minecraft-network/"),
        Document("docs/MINECRAFT_RUNTIME.md", "Minecraft runtime", "/docs/minecraft-runtime/"),
    ),
    "Backups & Recovery": (
        Document("docs/MIGRATION.md", "Server migration", "/docs/migration/"),
        Document("docs/RESTORE.md", "Minecraft restore", "/docs/restore/"),
        Document("docs/PHYSICAL-DATA-MIGRATION.md", "Physical data migration", "/docs/physical-data-migration/"),
        Document("docs/START_OVER.md", "Start over", "/docs/start-over/"),
    ),
    "System": (
        Document("docs/NETWORKING.md", "Networking", "/docs/networking/"),
        Document("docs/STORAGE.md", "Storage", "/docs/storage/"),
        Document("docs/SYSTEM.md", "System management", "/docs/system/"),
        Document("docs/SSH.md", "SSH access", "/docs/ssh/"),
        Document("docs/UPS.md", "UPS", "/docs/ups/"),
        Document("docs/WEBUI.md", "WebUI", "/docs/webui/"),
    ),
    "Integrations": (
        Document("docs/AI-API-CONNECTIONS.md", "AI & API connections", "/docs/ai-api-connections/"),
        Document("docs/TELEGRAM.md", "Telegram", "/docs/telegram/"),
        Document("docs/DISCORD.md", "Discord", "/docs/discord/"),
        Document("docs/MJUST.md", "mjust", "/docs/mjust/"),
    ),
    "Project": (
        Document("docs/ROADMAP.md", "Roadmap", "/docs/roadmap/"),
        Document("docs/STATUS.md", "Status", "/docs/status/"),
        Document("SECURITY.md", "Security policy", "/docs/security/"),
        Document("THIRD_PARTY_NOTICES.md", "Third-party notices", "/docs/third-party-notices/"),
    ),
}
DOCUMENTS = {doc.source: doc for group in CATEGORIES.values() for doc in group}


class Release(NamedTuple):
    tag: str
    title: str
    published: datetime
    prerelease: bool
    url: str
    body: str

    @property
    def route(self):
        return RELEASES + quote(self.tag, safe="/") + "/"

    @property
    def channel(self):
        return "Prerelease" if self.prerelease else "Stable"


def load_releases(snapshot):
    pages = json.loads(snapshot.read_text(encoding="utf-8"))
    if not isinstance(pages, list) or not pages or any(not isinstance(page, list) for page in pages):
        raise ValueError("Expected release response pages from gh api --paginate --slurp")
    releases = {}
    for page in pages:
        for item in page:
            if not isinstance(item, dict) or type(item.get("draft")) is not bool:
                raise ValueError("Invalid release entry in API response")
            if item["draft"]:
                continue
            tag, name, date, prerelease, url, body = (
                item.get(key) for key in ("tag_name", "name", "published_at", "prerelease", "html_url", "body")
            )
            if (not isinstance(tag, str) or re.search(r"[\\\x00-\x20\x7f]", tag)
                or any(part in ("", ".", "..") for part in tag.split("/")) or tag in releases):
                raise ValueError(f"Invalid or duplicate release tag: {tag!r}")
            if (name is not None and not isinstance(name, str)) or (
                body is not None and not isinstance(body, str)
            ) or "body" not in item or "name" not in item or type(prerelease) is not bool or not isinstance(date, str):
                raise ValueError(f"Invalid metadata for release {tag}")
            if not isinstance(url, str) or not url.startswith(f"{REPO}/releases/tag/"):
                raise ValueError(f"Invalid GitHub URL for release {tag}")
            published = datetime.fromisoformat(date)
            if published.utcoffset() is None:
                raise ValueError(f"Missing publication timezone for release {tag}")
            releases[tag] = Release(tag, name or tag, published.astimezone(timezone.utc), prerelease, url, body or "")
    return sorted(releases.values(), key=lambda release: (release.published, release.tag), reverse=True)


def is_external_web_link(value):
    url = urlsplit(value, scheme="https")
    return (
        url.scheme in ("http", "https") and url.hostname is not None
        and url.hostname != urlsplit(SITE).hostname
    )


def link(url, text, current=None, *, code=False):
    attributes = f' aria-current="{current}"' if current else ""
    if is_external_web_link(url):
        attributes += "".join(f' {name}="{value}"' for name, value in EXTERNAL_LINK_ATTRIBUTES.items())
    label = html.escape(text)
    if code:
        label = f"<code>{label}</code>"
    return f'<a href="{html.escape(url)}"{attributes}>{label}</a>'


def document_navigation(current):
    groups = []
    for category, documents in CATEGORIES.items():
        entries = "".join(
            f"<li>{link(doc.route, doc.title, 'page' if doc == current else None)}</li>" for doc in documents
        )
        expanded = " open" if current in documents else ""
        groups.append(f"<details{expanded}><summary>{html.escape(category)}</summary><ul>{entries}</ul></details>")
    overview = link(DOCS, "Documentation home", "page" if current is None else None)
    resources = link(f"{REPO}/tree/main/docs", "Developer resources ↗")
    return overview + "".join(groups) + resources + link(RELEASES, "Release notes")


def selector(label, entries, selected=None):
    nav = f'<nav class="guide-selector" aria-label="{label}">{entries}</nav>'
    summary = f"{label} · {html.escape(selected)}" if selected else label
    return (
        f'<div class="guide-selector-desktop">{nav}</div>'
        f'<details class="guide-selector-mobile"><summary>{summary}</summary>{nav}</details>'
    )


def heading_text(tokens):
    return "".join(
        heading_text(token.children) if token.children else
        token.content if token.type in ("text", "text_special", "code_inline", "image") else
        " " if token.type in ("softbreak", "hardbreak") else ""
        for token in tokens
    )


def github_slug(text):
    # GitHub retains repeated spaces as repeated hyphens and keeps Unicode letters and marks.
    return "".join(
        "-" if char == " " else char for char in text.lower()
        if char in " -_" or (
            unicodedata.category(char)[0] in "LMN" and not 0xFE00 <= ord(char) <= 0xFE0F
        )
    )


def unique_slug(slug, used):
    candidate = slug
    counter = 1
    while candidate in used:
        candidate = f"{slug}-{counter}"
        counter += 1
    used.add(candidate)
    return candidate


def repository_path(url, revision):
    for base in (REPO, RAW):
        host = urlsplit(base)
        if url.netloc.lower() != host.netloc:
            continue
        prefixes = ("blob/", "raw/") if base == REPO else ("",)
        for prefix in prefixes:
            for ref in ("main", "refs/heads/main", revision):
                start = f"{host.path}/{prefix}{ref}/"
                if url.path.startswith(start):
                    return posixpath.normpath("/" + unquote(url.path[len(start):])).lstrip("/")
    return None


def rewrite_links(tokens, source, revision, assets, *, document):
    for token in tokens:
        if token.children:
            rewrite_links(token.children, source, revision, assets, document=document)
        if token.type not in ("link_open", "image"):
            continue
        image = token.type == "image"
        attribute = "src" if image else "href"
        value = token.attrGet(attribute)
        if not value or value.startswith(("#", "?")):
            continue
        url = urlsplit(value)
        if url.scheme and url.scheme not in ("http", "https", "mailto"):
            raise ValueError(f"Unsupported URL scheme: {url.scheme}")
        if url.scheme or url.netloc:
            path = repository_path(url, revision)
        else:
            base = posixpath.dirname("/" + source)
            path = posixpath.normpath(posixpath.join(base, unquote(url.path))).lstrip("/")
        target = None
        github_lines = re.fullmatch(r"L\d+(?:-L\d+)?", url.fragment)
        if image and path is not None:
            if Path(path).suffix.lower() not in IMAGE_SUFFIXES:
                raise ValueError(f"Unsupported upstream image type: {path}")
            target = "/assets/upstream/" + quote(path)
            assets.add(path)
        elif document and path in DOCUMENTS and not github_lines and url.query != "plain=1":
            target = DOCUMENTS[path].route
        elif not url.scheme and not url.netloc:
            target = f"{REPO}/blob/{revision}/{quote(path)}"
        if target is not None:
            parts = urlsplit(target)
            value = urlunsplit((parts.scheme, parts.netloc, parts.path, url.query, url.fragment))
            token.attrSet(attribute, value)
        if not image and is_external_web_link(value):
            for name, attr_value in EXTERNAL_LINK_ATTRIBUTES.items():
                token.attrSet(name, attr_value)


def bare_line_break(state, silent):
    # Release component tables use literal <br> between VM and HWS versions.
    # Emit a known Markdown break token while keeping HTML parsing disabled.
    end = state.pos + 4
    if end > state.posMax or state.src[state.pos:end] != "<br>":
        return False
    if not silent:
        state.push("hardbreak", "br", 0)
    state.pos = end
    return True


def render_markdown(markdown, source, revision, assets, *, document=False):
    md = MarkdownIt("commonmark", {"html": False}).enable(["table", "strikethrough"])
    md.inline.ruler.before("html_inline", "bare_line_break", bare_line_break)
    env = {}
    tokens = md.parse(markdown, env)
    if document and (
        not tokens or tokens[0].type != "heading_open" or tokens[0].tag != "h1"
        or not any(token.type in ("paragraph_open", "table_open", "fence", "code_block") for token in tokens[3:])
    ):
        raise ValueError(f"Expected a level-one heading and body content in {source}")
    used, legacy_used = set(), set()
    headings, aliases = [], []
    for i, token in enumerate(tokens):
        if token.type != "heading_open":
            continue
        inline = tokens[i + 1]
        name = heading_text(inline.children)
        slug = unique_slug(github_slug(name) or "section", used)
        token.attrSet("id", slug)
        if token.tag in ("h2", "h3"):
            css_class = ' class="subheading"' if token.tag == "h3" else ""
            headings.append(f'<li{css_class}>{link("#" + quote(slug), name)}</li>')
        if source in ("docs/INSTALLER.md", "docs/VARIANTS.md"):
            old_slug = re.sub(r"[^\w\- ]", "", inline.content.lower()).replace(" ", "-").strip("-") or "section"
            aliases.append((token, unique_slug(old_slug, legacy_used), slug))
    for token, alias, slug in aliases:
        if alias not in used:
            token.meta["legacy_anchor"] = (
                f'<span id="{html.escape(alias)}" data-heading="{html.escape(slug)}"></span>'
            )
            used.add(alias)
    if aliases:
        render_token = md.renderer.renderToken

        def render_heading(tokens, index, options, env):
            return tokens[index].meta.get("legacy_anchor", "") + render_token(tokens, index, options, env)

        md.renderer.rules["heading_open"] = render_heading
    rewrite_links(tokens, source, revision, assets, document=document)
    toc = ""
    if headings:
        toc = (
            '<nav class="guide-toc" aria-label="On this page"><p class="eyebrow">ON THIS PAGE</p>'
            '<ul>' + "".join(headings) + "</ul></nav>"
        )
    main_id = unique_slug("main", used)
    return md.renderer.render(tokens, md.options, env), toc, main_id


def render_page(template, route, title, description, navigation, content, *,
                toc="", source="", main_id="main", eyebrow="JustVoxel documentation"):
    values = {
        "TITLE": html.escape(title), "DESCRIPTION": html.escape(description), "ROUTE": html.escape(route),
        "NAVIGATION": navigation, "TOC": toc, "CONTENT": content, "SOURCE": source,
        "MAIN_ID": main_id, "EYEBROW": eyebrow,
    }
    # A single substitution pass leaves upstream text resembling placeholders intact.
    return re.sub(r"\{\{([A-Z_]+)\}\}", lambda match: values[match[1]], template)


def render(markdown, revision, template, source="docs/INSTALLER.md", assets=None):
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Expected an exact upstream commit SHA")
    if len(markdown.encode("utf-8")) > 512 * 1024:
        raise ValueError(f"Oversized documentation source: {source}")
    doc = DOCUMENTS[source]
    content, toc, main_id = render_markdown(
        markdown, source, revision, assets if assets is not None else set(), document=True
    )
    notes = (
        '<aside class="guide-source fine">Automatically built from the canonical '
        + link(f"{REPO}/blob/{revision}/{source}", posixpath.basename(source))
        + " · Source revision " + link(f"{REPO}/commit/{revision}", revision[:12], code=True)
        + ".</aside>"
    )
    navigation = selector("Documentation", document_navigation(doc), doc.title)
    return render_page(template, doc.route, doc.title, f"{doc.title} for JustVoxel.", navigation,
                       content, toc=toc, source=notes, main_id=main_id)


def documentation_home(template):
    sections = []
    for category, documents in CATEGORIES.items():
        entries = "".join(f"<li>{link(doc.route, doc.title)}</li>" for doc in documents)
        sections.append(f"<section><h2>{html.escape(category)}</h2><ul>{entries}</ul></section>")
    content = "<h1>Documentation</h1>" + "".join(sections)
    return render_page(template, DOCS, "Documentation", "Browse the JustVoxel product documentation.",
                       selector("Documentation", document_navigation(None)), content)


def release_page(template, route, releases, selected, revision, assets):
    history = '<p>No published releases yet.</p>'
    content = "<h1>Release notes</h1><p>No published releases yet.</p>"
    toc, main_id, source = "", "main", ""
    title = "Release notes"
    if selected:
        entries = []
        for release in releases:
            current = ("true" if route == RELEASES else "page") if release == selected else None
            label = f"{release.title} · {release.channel}"
            entries.append(f"<li>{link(release.route, label, current)}</li>")
        history = "<ul>" + "".join(entries) + "</ul>"
        body, toc, main_id = render_markdown(selected.body, "", revision, assets)
        title = "Release notes" if route == RELEASES else f"{selected.title} · Release notes"
        content = (
            f"<h1>{html.escape(selected.title)}</h1>"
            f'<p class="release-meta"><strong>{selected.channel}</strong> · '
            f'<time datetime="{selected.published.isoformat()}">{selected.published.date().isoformat()}</time>'
        )
        if route == RELEASES:
            content += " · " + link(selected.route, "Permanent link")
        content += "</p>" + body
        source = f'<aside class="guide-source fine">{link(selected.url, "Original release on GitHub ↗")}</aside>'
    navigation = selector("Release history", history, selected.title if selected else None)
    return render_page(template, route, title, "Published JustVoxel release notes.", navigation, content,
                       toc=toc, source=source, main_id=main_id, eyebrow="JustVoxel releases")


class PageReferences(HTMLParser):
    def __init__(self, content):
        super().__init__()
        self.links = []
        self.ids = set()
        self.feed(content)
        self.close()

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name in ("href", "src", "poster") and value:
                self.links.append(value)
            if name == "id":
                if value in self.ids:
                    raise ValueError(f"Duplicate HTML ID: {value}")
                self.ids.add(value)
        if tag == "meta":
            attributes = dict(attrs)
            if attributes.get("property") in ("og:url", "og:image") and attributes.get("content"):
                self.links.append(attributes["content"])


class HomepageTranslationKeys(HTMLParser):
    def __init__(self, content):
        super().__init__()
        self.keys = set()
        self.feed(content)
        self.close()

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name.startswith("data-i18n") or name == "data-gallery-title-key":
                if not value or not value.strip():
                    raise ValueError(f"Empty homepage translation binding: {name}")
                self.keys.update(value.split())


def validate_homepage_translations(root):
    expected = {f"{locale}.json" for locale in HOMEPAGE_LOCALES}
    actual = {path.name for path in (root / "locales").glob("*.json") if path.is_file()}
    if actual != expected:
        raise ValueError(
            f"Invalid homepage locale inventory; missing: {sorted(expected - actual)}, "
            f"unexpected: {sorted(actual - expected)}"
        )
    keys = HomepageTranslationKeys((root / "index.html").read_text(encoding="utf-8")).keys
    if not keys:
        raise ValueError("No homepage translation bindings")

    def unique_entries(pairs):
        entries = {}
        for key, value in pairs:
            if key in entries:
                raise ValueError(f"Duplicate translation key: {key}")
            entries[key] = value
        return entries

    for name in sorted(expected):
        try:
            messages = json.loads(
                (root / "locales" / name).read_text(encoding="utf-8"),
                object_pairs_hook=unique_entries,
            )
        except ValueError as error:
            raise ValueError(f"Invalid homepage dictionary {name}: {error}") from error
        if not isinstance(messages, dict):
            raise ValueError(f"Expected a JSON object in homepage dictionary {name}")
        if messages.keys() != keys:
            raise ValueError(
                f"Invalid translation keys in {name}; missing: {sorted(keys - messages.keys())}, "
                f"unexpected: {sorted(messages.keys() - keys)}"
            )
        for key, value in messages.items():
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Invalid translation in {name} for {key}")
        if messages["shots.enlarge"].count("{title}") != 1:
            raise ValueError(f"Expected one {{title}} placeholder in {name} for shots.enlarge")


def validate_site(output):
    pages = {
        page: PageReferences(page.read_text(encoding="utf-8")) for page in output.rglob("*.html")
    }
    for page, references in pages.items():
        relative = page.relative_to(output).as_posix()
        route = "/" + quote(relative.removesuffix("index.html") if page.name == "index.html" else relative)
        for value in references.links:
            url = urlsplit(urljoin(SITE + route, value))
            if url.netloc != urlsplit(SITE).netloc or url.scheme not in ("http", "https"):
                continue
            target = (output / unquote(url.path).lstrip("/")).resolve()
            if target.is_dir():
                target /= "index.html"
            if not target.is_relative_to(output) or not target.is_file():
                raise ValueError(f"{route}: missing local target {value!r}")
            if url.fragment and target in pages and unquote(url.fragment) not in pages[target].ids:
                raise ValueError(f"{route}: missing heading fragment in {value!r}")


def write_sitemap(output, routes):
    sitemap = ElementTree.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for route in routes:
        url = ElementTree.SubElement(sitemap, "url")
        ElementTree.SubElement(url, "loc").text = SITE + route
    ElementTree.indent(sitemap)
    ElementTree.ElementTree(sitemap).write(output / "sitemap.xml", encoding="utf-8", xml_declaration=True)


def upstream_file(root, name):
    path = root / name
    if path.resolve() != path or not path.is_relative_to(root):
        raise ValueError(f"Expected an upstream file inside the source checkout: {name}")
    return path


def build(source_root, revision, releases_json, output):
    output = output.resolve()
    if output.exists():
        raise ValueError("Output must not already exist; use a new directory")
    validate_homepage_translations(ROOT)
    source_root = source_root.resolve(strict=True)
    template = (ROOT / "templates/install.html").read_text(encoding="utf-8")
    releases = load_releases(releases_json)
    assets = set()
    rendered = {DOCS: documentation_home(template)}
    for doc in DOCUMENTS.values():
        markdown = upstream_file(source_root, doc.source).read_text(encoding="utf-8")
        rendered[doc.route] = render(markdown, revision, template, doc.source, assets)
    rendered[RELEASES] = release_page(template, RELEASES, releases, next(iter(releases), None), revision, assets)
    for release in releases:
        rendered[release.route] = release_page(template, release.route, releases, release, revision, assets)

    # Publish a complete artifact only after every local reference has been checked.
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as directory:
        staging = Path(directory)
        (staging / "locales").mkdir()
        for name in FILES:
            shutil.copy2(ROOT / name, staging / name)
        shutil.copytree(ROOT / "assets", staging / "assets")
        for name in sorted(assets):
            destination = staging / "assets/upstream" / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(upstream_file(source_root, name), destination)
        for route, content in rendered.items():
            page = staging / unquote(route).strip("/") / "index.html"
            page.parent.mkdir(parents=True, exist_ok=True)
            page.write_text(content, encoding="utf-8")
        write_sitemap(staging, ("/", *rendered))
        validate_site(staging)
        staging.rename(output)
    print(f"Built {output} from JustVoxel commit {revision}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--releases-json", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build(args.source_root, args.revision, args.releases_json, args.output)


if __name__ == "__main__":
    main()
