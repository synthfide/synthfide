(() => {
  const slides = Array.from(document.querySelectorAll('.stage figure'));
  const controls = document.getElementById('switch');
  if (!controls) return;
  const pending = new Map();
  gallery.mobile.addEventListener?.('change', () => pending.clear());
  let current = 0, requested = 0, revision = 0;

  async function decode(img) {
    try { return await img.decode() } catch (error) {
      if (gallery.plain(img.currentSrc) === img.currentSrc) throw error;
      for (const source of img.parentNode.querySelectorAll('source')) source.srcset = gallery.plain(source.srcset);
      img.src = gallery.plain(img.src);
      return img.decode();
    }
  }

  function prepare(index, priority = 'high') {
    let img = slides[index].querySelector('img');
    if (img.complete && !img.naturalWidth && img.loading === 'eager') {
      // Retry a failed picture only on fresh demand.
      const picture = img.parentNode.cloneNode(true);
      img.parentNode.replaceWith(picture);
      img = picture.querySelector('img');
    }
    if (priority === 'high' || !pending.has(index)) img.fetchPriority = priority;
    if (pending.has(index)) return pending.get(index);
    img.loading = 'eager';
    const task = decode(img).catch(error => {
      pending.delete(index);
      throw error;
    });
    pending.set(index, task);
    return task;
  }

  function adjacent() {
    for (const i of gallery.neighbors(requested, slides.length)) {
      if (i !== current) prepare(i).catch(() => {});
    }
  }

  // Someone asked for it: fetched at once, even while the page is still loading.
  async function step(delta) {
    const ticket = ++revision;
    const index = requested = (requested + delta + slides.length) % slides.length;
    if (index === current) return;
    try {
      await prepare(index);
    } catch {
      if (ticket === revision) requested = current;
      return;
    }
    if (ticket !== revision) return;
    slides[current].hidden = true;
    slides[index].hidden = false;
    current = index;
    if (gallery.limited()) gallery.afterLoad(adjacent);
  }

  controls.querySelectorAll('button').forEach((button, i) => {
    for (const event of ['pointerenter', 'touchstart', 'focus']) {
      button.addEventListener(event, adjacent, {passive: true});
    }
    button.onclick = () => step(i ? 1 : -1);
  });
  controls.hidden = false;
  gallery.afterLoad(() => {
    if (gallery.limited()) gallery.afterLoad(adjacent);
    else gallery.fill([1, 5, 2, 4, 3], prepare);
    document.querySelectorAll('img.deferred').forEach(img => {
      img.addEventListener('error', () => { img.src = gallery.plain(img.src) }, {once: true});
      gallery.near(img, () => { img.src = gallery.mobile.matches ? img.dataset.small : img.dataset.src });
    });
  });
})();
