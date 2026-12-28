(() => {
  const stage = document.querySelector('#getid');
  if (!stage) return;
  const art = stage.querySelector('.id-art');
  const strip = stage.querySelector('.portraits');
  const buttons = Array.from(strip.children);
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  let requested = Number(art.lastElementChild.dataset.id);
  let revision = 0;

  async function show(index, focus) {
    const ticket = ++revision;
    requested = index;
    const button = buttons[index];
    if (focus) button.focus({preventScroll: true});
    strip.scrollLeft += button.getBoundingClientRect().left - strip.getBoundingClientRect().left
      + (button.offsetWidth - strip.clientWidth) / 2;
    const previous = art.lastElementChild;
    if (Number(previous.dataset.id) === index) return;

    const {hero, scene, accent, horizon} = button.dataset;
    const images = [hero, scene].map(src => {
      const image = new Image();
      image.src = src;
      return image;
    });
    try {
      await Promise.all(images.map(image => image.decode()));
    } catch {
      if (ticket === revision) requested = Number(previous.dataset.id);
      return;
    }
    if (ticket !== revision) return;

    const next = previous.cloneNode(true);
    next.dataset.id = index;
    next.style.setProperty('--hero', 'url(' + images[0].src + ')');
    next.style.setProperty('--scene', 'url(' + images[1].src + ')');
    next.style.setProperty('--accent', accent);
    next.style.setProperty('--horizon', horizon);
    stage.style.setProperty('--accent', accent);
    buttons.forEach(b => b.setAttribute('aria-pressed', b === button));
    next.classList.toggle('incoming', !reduced.matches);
    if (reduced.matches) {
      art.replaceChildren(next);
    } else {
      art.append(next);
      setTimeout(() => previous.remove(), 550);
    }
  }

  buttons.forEach((button, i) => button.addEventListener('click', () => show(i, false)));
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
