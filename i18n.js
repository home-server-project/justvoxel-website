(() => {
  'use strict';

  const languages = new Map([
    ['en', 'English'],
    ['fr-CA', 'Français (Canada)'],
    ['fr-FR', 'Français (France)'],
    ['de', 'Deutsch'],
    ['pl', 'Polski'],
    ['pt-BR', 'Português (Brasil)'],
    ['es-419', 'Español (Latinoamérica)'],
    ['es-ES', 'Español (España)'],
    ['it', 'Italiano'],
    ['nl', 'Nederlands'],
    ['sv', 'Svenska'],
    ['nb', 'Norsk Bokmål'],
    ['da', 'Dansk'],
    ['tr', 'Türkçe'],
    ['id', 'Bahasa Indonesia'],
    ['uk', 'Українська'],
    ['ru', 'Русский'],
    ['zh-Hans', '简体中文'],
    ['zh-Hant', '繁體中文'],
    ['ja', '日本語'],
    ['ko', '한국어'],
  ]);
  const exact = new Map([...languages.keys()].map(locale => [locale.toLowerCase(), locale]));
  const families = new Map([
    ['fr', 'fr-FR'], ['es', 'es-419'], ['pt', 'pt-BR'],
    ['no', 'nb'], ['zh', 'zh-Hans'],
  ]);
  const preferenceKey = 'justvoxel.homepageLanguage';

  function matchLanguage(preference) {
    if (typeof preference !== 'string') return undefined;
    let locale;
    try {
      locale = new Intl.Locale(preference);
    } catch {
      return undefined;
    }
    const canonical = exact.get(locale.baseName.toLowerCase());
    if (canonical) return canonical;
    const { language, region, script } = locale;
    if (language === 'fr' && region === 'CA') return 'fr-CA';
    if (language === 'es' && region === 'ES') return 'es-ES';
    if (language === 'zh') {
      if (script === 'Hans') return 'zh-Hans';
      if (script === 'Hant' || ['TW', 'HK', 'MO'].includes(region)) {
        return 'zh-Hant';
      }
    }
    return families.get(language) ?? exact.get(language);
  }

  function initialLanguage(browser, getStorage) {
    try {
      const stored = getStorage()?.getItem(preferenceKey);
      if (languages.has(stored)) return stored;
    } catch {
      // Storage may be disabled by browser policy.
    }
    for (const preference of [...(browser.languages ?? []), browser.language]) {
      const match = matchLanguage(preference);
      if (match) return match;
    }
    return 'en';
  }

  function createLanguageController({ load, apply, getStorage, keys }) {
    let request = 0;
    return async function select(locale, manual = false) {
      if (!languages.has(locale)) locale = 'en';
      if (manual) {
        try {
          getStorage()?.setItem(preferenceKey, locale);
        } catch {
          // The selection still applies for this page.
        }
      }
      const currentRequest = ++request;
      let messages;
      if (locale !== 'en') {
        try {
          messages = await load(locale);
          if (!messages || Object.keys(messages).length !== keys.size ||
              [...keys].some(key => !Object.hasOwn(messages, key) ||
                typeof messages[key] !== 'string' || !messages[key].trim()) ||
              messages['shots.enlarge'].split('{title}').length !== 2) {
            throw new Error('Incomplete homepage dictionary');
          }
        } catch {
          locale = 'en';
          messages = undefined;
        }
      }
      if (currentRequest === request) apply(locale, messages);
    };
  }

  function start() {
    const picker = document.getElementById('language-picker');
    const toggle = document.getElementById('language-toggle');
    const menu = document.getElementById('language-menu');
    const keys = new Set();
    const bindings = [];
    function bind(key, english, update) {
      keys.add(key);
      bindings.push(messages => update(messages?.[key] ?? english));
    }
    for (const element of document.querySelectorAll('[data-i18n]')) {
      const nodes = [...element.childNodes].filter(node => node.nodeType === 3 && node.data.trim());
      element.dataset.i18n.split(' ').forEach((key, index) => {
        const node = nodes[index];
        const english = node.data;
        const leading = english.match(/^\s*/)[0];
        const trailing = english.match(/\s*$/)[0];
        bind(key, english.trim(), value => { node.data = leading + value + trailing; });
      });
    }
    for (const attribute of ['aria-label', 'alt', 'content']) {
      const binding = 'data-i18n-' + attribute;
      for (const element of document.querySelectorAll('[' + binding + ']')) {
        bind(element.getAttribute(binding), element.getAttribute(attribute),
          value => element.setAttribute(attribute, value));
      }
    }
    for (const link of document.querySelectorAll('[data-i18n-gallery]')) {
      const { i18nGallery, galleryTitleKey, galleryTitle } = link.dataset;
      const englishLabel = link.getAttribute('aria-label');
      keys.add(i18nGallery);
      keys.add(galleryTitleKey);
      bindings.push(messages => {
        const title = messages?.[galleryTitleKey] ?? galleryTitle;
        link.dataset.galleryTitle = title;
        link.setAttribute('aria-label', messages
          ? messages[i18nGallery].replace('{title}', () => title)
          : englishLabel);
      });
    }

    const options = new Map();
    for (const [locale, name] of languages) {
      const option = document.createElement('button');
      option.type = 'button';
      option.lang = locale;
      option.tabIndex = -1;
      option.textContent = name;
      option.setAttribute('role', 'menuitemradio');
      option.setAttribute('aria-checked', String(locale === 'en'));
      options.set(locale, option);
      menu.append(option);
    }

    const getStorage = () => window.localStorage;
    const select = createLanguageController({
      getStorage,
      keys,
      async load(locale) {
        const response = await fetch('locales/' + locale + '.json');
        if (!response.ok) throw new Error('Cannot load homepage dictionary');
        return response.json();
      },
      apply(locale, messages) {
        for (const update of bindings) update(messages);
        document.documentElement.lang = locale;
        for (const [optionLocale, option] of options) {
          option.setAttribute('aria-checked', String(optionLocale === locale));
        }
        if (!menu.hidden) sizeMenu();
        document.dispatchEvent(new Event('homepage-language-change'));
      },
    });

    const items = [...options.values()];
    function sizeMenu() {
      const top = toggle.getBoundingClientRect().bottom;
      menu.style.maxHeight = Math.max(0, window.innerHeight - top - 16) + 'px';
    }
    function open(option = options.get(document.documentElement.lang)) {
      sizeMenu();
      menu.hidden = false;
      toggle.setAttribute('aria-expanded', 'true');
      option.focus();
    }
    function close(restoreFocus = false) {
      menu.hidden = true;
      toggle.setAttribute('aria-expanded', 'false');
      if (restoreFocus) toggle.focus();
    }
    for (const [locale, option] of options) {
      option.addEventListener('click', () => {
        close(true);
        select(locale, true);
      });
    }
    toggle.addEventListener('click', () => {
      if (menu.hidden) open();
      else close(true);
    });
    picker.addEventListener('keydown', event => {
      const index = items.indexOf(document.activeElement);
      switch (event.key) {
        case 'Escape':
          if (menu.hidden) return;
          close(true);
          break;
        case 'ArrowDown':
          if (menu.hidden) open(items[0]);
          else items[(index + 1) % items.length].focus();
          break;
        case 'ArrowUp':
          if (menu.hidden) open(items.at(-1));
          else items[(index + items.length - 1) % items.length].focus();
          break;
        case 'Home':
          if (menu.hidden) return;
          items[0].focus();
          break;
        case 'End':
          if (menu.hidden) return;
          items.at(-1).focus();
          break;
        default:
          return;
      }
      event.preventDefault();
    });
    picker.addEventListener('focusout', event => {
      if (!picker.contains(event.relatedTarget)) close();
    });
    document.addEventListener('click', event => {
      if (!picker.contains(event.target)) close();
    });
    window.addEventListener('resize', () => {
      if (!menu.hidden) sizeMenu();
    });
    picker.hidden = false;
    select(initialLanguage(navigator, getStorage));
  }

  if (typeof module === 'object' && module.exports) {
    module.exports = { languages, matchLanguage, initialLanguage, createLanguageController, preferenceKey };
  } else {
    start();
  }
})();
