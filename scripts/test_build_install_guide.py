import importlib.util
import json
import shutil
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree

SCRIPT = Path(__file__).with_name("build-install-guide.py")
spec = importlib.util.spec_from_file_location("builder", SCRIPT)
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

REV = "a" * 40
TEMPLATE = '<main id="{{MAIN_ID}}">{{NAVIGATION}}{{TOC}}{{CONTENT}}{{SOURCE}}</main>'
DOCUMENT = "# JustVoxel\n\nGuide introduction.\n\n## Section\n\nGuide details.\n"
ISO_URL = "https://sourceforge.net/projects/justvoxel/files/JustVoxel-x86_64.iso/download"
EXPECTED_LOCALES = {
    "en", "fr-CA", "fr-FR", "de", "pl", "pt-BR", "es-419", "es-ES", "it", "nl",
    "sv", "nb", "da", "tr", "id", "uk", "ru", "zh-Hans", "zh-Hant", "ja", "ko",
}
PUBLIC_ROUTES = {
    "docs/INSTALLER.md": "/install/",
    "docs/VARIANTS.md": "/editions/",
    "docs/server-software.md": "/docs/server-software/",
    "docs/plugin-workspace.md": "/docs/plugin-workspace/",
    "docs/minecraft-network.md": "/docs/minecraft-network/",
    "docs/MINECRAFT_RUNTIME.md": "/docs/minecraft-runtime/",
    "docs/MIGRATION.md": "/docs/migration/",
    "docs/RESTORE.md": "/docs/restore/",
    "docs/PHYSICAL-DATA-MIGRATION.md": "/docs/physical-data-migration/",
    "docs/START_OVER.md": "/docs/start-over/",
    "docs/NETWORKING.md": "/docs/networking/",
    "docs/STORAGE.md": "/docs/storage/",
    "docs/SYSTEM.md": "/docs/system/",
    "docs/SSH.md": "/docs/ssh/",
    "docs/UPS.md": "/docs/ups/",
    "docs/WEBUI.md": "/docs/webui/",
    "docs/AI-API-CONNECTIONS.md": "/docs/ai-api-connections/",
    "docs/TELEGRAM.md": "/docs/telegram/",
    "docs/DISCORD.md": "/docs/discord/",
    "docs/MJUST.md": "/docs/mjust/",
    "docs/ROADMAP.md": "/docs/roadmap/",
    "docs/STATUS.md": "/docs/status/",
    "SECURITY.md": "/docs/security/",
    "THIRD_PARTY_NOTICES.md": "/docs/third-party-notices/",
}
DEVELOPMENT_FILES = (
    "AGENTS.md", "README.md", "README-DEV.md", "CONTRIBUTING.md", "CODE_OF_CONDUCT.md",
    "docs/BUILD.md", "docs/ARCHITECTURE.md", "docs/MANAGEMENT.md", "docs/PACKAGES.md",
    "docs/INSTALLER-DESIGN.md", "docs/FOO-CONVERGENCE.md",
)
RELEASE_BODY = """Release introduction.

## Build metadata

- Build [49042563267](https://github.com/home-server-project/justvoxel/actions/runs/49042563267).
- Commit [7717b60](https://github.com/home-server-project/justvoxel/commit/7717b60).

## Installed components

| Component | Version |
| --- | --- |
| WebUI | **VM:** 1.2.3<br>**HWS:** 1.2.4 |

## Exact release images

- `ghcr.io/home-server-project/justvoxel:stable-fixture` at `sha256:1234abcd`.
- ![Release diagram](docs/images/example.png)

## Source changes

**All changes** ([compare](https://github.com/home-server-project/justvoxel/compare/v1...v2)).

[Install at this revision](https://github.com/home-server-project/justvoxel/blob/{revision}/docs/INSTALLER.md)
"""
RELEASE_BODY = RELEASE_BODY.format(revision=REV)


