'use strict';

const assert = require('node:assert/strict');
const { test } = require('node:test');
const {
  languages, matchLanguage, initialLanguage, createLanguageController, preferenceKey,
} = require('../i18n.js');
const english = require('../locales/en.json');
const french = require('../locales/fr-FR.json');
const german = require('../locales/de.json');

const expected = [
  'en', 'fr-CA', 'fr-FR', 'de', 'pl', 'pt-BR', 'es-419', 'es-ES', 'it', 'nl', 'sv', 'nb',
  'da', 'tr', 'id', 'uk', 'ru', 'zh-Hans', 'zh-Hant', 'ja', 'ko',
];

test('matches every supported locale exactly and ignores case and Unicode extensions', () => {
  assert.deepEqual([...languages.keys()], expected);
  for (const locale of expected) {
    assert.equal(matchLanguage(locale), locale);
    assert.equal(matchLanguage(locale.toLowerCase()), locale);
  }
  assert.equal(matchLanguage('es-ES-u-nu-latn'), 'es-ES');
});

test('matches regional preferences and language families', () => {
  const matches = {
    'fr-BE': 'fr-FR', fr: 'fr-FR', 'fr-Latn-CA': 'fr-CA',
    'es-MX': 'es-419', 'es-AR': 'es-419', es: 'es-419', 'es-Latn-ES': 'es-ES',
    'pt-PT': 'pt-BR', pt: 'pt-BR', 'zh-CN': 'zh-Hans', 'zh-SG': 'zh-Hans',
    'zh-TW': 'zh-Hant', 'zh-HK': 'zh-Hant', 'zh-MO': 'zh-Hant',
    'zh-Hant-CN': 'zh-Hant', 'zh-Hans-HK': 'zh-Hans', zh: 'zh-Hans',
    'de-DE': 'de', 'pl-PL': 'pl', 'uk-UA': 'uk', 'ja-JP': 'ja',
    'nb-NO': 'nb', 'no-NO': 'nb', no: 'nb',
  };
  for (const [preference, locale] of Object.entries(matches)) {
    assert.equal(matchLanguage(preference), locale, preference);
  }
});

test('honors preference order and falls back to navigator.language, then English', () => {
  const noStorage = () => undefined;
  assert.equal(initialLanguage({ languages: ['fi', 'fr-BE', 'de'] }, noStorage), 'fr-FR');
  assert.equal(initialLanguage({ languages: ['es-MX', 'es-ES'], language: 'en' }, noStorage), 'es-419');
  assert.equal(initialLanguage({ languages: ['fi'], language: 'ja-JP' }, noStorage), 'ja');
  assert.equal(initialLanguage({ language: 'de-DE' }, noStorage), 'de');
  assert.equal(initialLanguage({ languages: ['fi', 'invalid_tag', 'eo'], language: 'ar' }, noStorage), 'en');
});

test('prioritizes a valid manual preference and ignores invalid stored preferences', () => {
  const browser = { languages: ['fr-CA'] };
  const withPreference = value => () => ({
    getItem(key) {
      assert.equal(key, preferenceKey);
      return value;
    },
  });
  assert.equal(initialLanguage(browser, withPreference('en')), 'en');
  assert.equal(initialLanguage(browser, withPreference('ko')), 'ko');
  for (const invalid of ['fr-BE', 'de-DE', 'pt-PT', 'xx', '', null]) {
    assert.equal(initialLanguage(browser, withPreference(invalid)), 'fr-CA');
  }
});

function controller(load, getStorage = () => undefined) {
  const applied = [];
  const select = createLanguageController({
    getStorage, load, keys: new Set(Object.keys(english)),
    apply(locale, messages) { applied.push([locale, messages]); },
  });
  return { select, applied };
}

test('persists manual selections only and does not fetch the English fallback', async () => {
  const written = [];
  const fetched = [];
  const { select, applied } = controller(locale => {
    fetched.push(locale);
    return german;
  }, () => ({ setItem: (...args) => written.push(args) }));

  await select('de');
  await select('en', true);
  assert.deepEqual(fetched, ['de']);
  assert.deepEqual(written, [[preferenceKey, 'en']]);
  assert.deepEqual(applied, [['de', german], ['en', undefined]]);
});

test('storage access, reads and writes can fail without breaking selection', async () => {
  function blocked() { throw new Error('Storage blocked'); }
  const browser = { languages: ['de'] };
  assert.equal(initialLanguage(browser, blocked), 'de');
  assert.equal(initialLanguage(browser, () => ({ getItem: blocked })), 'de');
  for (const getStorage of [blocked, () => ({ setItem: blocked })]) {
    const { select, applied } = controller(() => german, getStorage);
    await select('de', true);
    assert.deepEqual(applied, [['de', german]]);
  }
});

test('uses embedded English when loading or validating a dictionary fails', async () => {
  for (const load of [
    async () => { throw new Error('Network unavailable'); },
    async () => { throw new SyntaxError('Invalid JSON'); },
    async () => ({}),
    async () => ({ ...french, 'meta.title': '' }),
    async () => ({ ...french, 'shots.enlarge': 'Agrandir' }),
  ]) {
    const { select, applied } = controller(load);
    await select('fr-FR');
    assert.deepEqual(applied, [['en', undefined]]);
  }
});

test('discards late successes and late failures after a manual selection', async () => {
  for (const fails of [false, true]) {
    let finish;
    const { select, applied } = controller(locale => {
      if (locale === 'de') return german;
      return new Promise((resolve, reject) => {
        finish = () => fails ? reject(new Error('Late failure')) : resolve(french);
      });
    });
    const pending = select('fr-FR');
    await select('de', true);
    finish();
    await pending;
    assert.deepEqual(applied, [['de', german]]);
  }
});

test('switching to English invalidates a pending request with no English fetch', async () => {
  let finish;
  const fetched = [];
  const { select, applied } = controller(locale => {
    fetched.push(locale);
    return new Promise(resolve => { finish = resolve; });
  });
  const pending = select('fr-FR');
  await select('en', true);
  finish(french);
  await pending;
  assert.deepEqual(fetched, ['fr-FR']);
  assert.deepEqual(applied, [['en', undefined]]);
});
