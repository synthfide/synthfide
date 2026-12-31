import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const source = readFileSync("site/portraits.js", "utf8");
function setup(reduced = true) {
  const pending = new Map(),
    timers = [];
  const style = {
    setProperty(k, v) {
      this[k] = v;
    },
  };
  const buttons = Array.from({ length: 12 }, (_, i) => ({
    dataset: { hero: "lead" + i, scene: "scene" + i, accent: "color" + i, horizon: "50%" },
    addEventListener(key, fn) {
      if (key !== "focus") this[key] = fn;
    },
    setAttribute(k, v) {
      this[k] = v;
    },
    focus() {
      this.focused = true;
    },
    getBoundingClientRect: () => ({ left: 0 }),
    offsetWidth: 55,
  }));
  const strip = { children: buttons, hidden: true, getBoundingClientRect: () => ({ left: 0 }), clientWidth: 360 };
  function take() {
    return {
      dataset: { id: 3 },
      cloneNode: take,
      style: { ...style },
      classList: {
        toggle(k, on) {
          this[k] = on;
        },
      },
      remove() {
        this.removed = true;
      },
    };
  }
  const art = {
    lastElementChild: take(),
    append(t) {
      this.lastElementChild = t;
    },
    replaceChildren(t) {
      this.lastElementChild.remove();
      this.append(t);
    },
  };
  const stage = { style, contains: (e) => buttons.includes(e), querySelector: (s) => (s === ".id-art" ? art : strip) };
  const document = {
    querySelector: () => stage,
    addEventListener(k, fn) {
      this[k] = fn;
    },
  };
  class Image {
    decode() {
      return new Promise((resolve, reject) => pending.set(this.src, { resolve, reject }));
    }
  }
  const gallery = { afterLoad: (fn) => fn(), near() {}, mobile: { matches: false }, limited: () => false };
  vm.runInNewContext(source, {
    document,
    Image,
    gallery,
    matchMedia: () => ({ matches: reduced }),
    setTimeout: (fn) => timers.push(fn),
  });
  assert.equal(strip.hidden, false);
  assert.equal(pending.size, 0);
  function finish(i) {
    pending.get("lead" + i).resolve();
    pending.get("scene" + i).resolve();
    return new Promise((resolve) => setImmediate(resolve));
  }
  return {
    art,
    buttons,
    pending,
    timers,
    finish,
    key: (key, target = buttons[3]) => document.keydown({ key, target, preventDefault() {} }),
  };
}

test("wait for both images, ignore late results and keep the last good pair on failure", async () => {
  const { buttons, art, pending, finish } = setup();
  const first = art.lastElementChild;
  buttons[1].click();
  buttons[5].click();
  pending.get("lead5").resolve();
  await finish(1);
  assert.equal(art.lastElementChild, first);
  await finish(5);
  assert.equal(first.removed, true);
  assert.equal(art.lastElementChild.classList.incoming, false);
  assert.equal(art.lastElementChild.style["--scene"], "url(scene5)");
  assert.deepEqual(
    buttons.filter((b) => b["aria-pressed"]),
    [buttons[5]],
  );
  buttons[0].click();
  pending.get("scene0").reject();
  await finish(0);
  assert.equal(art.lastElementChild.dataset.id, 5);
  buttons[2].click();
  buttons[5].click();
  await finish(2);
  assert.equal(art.lastElementChild.dataset.id, 5);
});

test("arrow keys wrap, move focus, respect search and retain the previous layer during animation", async () => {
  const { buttons, art, timers, pending, finish, key } = setup(false);
  key("ArrowRight", {});
  assert.equal(pending.size, 0);
  const first = art.lastElementChild;
  buttons[0].click();
  key("ArrowLeft");
  await finish(11);
  await finish(0);
  assert.equal(buttons[11].focused, true);
  assert.equal(art.lastElementChild.dataset.id, 11);
  assert.equal(art.lastElementChild.classList.incoming, true);
  assert.equal(first.removed, undefined);
  timers.shift()();
  assert.equal(first.removed, true);
  key("ArrowRight");
  await finish(0);
  assert.equal(art.lastElementChild.dataset.id, 0);
});

for (const file of ["index.html", "zh/index.html"]) {
  test(file + " ships the stage and expires only the Explorer line", () => {
    const html = readFileSync(file, "utf8");
    assert.ok(html.includes(source));
    const deadline = html.match(/data-until="([^"]+)"/)[1];
    const code = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].find((m) => m[1].includes("#getid p"))[1];
    for (const ms of [-1, 0]) {
      let removed = false;
      vm.runInNewContext(code, {
        Date: { now: () => Date.parse(deadline) + ms, parse: Date.parse },
        document: {
          querySelector: () => ({
            dataset: { until: deadline },
            remove() {
              removed = true;
            },
          }),
        },
      });
      assert.equal(removed, ms === 0);
    }
  });
}
