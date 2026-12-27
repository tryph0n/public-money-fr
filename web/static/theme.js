/*
 * The theme of the page: the switch (Système, the default, Clair or Sombre), and the theme in force.
 *
 * The inline script in <head> applies a stored choice before the first paint. This script
 * shows the switch, checks the radio of the theme in force, stores a new choice and follows
 * the choice of another tab. The storage key comes from the `data-key` of its script tag.
 * Without the key or the switch, the switch stays hidden, and the page keeps the theme that
 * the inline script set.
 *
 * The style sheet follows a change of theme by itself. A script that draws with the colours of a
 * theme reads `window.themeInForce()`, and draws again on each `themechange` event of the window.
 */
(() => {
  const KEY = document.currentScript.dataset.key;
  const root = document.documentElement;
  const dark = matchMedia("(prefers-color-scheme: dark)");
  const forced = matchMedia("(forced-colors: active)");

  let printing = false;

  /* Return the theme that the page shows now, "light" or "dark": the choice of the reader, else the
     system theme. Under forced colours the page has the colours of the system, whatever the choice
     (CSS Color Adjustment 1, section 3.1: `color-scheme` computes to `light dark`). On paper it is
     light: browsers leave the backgrounds out by default, and light ink does not read on white. */
  function themeInForce() {
    if (printing) return "light";
    return (!forced.matches && root.dataset.theme) || (dark.matches ? "dark" : "light");
  }

  let told = themeInForce();
  /* Send the event when the theme in force is no longer the last one told. */
  function tell() {
    if (told === themeInForce()) return;
    told = themeInForce();
    window.dispatchEvent(new Event("themechange"));
  }

  window.themeInForce = themeInForce;
  dark.addEventListener("change", tell);
  forced.addEventListener("change", tell);
  for (const [event, value] of [["beforeprint", true], ["afterprint", false]]) {
    window.addEventListener(event, () => {
      printing = value;
      tell();
    });
  }

  const control = document.querySelector(".theme-switch");
  if (!control || !KEY) return;

  function apply(value) {
    if (value === "light" || value === "dark") root.dataset.theme = value;
    else delete root.dataset.theme;
    control.querySelector(`input[value="${root.dataset.theme || "system"}"]`).checked = true;
    tell();
  }

  function store(value) {
    try {
      if (value === "system") localStorage.removeItem(KEY);
      else localStorage.setItem(KEY, value);
    } catch {
      // Storage refused (private mode, policy): the choice lasts for this page only.
    }
  }

  control.hidden = false;
  apply(root.dataset.theme);
  control.addEventListener("change", (event) => {
    store(event.target.value);
    apply(event.target.value);
  });
  window.addEventListener("storage", (event) => {
    if (event.key === KEY) apply(event.newValue);
  });
  /* After the Back button, the browser puts back the radio that was checked when the reader left,
     which is not the theme in force if they chose another one on the next page. */
  window.addEventListener("pageshow", () => apply(root.dataset.theme));
})();
