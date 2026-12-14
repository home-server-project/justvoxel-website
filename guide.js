(() => {
  'use strict';
  function headingId(hash) {
    try {
      const id = decodeURIComponent(hash.slice(1));
      return document.getElementById(id)?.dataset.heading || id;
    } catch {
      return '';
    }
  }
  const sections = [...document.querySelectorAll('.guide-toc a[href^="#"]')]
    .map(link => ({link, heading: document.getElementById(headingId(link.hash))}))
    .filter(section => section.heading);
  if (!sections.length) return;

  let selected = null;
  let anchor = null;
  let anchorReached = false;
  let frame = 0;
  function trackHash(hash) {
    const id = headingId(hash);
    anchor = sections.find(section => section.heading.id === id) || null;
    anchorReached = false;
  }
  function select(section) {
    if (section === selected) return;
    if (selected) selected.link.removeAttribute('aria-current');
    section.link.setAttribute('aria-current', 'location');
    selected = section;
  }
  function update() {
    frame = 0;
    const root = document.scrollingElement;
    const offset = parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) || 0;
    const top = root.scrollTop;
    const limit = Math.max(0, root.scrollHeight - root.clientHeight);
    // Keep an explicitly requested section selected if its scroll position is clamped at the bottom.
    if (anchor) {
      const target = Math.min(limit, Math.max(0, top + anchor.heading.getBoundingClientRect().top - offset));
      if (Math.abs(top - target) <= 4) {
        anchorReached = true;
        select(anchor);
        return;
      }
      if (anchorReached) anchor = null;
    }
    let current = sections[0];
    for (const section of sections) {
      if (section.heading.getBoundingClientRect().top <= offset + 4) current = section;
    }
    if (limit > 4 && top >= limit - 4) current = sections[sections.length - 1];
    select(current);
  }
  function schedule() {
    if (!frame) frame = requestAnimationFrame(update);
  }
  function manualScroll() {
    anchor = null;
    anchorReached = false;
    schedule();
  }
  sections.forEach(({link}) => link.addEventListener('click', event => {
    if (!event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey) {
      trackHash(link.hash);
      schedule();
    }
  }));
  window.addEventListener('hashchange', () => { trackHash(location.hash); schedule(); });
  window.addEventListener('scroll', schedule, {passive: true});
  window.addEventListener('resize', schedule);
  window.addEventListener('load', schedule);
  window.addEventListener('pageshow', schedule);
  window.addEventListener('wheel', manualScroll, {passive: true});
  window.addEventListener('touchstart', manualScroll, {passive: true});
  window.addEventListener('keydown', event => {
    if (['ArrowUp', 'ArrowDown', 'PageUp', 'PageDown', 'Home', 'End', ' '].includes(event.key)) manualScroll();
  });
  trackHash(location.hash);
  schedule();
})();
