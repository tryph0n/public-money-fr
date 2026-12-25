/*
 * The theme switch: Système (the default), Clair or Sombre.
 *
 * The inline script in <head> applies a stored choice before the first paint. This script
 * shows the switch, checks the radio of the theme in force, stores a new choice and follows
 * the choice of another tab. The storage key comes from the `data-key` of its script tag.
 * Without the key or the switch, the switch stays hidden, and the page keeps the theme that
 * the inline script set.
 */
(() => {
  const KEY = document.currentScript.dataset.key;
  const root = document.documentElement;
  const control = document.querySelector(".theme-switch");
  if (!control || !KEY) return;

  function apply(value) {
    if (value === "light" || value === "dark") root.dataset.theme = value;
    else delete root.dataset.theme;
    control.querySelector(`input[value="${root.dataset.theme || "system"}"]`).checked = true;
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
})();
