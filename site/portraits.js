(() => {
  const stage = document.querySelector('#getid');
  if (!stage) return;
  const art = stage.querySelector('.id-art');
  const strip = stage.querySelector('.portraits');
  const buttons = Array.from(strip.children);
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  let requested = Number(art.lastElementChild.dataset.id);
  let revision = 0;

  // Keep the decoded images alive and share backgrounds across characters.
  const cache = new Map();
  function load(src, priority) {
    if (!cache.has(src)) {
      const image = new Image();
      image.fetchPriority = priority;
      image.src = src;
      const ready = image.decode().catch(error => {
        if (gallery.plain(src) === src) throw error;
        image.src = gallery.plain(src);
        return image.decode();
      }).then(() => image.src, error => {
        cache.delete(src);
        throw error;
      });
      cache.set(src, {image, ready});
    }
    const entry = cache.get(src);
    if (priority === 'high') entry.image.fetchPriority = priority;
    return entry.ready;
  }

  function prepare(index, priority = 'high') {
    const data = buttons[index].dataset;
    const pair = gallery.mobile.matches ? [data.heroSm, data.sceneSm] : [data.hero, data.scene];
    return Promise.all(pair.map(src => load(src, priority)));
  }

  function adjacent() {
    const indices = gallery.neighbors(Number(art.lastElementChild.dataset.id), buttons.length);
    return Promise.allSettled(indices.map(i => prepare(i)));
  }

  gallery.afterLoad(() => gallery.near(stage, async () => {
    await adjacent();
    gallery.fill(buttons.map((_, i) => i), prepare);
  }));

  function dress(take, pair, small) {
    ['--hero', '--scene'].forEach((name, i) => take.style.setProperty(name + (small ? '-sm' : ''), 'url(' + pair[i] + ')'));
  }

  // Turning a phone can ask for the other size, which may only be left at its plain address.
  gallery.mobile.addEventListener?.('change', async () => {
    const take = art.lastElementChild, small = gallery.mobile.matches;
    const pair = await prepare(Number(take.dataset.id)).catch(() => null);
    if (pair) dress(take, pair, small);
  });

  function show(index, focus) {
    const ticket = ++revision;
    requested = index;
    const button = buttons[index];
    if (focus) button.focus({preventScroll: true});
    strip.scrollLeft += button.getBoundingClientRect().left - strip.getBoundingClientRect().left
      + (button.offsetWidth - strip.clientWidth) / 2;
    const previous = art.lastElementChild;
    if (Number(previous.dataset.id) === index) return;

    commit(index, previous, ticket);
  }

  async function commit(index, previous, ticket) {
    const button = buttons[index];
    const {hero, scene, heroSm, sceneSm, accent, horizon} = button.dataset;
    let small, pair;
    try {
      do {
        small = gallery.mobile.matches;
        pair = await prepare(index);
      } while (small !== gallery.mobile.matches && ticket === revision);
    } catch {
      if (ticket === revision) requested = Number(previous.dataset.id);
      return;
    }
    if (ticket !== revision) return;

    const next = previous.cloneNode(true);
    next.dataset.id = index;
    dress(next, [hero, scene], false);
    dress(next, [heroSm, sceneSm], true);
    dress(next, pair, small);
    next.style.setProperty('--accent', accent);
    next.style.setProperty('--horizon', horizon);
    stage.style.setProperty('--accent', accent);
    buttons.forEach(b => b.setAttribute('aria-pressed', b === button));
    next.classList.toggle('incoming', !reduced.matches);
    if (reduced.matches) {
      art.replaceChildren(next);
    } else {
      art.append(next);
      setTimeout(() => previous.remove(), 90);
    }
    if (gallery.limited()) gallery.afterLoad(adjacent);
  }

  buttons.forEach((button, i) => {
    for (const event of ['pointerenter', 'touchstart', 'focus']) {
      button.addEventListener(event, () => prepare(i).catch(() => {}), {passive: true});
    }
    button.addEventListener('click', () => show(i, false));
  });
  document.addEventListener('keydown', event => {
    if (!['ArrowLeft', 'ArrowRight'].includes(event.key) || event.altKey || event.ctrlKey || event.metaKey) return;
    if (!stage.contains(event.target)) {
      if (event.target !== document.body) return;
      const bounds = stage.getBoundingClientRect();
      if (bounds.top > innerHeight / 2 || bounds.bottom < innerHeight / 2) return;
    }
    event.preventDefault();
    const step = event.key === 'ArrowRight' ? 1 : -1;
    show((requested + step + buttons.length) % buttons.length, true);
  });
  strip.hidden = false;
})();