def release(tag, published, *, draft=False, prerelease=False, body=RELEASE_BODY):
    return {
        "tag_name": tag,
        "name": f"JustVoxel {tag}",
        "draft": draft,
        "prerelease": prerelease,
        "published_at": published,
        "html_url": f"{builder.REPO}/releases/tag/{tag}",
        "body": body,
    }


class AnchorReferences(HTMLParser):
    def __init__(self, content):
        super().__init__()
        self.by_href = {}
        self.feed(content)
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            attributes = dict(attrs)
            if "href" in attributes:
                self.by_href.setdefault(attributes["href"], []).append(attributes)


class LinkAssertions(unittest.TestCase):
    def assert_link_targets(self, content, *, external=(), same_tab=()):
        anchors = AnchorReferences(content).by_href
        for href in external:
            with self.subTest(href=href):
                self.assertIn(href, anchors)
                for attributes in anchors[href]:
                    self.assertEqual(attributes.get("target"), "_blank")
                    self.assertEqual(attributes.get("rel"), "noopener noreferrer")
        for href in same_tab:
            with self.subTest(href=href):
                self.assertIn(href, anchors)
                for attributes in anchors[href]:
                    self.assertNotIn("target", attributes)
                    self.assertNotIn("rel", attributes)


class HomepageDictionaryTests(unittest.TestCase):
    def test_locale_inventory_and_keys(self):
        self.assertEqual(len(builder.HOMEPAGE_LOCALES), 21)
        self.assertEqual(set(builder.HOMEPAGE_LOCALES), EXPECTED_LOCALES)
        locale_dir = builder.ROOT / "locales"
        self.assertEqual({path.stem for path in locale_dir.glob("*.json")}, EXPECTED_LOCALES)
        builder.validate_homepage_translations(builder.ROOT)

    def test_invalid_dictionaries_rejected(self):
        for content, error in (
            (None, "locale inventory"),
            ("{", "Invalid homepage dictionary"),
            ('{"meta.title": "a", "meta.title": "b"}', "Duplicate translation key"),
            ("{}", "Invalid translation keys"),
            ('["not a dictionary"]', "Expected a JSON object"),
        ):
            with self.subTest(content=content), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                shutil.copy2(builder.ROOT / "index.html", root / "index.html")
                shutil.copytree(builder.ROOT / "locales", root / "locales")
                dictionary = root / "locales" / "fr-CA.json"
                if content is None:
                    dictionary.unlink()
                else:
                    dictionary.write_text(content, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, error):
                    builder.validate_homepage_translations(root)

    def test_empty_translations_and_missing_gallery_placeholder_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shutil.copy2(builder.ROOT / "index.html", root / "index.html")
            shutil.copytree(builder.ROOT / "locales", root / "locales")
            dictionary = root / "locales" / "en.json"
            messages = json.loads(dictionary.read_text(encoding="utf-8"))
            for key, replacement, error in (
                ("nav.download", " ", "Invalid translation"),
                ("nav.download", None, "Invalid translation"),
                ("shots.enlarge", "Enlarge screenshot", "placeholder"),
            ):
                with self.subTest(key=key, replacement=replacement):
                    dictionary.write_text(json.dumps({**messages, key: replacement}), encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, error):
                        builder.validate_homepage_translations(root)


