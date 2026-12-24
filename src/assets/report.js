(() => {
  'use strict';
  const $ = (s, el = document) => el.querySelector(s);
  const all = s => Array.from(document.querySelectorAll(s));
  const root = document.documentElement;
  const tabs = all('[data-tab]');
  const panels = all('.panel');
  const cards = all('[data-card]');
  const chapters = all('.chapter');
  const links = all('.chapter-link');
  const rows = all('.segment').map(el => {
    const p = $('p', el);
    return {el, p, text: p.textContent, start: Number(el.dataset.start), end: Number(el.dataset.end)};
  });
  const input = $('#search');
  const audio = $('audio');
  const key = 'digest.' + document.body.dataset.key;
  let panel = tabs[0].dataset.tab;
  let active = -1;
  let previousTab = panel;
  let searchTimer;
  function read(k) { try { return localStorage.getItem(k); } catch { return null; } }
  function save(k, v) { try { localStorage.setItem(k, v); } catch {} }
  function setTheme(theme) {
    root.dataset.theme = theme;
    $('#theme use').setAttribute('href', theme === 'dark' ? '#i-sun' : '#i-moon');
  }
  setTheme(read('digest.theme') || (matchMedia('(prefers-color-scheme:dark)').matches ? 'dark' : 'light'));
  $('#theme').onclick = () => {
    setTheme(root.dataset.theme === 'dark' ? 'light' : 'dark');
    save('digest.theme', root.dataset.theme);
  };
  function menu(open) {
    $('#rail').classList.toggle('open', open);
    $('#menu').setAttribute('aria-expanded', String(open));
    $('#backdrop').hidden = !open;
  }
  $('#menu').onclick = () => menu(!$('#rail').classList.contains('open'));
  $('#backdrop').onclick = () => menu(false);
  function measure() {
    root.style.setProperty('--tabs', $('.bar').offsetHeight + 'px');
    progress();
  }
  function progress() {
    const height = root.scrollHeight - window.innerHeight;
    $('.reading').style.width = (height > 0 ? Math.min(100, 100 * scrollY / height) : 0) + '%';
    if (!chapters.length) return;
    let index = 0;
    if (panel === 'notes') {
      const top = $('.bar').getBoundingClientRect().bottom + 45;
      chapters.forEach((c, i) => { if (c.getBoundingClientRect().top <= top) index = i; });
      if (height > 0 && scrollY >= height - 2) index = chapters.length - 1;
    } else if (panel === 'text' && active >= 0) {
      links.forEach((link, i) => {
        const time = $('time', link).textContent.split(':').reduce((a, n) => a * 60 + Number(n), 0);
        if (time <= rows[active].start) index = i;
      });
    }
    links.forEach((link, i) => {
      if (index === i && panel !== 'quiz') link.setAttribute('aria-current', 'location');
      else link.removeAttribute('aria-current');
    });
  }
  function show(next, top = true) {
    panel = next;
    panels.forEach(el => { el.hidden = el.id !== next; });
    tabs.forEach(el => el.setAttribute('aria-pressed', String(el.dataset.tab === next)));
    if (top) window.scrollTo(0, 0);
    menu(false);
    progress();
  }
  function filter() {
    const term = input.value.trim();
    const escaped = term.replace(/[.*+?^\x24{}()|[\]\\]/g, '\\$&');
    const pattern = term ? new RegExp(escaped, 'ig') : null;
    let found = 0;
    for (const row of rows) {
      const {p, text} = row;
      const matches = pattern ? Array.from(text.matchAll(pattern)) : [];
      const visible = !pattern || matches.length > 0;
      row.el.hidden = !visible;
      if (!visible) continue;
      found++;
      if (matches.length) {
        const fragment = document.createDocumentFragment();
        let last = 0;
        matches.forEach(m => {
          const mark = document.createElement('mark');
          mark.textContent = m[0];
          fragment.append(text.slice(last, m.index), mark);
          last = m.index + m[0].length;
        });
        fragment.append(text.slice(last));
        p.replaceChildren(fragment);
      } else if (p.firstElementChild) p.textContent = text;
    }
    $('#results').textContent = term ? (found ? '找到 ' + found + ' 条相关原文' : '没有找到匹配的原文，请换个关键词。') :
      '共 ' + rows.length + ' 条原文' + (audio ? '，点击时间回听。' : '，点击时间定位。');
    $('#reset').hidden = !term;
  }
  function clearFilter() {
    clearTimeout(searchTimer);
    if (input.value || !$('#reset').hidden) {
      input.value = '';
      filter();
    }
  }
  tabs.forEach(tab => { tab.onclick = () => { clearFilter(); show(tab.dataset.tab); }; });
  $('.brand').onclick = e => { e.preventDefault(); clearFilter(); show(tabs[0].dataset.tab); };
  links.forEach((link, i) => {
    link.onclick = event => {
      event.preventDefault();
      clearFilter();
      show('notes', false);
      chapters[i].scrollIntoView({block:'start'});
      progress();
    };
  });
  input.onfocus = () => { previousTab = panel; menu(false); };
  input.oninput = () => {
    clearTimeout(searchTimer);
    show('text');
    searchTimer = setTimeout(filter, 90);
  };
  $('#reset').onclick = () => { clearFilter(); input.focus(); };
  document.addEventListener('keydown', event => {
    if (event.key === '/' && !event.ctrlKey && !event.metaKey && document.activeElement !== input) {
      event.preventDefault();
      input.focus();
      input.select();
    } else if (event.key === 'Escape') {
      if ($('#rail').classList.contains('open')) { menu(false); $('#menu').focus(); }
      else if (input.value || document.activeElement === input) {
        clearFilter(); input.blur(); show(previousTab);
      }
    }
  });
  function locate(time) {
    let lo = 0, hi = rows.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (rows[mid].start <= time + 0.0001) lo = mid + 1;
      else hi = mid;
    }
    return Math.max(0, lo - 1);
  }
  function highlight(i, follow) {
    if (active >= 0) rows[active].el.classList.remove('current');
    active = i;
    const row = rows[i].el;
    row.classList.add('current');
    if (follow && !row.hidden) row.scrollIntoView({block:'center'});
    progress();
  }
  document.addEventListener('click', event => {
    const cue = event.target.closest('[data-seek]');
    if (!cue) return;
    const time = Number(cue.dataset.seek);
    if (panel !== 'text') { clearFilter(); show('text', false); }
    const row = cue.closest('.segment');
    highlight(row ? Number(row.id.slice(4)) : locate(time), true);
    if (audio) {
      audio.currentTime = time;
      audio.play().catch(() => { $('#results').textContent = '无法播放，请确认音轨和网页在同一目录，或使用其他浏览器。'; });
    }
  });
  if (audio) {
    $('#speed').onchange = e => { audio.playbackRate = Number(e.target.value); };
    audio.ontimeupdate = () => {
      const i = locate(audio.currentTime);
      if (i !== active && panel === 'text' && !input.value && !audio.paused) {
        highlight(i, $('#follow').checked);
      }
    };
  }
  function mastery() {
    const count = cards.filter(c => c.checked).length;
    $('#progress').textContent = '已掌握 ' + count + ' / ' + cards.length;
    $('progress').value = count;
  }
  cards.forEach(card => {
    const id = key + '.quiz.' + card.dataset.card;
    card.checked = read(id) === '1';
    card.onchange = () => { save(id, card.checked ? '1' : '0'); mastery(); };
  });
  if (cards.length) mastery();
  $('#download').onclick = () => {
    const blob = new Blob([$('#markdown').content.textContent], {type:'text/markdown;charset=utf-8'});
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'summary.md';
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 10000);
    menu(false);
  };
  $('#print').onclick = () => window.print();
  let closed = [];
  window.addEventListener('beforeprint', () => {
    closed = all('details:not([open])');
    closed.forEach(el => { el.open = true; });
  });
  window.addEventListener('afterprint', () => closed.forEach(el => { el.open = false; }));
  window.addEventListener('scroll', progress, {passive:true});
  window.addEventListener('resize', measure);
  filter();
  show(panel, false);
  measure();
  // A library search result can point directly to a transcript line. No autoplay.
  function followFragment() {
    const match = /^#seg-([0-9]+)$/.exec(location.hash);
    if (!match) return;
    const index = Number(match[1]);
    if (!rows[index]) return;
    clearFilter();
    show('text', false);
    highlight(index, true);
  }
  window.addEventListener('hashchange', followFragment);
  followFragment();
})();
