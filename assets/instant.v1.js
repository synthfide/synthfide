(() => {
  if (!['synthfide.com', 'localhost', '127.0.0.1'].includes(location.hostname)) return;
  const versions = document.currentScript.dataset.styles.split(' ');
  const native = HTMLScriptElement.supports?.('speculationrules');
  const styles = new Set([...document.styleSheets].map(s => s.href));
  const pages = new Map();
  const get = url => fetch(url, {priority:'low', credentials:'include', mode:'same-origin', redirect:'error'})
    .then(r => r.arrayBuffer()).catch(() => {});

  function prepare(a) {
    const net = navigator.connection;
    if (!a || document.hidden || net?.saveData || /[23]g/.test(net?.effectiveType) ||
        a.hasAttribute('download') || (a.target && a.target !== '_self') || /\bnofollow\b/i.test(a.rel)) return;
    const {pathname:p, origin, search, hash} = a;
    const url = p + search;
    if (origin !== location.origin || a.username || a.password || (search && !/^\?lang=(zh-CN|en)$/.test(search)) ||
        p === location.pathname || pages.has(url) ||
        !(/^\/(?:(zh|check-first|records|privacy|terms|explorers|agents|mcp)\/)?$/.test(p) ||
          /^\/mcp\/(archive|report|improved|use|try|browse)\/$/.test(p) ||
          /^\/agents\/(delegation|ext\/profile\/v1|page\/\d+)\/$/.test(p) ||
          /^\/(mcp\/(s|browse)|agents\/a)\/([\w.@:+~-]+\/)+$/.test(p)) ||
        /^#(claim|login|logout)/i.test(hash)) return;

    // Three menu destinations and one recent pointer destination. Never scan the directory.
    if (!native && pending >= 4) return;
    if (pages.size === 4) {
      const oldest = pages.keys().next().value;
      pages.get(oldest)?.remove();
      pages.delete(oldest);
    }
    if (native) {
      const rule = document.createElement('script');
      rule.type = 'speculationrules';
      rule.textContent = JSON.stringify({prefetch:[{urls:[origin + url]}]});
      document.head.append(rule);
      pages.set(url, rule);
    } else {
      pending++;
      get(url).finally(() => pending--);
      pages.set(url, null);
    }

    // Home, guide, records and archive use plain paths on the static Worker.
    const plain = ['/', '/zh/', '/check-first/', '/records/', '/mcp/archive/'].includes(p);
    const count = p === '/' || p === '/zh/' ? 1 : p.startsWith('/agents/') ? 3 : 2;
    ['assets','mcp','agents'].slice(0, count).forEach((dir, i) => {
      const url = origin + '/' + dir + '/dawn.css' + (plain ? '' : '?' + versions[i]);
      if (!styles.has(url)) { styles.add(url); get(url) }
    });
  }

  let pending = 0, timer;
  document.addEventListener('pointerover', e => {
    clearTimeout(timer);
    const a = e.target.closest('a[href]');
    if (a && e.pointerType === 'mouse') timer = setTimeout(() => prepare(a), 65);
  });
  document.addEventListener('pointerout', () => clearTimeout(timer));
  document.addEventListener('pointerdown', e => prepare(e.target.closest('a[href]')), {passive:true});
  function menu() {
    (window.requestIdleCallback || window.setTimeout)(() => {
      for (const a of document.querySelectorAll('#mainnav a[href]')) {
        if (pages.size >= 3) break;
        prepare(a);
      }
    });
  }
  if (document.readyState === 'complete') menu();
  else window.addEventListener('load', menu, {once:true});
})();