class MarkdownTests(LinkAssertions):
    def test_markdown_and_links(self):
        markdown = DOCUMENT + f"""
> **Do not erase.**

1. First
2. Second

```sh
mjust
```

| Name | Value |
| --- | --- |
| Mode | `VM` |

[security](../SECURITY.md)
[storage](STORAGE.md#disks)
[absolute](https://github.com/home-server-project/justvoxel/blob/main/docs/server-software.md#java)
[section](#section)
[installer design](INSTALLER-DESIGN.md)
[readme](/README.md)
[line reference](https://github.com/home-server-project/justvoxel/blob/main/docs/INSTALLER.md#L5)
[license](../LICENSE)
[issue](https://github.com/home-server-project/justvoxel/issues/1)
[download]({ISO_URL})
[HTTP resource](http://example.org/guide)
[Protocol-relative resource](//example.org/guide)
[JustVoxel](https://justvoxel.org/docs/)
[Contact](mailto:contact@example.org)
"""
        value = builder.render(markdown, REV, TEMPLATE)
        parsed = builder.PageReferences(value)
        for tag in ("<strong>Do not erase.</strong>", "<blockquote>", "<ol>", "<pre>", "<table>",
                    '<code class="language-sh">mjust', "<code>VM</code>"):
            with self.subTest(tag=tag):
                self.assertIn(tag, value)
        self.assertIn("section", parsed.ids)
        sources = ("docs/INSTALLER.md", "docs/INSTALLER-DESIGN.md", "README.md", "LICENSE")
        self.assert_link_targets(
            value,
            external=(
                *(f"{builder.REPO}/blob/{REV}/{source}" for source in sources),
                f"{builder.REPO}/blob/main/docs/INSTALLER.md#L5", f"{builder.REPO}/issues/1",
                ISO_URL, "http://example.org/guide", "//example.org/guide",
            ),
            same_tab=(
                "/docs/security/", "/docs/storage/#disks", "/docs/server-software/#java", "#section",
                "https://justvoxel.org/docs/", "mailto:contact@example.org",
            ),
        )

    def test_heading_slugs_and_legacy_anchors(self):
        value = builder.render(DOCUMENT + """
## Plugins & Mods

## Plugins & Mods

## Café / `mjust` with [a link](https://example.org)

## Plugins -- Mods
""", REV, TEMPLATE, "docs/STORAGE.md")
        parsed = builder.PageReferences(value)
        self.assertTrue({"plugins--mods", "plugins--mods-1", "café--mjust-with-a-link",
                         "plugins----mods"} <= parsed.ids)
        self.assertIn("#caf%C3%A9--mjust-with-a-link", parsed.links)
        legacy = builder.render(DOCUMENT + "\n## [Setup](STORAGE.md)\n", REV, TEMPLATE)
        self.assertIn('id="setupstoragemd" data-heading="setup"', legacy)
        self.assertIn('id="setup"', legacy)

    def test_heading_without_sections(self):
        value = builder.render("# UPS\n\nUse NUT.\n", REV, TEMPLATE, "docs/UPS.md")
        self.assertIn("<h1", value)
        self.assertNotIn('aria-label="On this page"', value)

    def test_html_and_active_links(self):
        value = builder.render(
            DOCUMENT + '\n<script>alert(1)</script>\n\n<img src=x onerror="alert(1)">'
            '\n\n<br onmouseover="alert(1)">'
            '\n\n[bad](javascript:alert(1))\n\n{{SOURCE}}', REV, TEMPLATE
        )
        self.assertNotIn("<script>", value)
        self.assertNotIn("<img", value)
        self.assertNotIn("<br onmouseover", value)
        self.assertFalse(any(url.startswith("javascript:") for url in builder.PageReferences(value).links))
        self.assertIn("{{SOURCE}}", value)

    def test_reject_invalid_source(self):
        for value in ("", "404: Not Found", "<html>error</html>", "# Install\n\n## Step", "x" * 600000):
            with self.subTest(value=value[:40]), self.assertRaises(ValueError):
                builder.render(value, REV, TEMPLATE)
        with self.assertRaises(ValueError):
            builder.render(DOCUMENT, "main", TEMPLATE)


