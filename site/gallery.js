const gallery = (() => {
  const mobile = matchMedia('(max-width: 600px)');
  const connection = navigator.connection;
  const limited = () => connection?.saveData || /^(slow-)?2g$/.test(connection?.effectiveType);
  let loaded = false;
  window.addEventListener('load', () => { loaded = true }, {once: true});

  function afterLoad(fn) {
    if (loaded) fn();
    else window.addEventListener('load', fn, {once: true});
  }

  function near(element, fn) {
    if (!window.IntersectionObserver) return fn();
    const observer = new IntersectionObserver(entries => {
      if (!entries.some(entry => entry.isIntersecting)) return;
      observer.disconnect();
      fn();
    }, {rootMargin: '400px'});
    observer.observe(element);
  }

  async function fill(indices, prepare) {
    for (const index of indices) {
      if (limited()) break;
      await new Promise(resolve => {
        if (window.requestIdleCallback) window.requestIdleCallback(resolve, {timeout: 1500});
        else setTimeout(resolve, 32);
      });
      if (limited()) break;
      await prepare(index, 'low').catch(() => {});
    }
  }

  function neighbors(index, count) {
    return [(index + 1) % count, (index + count - 1) % count];
  }

  return {afterLoad, near, fill, neighbors, mobile, limited};
})();
