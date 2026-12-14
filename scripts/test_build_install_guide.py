import importlib.util
import unittest
import tempfile
from pathlib import Path
from html.parser import HTMLParser

SCRIPT = Path(__file__).with_name('build-install-guide.py')
spec = importlib.util.spec_from_file_location('builder', SCRIPT)
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
REV = 'a' * 40
TEMPLATE = '<main>{{TOC}}{{CONTENT}}<a href="{{SOURCE_URL}}">{{SHORT_SHA}}</a></main>'

class Inspector(HTMLParser):
    def __init__(self, value):
        super().__init__()
        self.links, self.ids, self.tags = [], [], []
        self.feed(value)
    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        for name, value in attrs:
            if name == 'href': self.links.append(value)
            if name == 'id': self.ids.append(value)

class BuildTests(unittest.TestCase):
    def test_markdown_and_links(self):
        value = builder.render('# Install JustVoxel\n\nIntro.\n\n## Prepare\n\n**Do not erase.**\n\n[security](../SECURITY.md) [storage](STORAGE.md#disks) [section](#prepare)\n\n1. First\n2. Second\n\n`mjust`\n', REV, TEMPLATE)
        doc = Inspector(value)
        self.assertIn('<strong>Do not erase.</strong>', value)
        self.assertIn('<ol>', value)
        self.assertIn('<code>mjust</code>', value)
        self.assertIn(f'{builder.REPO}/blob/{REV}/SECURITY.md', doc.links)
        self.assertIn(f'{builder.REPO}/blob/{REV}/docs/STORAGE.md#disks', doc.links)
        self.assertIn('#prepare', doc.links)
        self.assertIn('prepare', doc.ids)
        self.assertIn(f'{builder.REPO}/blob/{REV}/docs/INSTALLER.md', doc.links)

    def test_repeated_headings(self):
        value = builder.render('# Install\n\nIntro\n\n## Step\n\nFirst\n\n## Step\n\nSecond', REV, TEMPLATE)
        doc = Inspector(value)
        self.assertIn('step', doc.ids)
        self.assertIn('step-1', doc.ids)
        self.assertEqual(len(doc.ids), len(set(doc.ids)))

    def test_html_and_active_links(self):
        value = builder.render('# Install\n\nIntro\n\n## Step\n\n<script>alert(1)</script>\n\n[bad](javascript:alert(1))\n\n{{SHORT_SHA}}', REV, TEMPLATE)
        doc = Inspector(value)
        self.assertNotIn('script', doc.tags)
        self.assertFalse(any(x.startswith('javascript:') for x in doc.links))
        self.assertIn('{{SHORT_SHA}}', value)

    def test_reject_invalid_source(self):
        for value in ('', '404: Not Found', '<html>error</html>', '# Install\n\n## Step', '# Install\n\nNo sections', 'x'*600000):
            with self.subTest(value=value[:40]), self.assertRaises(ValueError):
                builder.render(value, REV, TEMPLATE)
        with self.assertRaises(ValueError):
            builder.render('# Install\n\nIntro\n\n## Step\n\nText', 'main', TEMPLATE)

    def test_build_both_pages(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            source = base / 'docs'
            source.mkdir()
            for name in builder.PAGES:
                (source / name).write_text(f'# {name}\n\nIntro.\n\n## Section\n\n[storage](STORAGE.md)', encoding='utf-8')
            output = base / 'site'
            builder.build(source, REV, output)
            for name, (slug, title, _) in builder.PAGES.items():
                value = (output / slug / 'index.html').read_text(encoding='utf-8')
                self.assertIn(f'<title>{title} | JustVoxel</title>', value)
                self.assertIn(f'https://justvoxel.org/{slug}/', value)
                self.assertIn(f'{builder.REPO}/blob/{REV}/docs/{name}', value)
                self.assertIn(f'{builder.REPO}/blob/{REV}/docs/STORAGE.md', value)
                self.assertIn(f'>{name}</a>', value)
                self.assertIn('src="../guide.js"', value)
                self.assertIn('href="#section"', value)
                self.assertNotIn('{{', value)
            self.assertTrue((output / 'guide.js').is_file())
            self.assertIn('href="editions/">Edition details</a>', (output / 'index.html').read_text())
            self.assertIn('https://justvoxel.org/editions/', (output / 'sitemap.xml').read_text())
            self.assertFalse((output / 'scripts').exists())

    def test_invalid_second_source_prevents_build(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            (base / 'INSTALLER.md').write_text('# Install\n\nIntro.\n\n## Step\n\nText', encoding='utf-8')
            output = base / 'site'
            with self.assertRaises(FileNotFoundError):
                builder.build(base, REV, output)
            self.assertFalse(output.exists())
            (base / 'VARIANTS.md').write_text('404: Not Found', encoding='utf-8')
            with self.assertRaises(ValueError):
                builder.build(base, REV, output)
            self.assertFalse(output.exists())

if __name__ == '__main__':
    unittest.main()