class BuildTests(LinkAssertions):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        base = Path(directory.name)
        self.source = base / "upstream"
        self.output = base / "site"
        self.snapshot = base / "releases.json"
        self.snapshot.write_text("[[]]", encoding="utf-8")
        for name in (*PUBLIC_ROUTES, *DEVELOPMENT_FILES):
            self.write_source(name, DOCUMENT)
        for name, heading in {
            "docs/INSTALLER.md": "Get the ISO",
            "docs/VARIANTS.md": "Physical-hardware capability",
            "docs/STORAGE.md": "Disks & volumes",
        }.items():
            self.write_source(name, DOCUMENT + f"\n## {heading}\n\nMore instructions.\n")

    def write_source(self, name, content):
        path = self.source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def build(self):
        builder.build(self.source, REV, self.snapshot, self.output)

    def page(self, route):
        return (self.output / route.strip("/") / "index.html").read_text(encoding="utf-8")

    def test_all_public_pages_and_sitemap(self):
        self.assertEqual({source: doc.route for source, doc in builder.DOCUMENTS.items()}, PUBLIC_ROUTES)
        self.build()
        expected = {"/", "/docs/", "/releases/", *PUBLIC_ROUTES.values()}
        output_routes = {
            "/" + f.relative_to(self.output).as_posix().removesuffix("index.html")
            for f in self.output.rglob("index.html")
        }
        self.assertEqual(output_routes, expected)
        self.assertFalse(list(self.output.rglob("*.md")))
        self.assertFalse((self.output / "scripts").exists())
        self.assertEqual(
            (self.output / "i18n.js").read_bytes(), (builder.ROOT / "i18n.js").read_bytes()
        )
        self.assertEqual(
            {path.stem for path in (self.output / "locales").glob("*.json")}, EXPECTED_LOCALES
        )
        for locale in EXPECTED_LOCALES:
            path = Path("locales") / f"{locale}.json"
            self.assertEqual((self.output / path).read_bytes(), (builder.ROOT / path).read_bytes())
        for route in expected - {"/"}:
            with self.subTest(route=route):
                self.assert_homepage_i18n_absent(self.page(route))
        sitemap = ElementTree.parse(self.output / "sitemap.xml")
        urls = [element.text for element in sitemap.findall(".//{*}loc")]
        self.assertCountEqual(urls, [builder.SITE + route for route in expected])
        for source, route in PUBLIC_ROUTES.items():
            with self.subTest(route=route):
                value = self.page(route)
                self.assertIn(f'<link rel="canonical" href="{builder.SITE}{route}">', value)
                self.assert_link_targets(value, external=(
                    f"{builder.REPO}/blob/{REV}/{source}", f"{builder.REPO}/commit/{REV}",
                    builder.REPO, "https://github.com/home-server-project", f"{builder.REPO}/blob/main/LICENSE",
                ))
                self.assertIn('src="/guide.js"', value)
                self.assertNotIn("{{", value)
        self.assertIn('id="get-the-iso"', self.page("/install/"))
        self.assertIn('id="physical-hardware-capability"', self.page("/editions/"))
        homepage = self.page("/")
        self.assertIn('<html lang="en">', homepage)
        self.assertIn('<script src="i18n.js" defer></script>', homepage)
        self.assertIn('id="language-picker" hidden', homepage)
        self.assertIn('aria-controls="language-menu"', homepage)
        self.assertIn('id="language-menu" role="menu"', homepage)
        anchors = AnchorReferences(homepage).by_href
        for key, route in (("download.install", "install/"), ("download.editions", "editions/"),
                           ("download.releases", "/releases/"), ("footer.docs", "/docs/")):
            self.assertIn(key, {attrs.get("data-i18n") for attrs in anchors[route]})
        bindings = builder.HomepageTranslationKeys(homepage).keys
        english = json.loads((self.output / "locales/en.json").read_text(encoding="utf-8"))
        self.assertEqual(bindings, english.keys())
        for key in ("meta.title", "meta.description", "meta.ogDescription", "nav.language",
                    "hero.description", "security.warning", "shots.close", "footer.disclaimer"):
            self.assertIn(key, bindings)
        self.assert_link_targets(
            homepage,
            external=(
                ISO_URL, builder.REPO, f"{builder.REPO}/issues", "https://github.com/home-server-project",
                f"{builder.REPO}/blob/main/LICENSE",
                "https://modrinth.com/", "https://hangar.papermc.io/", "https://www.curseforge.com/",
            ),
            same_tab=("#main", "#top", "#features", "#screenshots", "#download", "/docs/",
                      "install/", "editions/", "/releases/", "/docs/server-software/",
                      "/docs/plugin-workspace/", "/docs/minecraft-network/", "/docs/migration/",
                      "/docs/networking/", "/docs/ai-api-connections/", "/docs/system/",
                      "/docs/security/", "/docs/webui/"),
        )
        gallery = {
            attrs["data-gallery"]: href
            for href, anchors in AnchorReferences(homepage).by_href.items()
            for attrs in anchors if "data-gallery" in attrs
        }
        screenshots = (
            "control-center", "minecraft-servers", "plugins-mods", "simple-setup", "advanced-setup",
            "server-migration", "storage-network", "remote-access",
        )
        self.assertEqual(gallery, {
            str(index): f"assets/screenshots/{name}.webp" for index, name in enumerate(screenshots)
        })
        self.assertEqual(homepage.count('data-i18n-gallery="shots.enlarge"'), len(screenshots))
        self.assertEqual(homepage.count('data-gallery-title-key="shots.'), len(screenshots))
        self.assertEqual(homepage.count('data-i18n-alt="shots.'), len(screenshots))
        self.assert_link_targets(homepage, same_tab=gallery.values())
        self.assertIn("No published releases yet.", self.page("/releases/"))

    def assert_homepage_i18n_absent(self, page):
        for marker in ("i18n.js", "language-picker", "language-toggle", "language-menu", "data-i18n"):
            self.assertNotIn(marker, page)

    def test_document_navigation(self):
        self.build()
        value = self.page("/docs/storage/")
        self.assertIn('<details open><summary>System</summary>', value)
        self.assertIn('<details><summary>Getting started</summary>', value)
        self.assertIn('<a href="/docs/storage/" aria-current="page">Storage</a>', value)
        self.assertIn('<a href="/docs/networking/">Networking</a>', value)
        self.assertIn('class="guide-selector-mobile"><summary>Documentation · Storage</summary>', value)
        self.assertIn('aria-label="On this page"', value)
        self.assert_link_targets(
            value, external=(f"{builder.REPO}/tree/main/docs",),
            same_tab=("/docs/storage/", "/docs/networking/", "#section", "/#download"),
        )
        self.assertIn('href="/docs/" aria-current="page"', self.page("/docs/"))

    def test_cross_document_links_and_repository_images(self):
        path = "docs/images/example.png"
        self.write_source(path, "fixture image bytes")
        self.write_source(
            "SECURITY.md",
            DOCUMENT + f"\n[Storage](docs/STORAGE.md#disks--volumes)\n"
            f"[Storage again]({builder.REPO}/blob/main/docs/STORAGE.md#disks--volumes)\n"
            f"![Example](/{path})\n![Absolute]({builder.RAW}/main/{path})\n"
            "[License](/LICENSE)\n[Current](#section)\n",
        )
        self.write_source("docs/WEBUI.md", DOCUMENT + "\n![Relative](images/example.png)\n")
        self.build()
        value = self.page("/docs/security/")
        self.assertEqual(value.count('href="/docs/storage/#disks--volumes"'), 2)
        self.assertEqual(value.count(f'src="/assets/upstream/{path}"'), 2)
        self.assertIn(f'src="/assets/upstream/{path}"', self.page("/docs/webui/"))
        self.assertIn('id="disks--volumes"', self.page("/docs/storage/"))
        self.assertEqual((self.output / "assets/upstream" / path).read_bytes(), b"fixture image bytes")

    def test_release_pagination_order_and_full_content(self):
        self.write_source("docs/images/example.png", "fixture image bytes")
        latest = release("v3-rc.1", "2026-12-13T12:00:00Z", prerelease=True)
        stable = release("v2", "2026-12-12T12:00:00Z")
        older = release("v1", "2026-12-10T12:00:00Z")
        draft = release("draft", None, draft=True)
        self.snapshot.write_text(json.dumps([[older, draft], [stable, latest]]), encoding="utf-8")
        self.build()
        value = self.page("/releases/")
        self.assertLess(value.index('href="/releases/v3-rc.1/"'), value.index('href="/releases/v2/"'))
        self.assertLess(value.index('href="/releases/v2/"'), value.index('href="/releases/v1/"'))
        self.assertIn('href="/releases/v3-rc.1/" aria-current="true"', value)
        self.assert_link_targets(value, same_tab=("/releases/v3-rc.1/", "/releases/v2/", "/releases/v1/"))
        self.assertIn('<strong>Prerelease</strong>', value)
        self.assertIn('datetime="2026-12-13T12:00:00+00:00">2026-12-13</time>', value)
        self.assertFalse((self.output / "releases/draft").exists())
        stable_page = self.page("/releases/v2/")
        for fragment in (
            'aria-current="page">JustVoxel v2 · Stable', "<h1>JustVoxel v2</h1>",
            "<strong>Stable</strong>", "Release introduction.", "Build metadata", "actions/runs/49042563267",
            "commit/7717b60", "<table>", "<td>WebUI</td>", "1.2.3<br",
            "<strong>HWS:</strong> 1.2.4",
            "<code>ghcr.io/home-server-project/justvoxel:stable-fixture</code>",
            "<code>sha256:1234abcd</code>", 'src="/assets/upstream/docs/images/example.png"',
            "Original release on GitHub",
        ):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, stable_page)
        self.assert_link_targets(
            stable_page,
            external=(
                stable["html_url"], f"{builder.REPO}/actions/runs/49042563267", f"{builder.REPO}/commit/7717b60",
                f"{builder.REPO}/compare/v1...v2", f"{builder.REPO}/blob/{REV}/docs/INSTALLER.md",
            ),
            same_tab=("/releases/v2/", "#build-metadata"),
        )
        sitemap = (self.output / "sitemap.xml").read_text(encoding="utf-8")
        for item in (stable, latest, older):
            route = f'/releases/{item["tag_name"]}/'
            self.assertIn(builder.SITE + route, sitemap)
            self.assert_homepage_i18n_absent(self.page(route))
        self.assertNotIn("/releases/draft/", sitemap)

    def test_missing_or_invalid_source_prevents_artifact(self):
        path = self.source / "docs/VARIANTS.md"
        path.unlink()
        with self.assertRaises(FileNotFoundError):
            self.build()
        self.assertFalse(self.output.exists())
        path.write_text("404: Not Found", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.build()
        self.assertFalse(self.output.exists())

    def test_invalid_release_response_prevents_artifact(self):
        invalid_responses = (
            "", "{}", "[]", '[{"message":"API error"}]', json.dumps([release("v1", "2026-12-10T12:00:00Z")]),
            json.dumps([[release("v1", None)]]),
        )
        for value in invalid_responses:
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.snapshot.write_text(value, encoding="utf-8")
                self.build()
            self.assertFalse(self.output.exists())

    def test_invalid_links_prevent_artifact(self):
        for link, error in (
            ("[Missing section](STORAGE.md#no-such-section)", "missing heading fragment"),
            ("[Missing same-page section](#absent)", "missing heading fragment"),
            ("[Missing page](https://justvoxel.org/docs/absent/)", "missing local target"),
            ("![Missing website asset](https://justvoxel.org/assets/no.png)", "missing local target"),
        ):
            with self.subTest(link=link):
                self.write_source("docs/INSTALLER.md", f"{DOCUMENT}\n{link}\n")
                with self.assertRaisesRegex(ValueError, error):
                    self.build()
                self.assertFalse(self.output.exists())
        self.write_source("docs/INSTALLER.md", DOCUMENT + "\n![Missing upstream asset](images/no.png)\n")
        with self.assertRaises(FileNotFoundError):
            self.build()
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
