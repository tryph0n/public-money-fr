/*
 * The charts of a page. Each `.chart` holds one JSON data block, which web/writer.py writes from the
 * block of web/charts.py: the spec, the options of vega-embed, and the French form of each string
 * of the spec that is not in French typography.
 *
 * The rows of a chart keep their strings as they are, because filters and scales read them as
 * keys. The French form comes in when a text is drawn: `patch` wraps each text of the compiled
 * chart (titles and labels of axes, legends and facets, and text marks) in one Vega function. A chart
 * has no tooltip: web/charts.py refuses one.
 *
 * A chart is drawn when the reader comes near it, and again when the theme in force changes: its
 * colours are in the drawing, which the style sheet does not repaint. It draws with the config of
 * that theme (`window.chartThemes`, from chart-themes.js; `window.themeInForce`, from theme.js), after
 * the font of the site has loaded or 3 s at most, because Vega measures a text with the font that it
 * finds. Its text and its height grow with the font of the browser, which it reads when the page
 * opens (`larger`).
 */
(() => {
  const FUNCTION = "frenchText";

  /* Return the function that gives the French form of a value to show. The longest texts come
     first: a short text inside a long one would change it, and the long one would no longer match. */
  function frenchText(texts) {
    const forms = Object.entries(texts).sort(([a], [b]) => b.length - a.length);
    return function show(value) {
      if (typeof value === "string") {
        return forms.reduce((text, [raw, form]) => text.replaceAll(raw, () => form), value);
      }
      if (Array.isArray(value)) return value.map(show);
      if (value && Object.getPrototypeOf(value) === Object.prototype) {
        return Object.fromEntries(Object.entries(value).map(([key, part]) => [show(key), show(part)]));
      }
      return value;
    };
  }

  /* Return a text of the compiled chart with its French form: a string, a constant or a signal, or
     a list of these (the lines of a title, the rules of a condition). */
  function wrapped(text, show) {
    if (Array.isArray(text)) return text.map((part) => wrapped(part, show));
    if (typeof text === "string") return show(text);
    if (text?.signal) return { ...text, signal: `${FUNCTION}(${text.signal})` };
    if (text?.value) return { ...text, value: show(text.value) };
    return text;
  }

  /* Wrap each text of a compiled chart, in the chart itself and in its groups. */
  function wrapTexts(group, show) {
    if (group.title?.text) group.title.text = wrapped(group.title.text, show);
    for (const guide of [...(group.axes ?? []), ...(group.legends ?? [])]) {
      if (guide.title) guide.title = wrapped(guide.title, show);
      const labels = (((guide.encode ??= {}).labels ??= {}).update ??= {});
      labels.text = wrapped(labels.text ?? { signal: "datum.label" }, show);
    }
    for (const mark of group.marks ?? []) {
      for (const set of Object.values(mark.encode ?? {})) {
        if (set.text) set.text = wrapped(set.text, show);
      }
      wrapTexts(mark, show);
    }
    return group;
  }

  /* A reader who chose a larger font in the browser gets a larger text in the charts too, from the
     14.5 px of the default font to 22 px: over that, two labels of a chart touch. */
  const TEXT = 14.5;
  const LARGEST_TEXT = 22;
  const DEFAULT_FONT = 16;
  const rootFont = parseFloat(getComputedStyle(document.documentElement).fontSize);
  const growth = Math.min(Math.max(rootFont / DEFAULT_FONT, 1), LARGEST_TEXT / TEXT);
  /* The properties of a chart that go with the size of its text. */
  const TEXT_SIZES = /fontSize$|^(labelLimit|labelOffset|labelPadding|height|continuousHeight)$/i;
  const ROWS = new Set(["data", "datasets"]);

  /* Return a size `growth` times larger: a number, or a condition, an expression or a step. */
  function grown(size) {
    if (typeof size === "number") return size * growth;
    if (typeof size?.expr === "string") return { ...size, expr: `(${size.expr}) * ${growth}` };
    if (Array.isArray(size)) return size.map(grown);
    if (size && typeof size === "object") {
      return Object.fromEntries(Object.entries(size).map(([key, part]) => [key, grown(part)]));
    }
    return size;
  }

  /* Return a spec or a config with the sizes of the larger text. */
  function larger(part) {
    if (Array.isArray(part)) return part.map(larger);
    if (!part || typeof part !== "object") return part;
    return Object.fromEntries(Object.entries(part).map(([key, value]) => [
      key,
      ROWS.has(key) ? value : TEXT_SIZES.test(key) ? grown(value) : larger(value),
    ]));
  }

  /* A chart with the parameter `enlarged` (`ENLARGED` of `web/charts.py`) keeps one text size,
     because its names have no place for a larger one. The parameter tells its spec that the reader
     has a larger font, so the flow chart takes its narrow form. */
  const keepsItsText = (spec) => Boolean(spec.params?.some(({ name }) => name === "enlarged"));

  /* Return a chart in its theme, for the font of the browser. A chart whose text grows learns by how
     much from the parameter `text_growth` (`TEXT_GROWTH` of `web/charts.py`). */
  function sized(spec, colours) {
    /* The config goes in the spec, not in the options, so the code that the menu shows draws the
       same chart. The spec has a config of its own for the size of its view. */
    const whole = { ...spec, config: { ...colours, view: { ...colours.view, ...spec.config?.view } } };
    if (growth === 1) return whole;
    const told = { enlarged: true, text_growth: growth };
    const params = spec.params.map((param) => (param.name in told ? { ...param, value: told[param.name] } : param));
    const all = { ...whole, params };
    return keepsItsText(spec) ? all : larger(all);
  }

  /* The state of each chart: `place` is the box of its drawing, `theme` the theme of its drawing,
     `drawn` the view of Vega, `clear` takes the drawing down, `near` tells that the reader sees the place or soon will, `busy`
     that a drawing is under way, and `failed` that no other drawing may start. */
  const charts = [...document.querySelectorAll(".chart")].map((chart) => ({
    chart,
    place: chart.querySelector(".chart-place"),
    data: JSON.parse(chart.querySelector("script").textContent),
    theme: null,
    drawn: null,
    clear: () => {},
    near: false,
    busy: false,
    failed: false,
  }));
  /* One function for the page: a function of a Vega expression is global, like the locales. */
  const show = frenchText(Object.assign({}, ...charts.map(({ data }) => data.texts)));

  /* Put the sentence of failure in the place of a chart. This holds for the life of the page: after
     an error, Vega can leave a drawing that does not follow the controls. */
  function fail(state, ...errors) {
    console.error(...errors);
    state.failed = true;
    state.chart.querySelector(".chart-view").hidden = true;
    state.chart.querySelector(".chart-error").hidden = false;
    const note = state.chart.querySelector(".chart-note");
    if (note) note.hidden = true;
  }

  /* Return the logger of a chart. Vega does not throw an error of an expression, at the first
     drawing or after a new choice in a control: it only gives it to the logger. */
  function loggerOf(state) {
    return Object.assign(vega.logger(vega.Warn), {
      error(...errors) {
        fail(state, ...errors);
        return this;
      },
    });
  }

  /* Wait for the text font of the charts, in the three weights that they use (one file holds all three). A
     font that does not load leaves the fallback font, which Vega then measures: draw all the same.
     So does a font with no answer after 3 s, the time that CSS Fonts 4 (section 4.9, `block`)
     recommends for a text that waits for its font: without a limit, the chart would never draw. */
  async function fontsLoaded() {
    const { font } = window.chartThemes[window.themeInForce()];
    const loads = ["400", "600", "700"].map((weight) => document.fonts.load(`${weight} ${TEXT}px ${font}`));
    const limit = new Promise((resolve) => setTimeout(resolve, 3000));
    await Promise.race([Promise.all(loads), limit]).catch((error) => console.warn(error));
  }

  /* Leave the caption as the one name of a chart. Vega names its frame in English ("Vega
     visualization"), whatever `config.aria` says. A drawing wider than the page scrolls in its
     frame, which must then be a stop of the keyboard, with the name of the chart; a drawing that
     fits needs no stop. Return the observer that follows the two widths. */
  function nameDrawing(chart, frame) {
    const svg = frame.querySelector("svg");
    svg.setAttribute("aria-hidden", "true");
    for (const name of ["role", "aria-label", "aria-roledescription"]) frame.removeAttribute(name);
    const stop = { role: "group", "aria-labelledby": chart.getAttribute("aria-labelledby"), tabindex: "0" };
    function setStop() {
      const scrolls = frame.scrollWidth > frame.clientWidth;
      for (const [name, value] of Object.entries(stop)) {
        if (scrolls) frame.setAttribute(name, value);
        else frame.removeAttribute(name);
      }
    }
    setStop();
    const observer = new ResizeObserver(setStop);
    observer.observe(frame);
    observer.observe(svg);
    return observer;
  }

  /* End the name of each action of the menu with the number of the chart, for a screen reader: the
     menu of each chart has the same words. The label that vega-embed gives would hide the number. */
  function nameActions(chart, view) {
    const number = chart.querySelector(".chart-source .exhibit-number").textContent;
    for (const action of view.querySelectorAll("summary, .vega-actions a")) {
      const hidden = document.createElement("span");
      hidden.className = "visually-hidden";
      hidden.textContent = `, ${number}`;
      action.append(hidden);
      action.removeAttribute("aria-label");
    }
  }

  /* Read what the reader did in the drawing of a chart, and return the function that does it again in
     the next one: the open menu, the scroll of the frame and the focus. A choice in a control is not
     in it, because Vega reads the control at each drawing. The place of the drawing keeps its height
     between the two: Vega measures the page then, and a page that is shorter at that time scrolls up a
     reader who is at its end. */
  function placeIn(view) {
    const stops = () => [...view.querySelectorAll(".chart-wrapper, summary, .vega-actions a")];
    const open = view.querySelector("details").open;
    const { scrollLeft } = view.querySelector(".chart-wrapper");
    const focused = stops().indexOf(document.activeElement);
    view.style.minHeight = `${view.offsetHeight}px`;
    return () => {
      view.style.minHeight = "";
      view.querySelector("details").open = open;
      view.querySelector(".chart-wrapper").scrollLeft = scrollLeft;
      stops()[focused]?.focus({ preventScroll: true });
    };
  }

  /* A chart whose spec gives a width for paper (`PAPER_WIDTH` of `web/charts.py`) takes it on a sheet,
     with its form for the default font: its form for a small screen is higher than the sheet, and made
     smaller to fit, its text could not be read. The drawing follows its frame again on the screen. */
  let printing = false;
  function fitMedium({ drawn, data: { spec } }) {
    const paper = spec.params?.find(({ name }) => name === "paper_width");
    if (!drawn || !paper) return;
    drawn
      .signal("width", printing ? paper.value : drawn.container().clientWidth)
      .signal("enlarged", !printing && growth > 1)
      .run();
  }

  /* Draw a chart in the theme in force, in place of its drawing if it has one. The browser paints
     no empty frame between the two: `vegaEmbed` waits for no task when the rows are in the spec. */
  async function draw(state) {
    const { chart, data: { spec, options } } = state;
    const view = chart.querySelector(".chart-view");
    const putBack = state.theme ? placeIn(view) : () => {};
    state.theme = window.themeInForce();
    state.clear();
    state.drawn = null;
    const embedded = await vegaEmbed(view, sized(spec, window.chartThemes[state.theme]), {
      ...options,
      logger: loggerOf(state),
      expressionFunctions: { [FUNCTION]: show },
      patch: (compiled) => wrapTexts(compiled, show),
    });
    state.drawn = embedded.view;
    if (printing) fitMedium(state);
    const observer = nameDrawing(chart, embedded.view.container());
    state.clear = () => {
      observer.disconnect();
      embedded.finalize();
    };
    view.querySelector("summary").textContent = options.i18n.CLICK_TO_VIEW_ACTIONS;
    nameActions(chart, view);
    putBack();
  }

  /* One wait for the page, from its start: a chart drawn after a scroll finds the font. */
  const fonts = fontsLoaded();
  /* Draw a chart, unless it has the theme in force. One drawing of a chart runs at a time; it reads
     the theme when it starts, and a theme that changes meanwhile starts the next one. */
  async function update(state) {
    if (state.busy) return;
    state.busy = true;
    try {
      await fonts;
      while (!state.failed && state.theme !== window.themeInForce()) await draw(state);
    } catch (error) {
      fail(state, error);
    }
    state.busy = false;
    state.chart.querySelector(".chart-wait").hidden = true;
  }

  for (const { chart, data: { spec } } of charts) {
    const filters = chart.querySelector(".chart-filters");
    if (filters) filters.hidden = false;
    const height = spec.height * (keepsItsText(spec) ? 1 : growth);
    if (height > 0) chart.style.setProperty("--plot-height", `${height}px`);
  }

  /* The words of a view: their hidden field takes the choice, and tells the charts, which listen to it.
     The event of the word then goes up to the document, where `download.js` reads the field. */
  for (const group of document.querySelectorAll(".chart-filters fieldset")) {
    group.addEventListener("input", ({ target }) => {
      const held = group.querySelector('input[type="hidden"]');
      held.value = target.value;
      held.dispatchEvent(new Event("input"));
    });
  }

  /* Draw a chart when its place is within one screen of the reader. The place is the box of the
     drawing, not the figure: the figure holds the table of the chart, which is much taller, so a
     reader far below the drawing, in a row of the table, would count as near it. A chart takes its
     real height when it is drawn: scroll anchoring then keeps in place what the reader sees below
     it. A browser with no scroll anchoring draws no chart above the screen, so a link to a place of
     the page lands on it. */
  const above = CSS.supports("overflow-anchor", "auto") ? "100%" : "0px";
  const observer = new IntersectionObserver(
    (entries) => {
      for (const { target, isIntersecting } of entries) {
        const state = charts.find(({ place }) => place === target);
        state.near = isIntersecting;
        if (state.near) update(state);
      }
    },
    { rootMargin: `${above} 0px 100%` },
  );
  for (const { place } of charts) observer.observe(place);

  /* A chart far from the reader waits for its turn to take a new theme. */
  window.addEventListener("themechange", () => {
    for (const state of charts) if (state.near) update(state);
  });
  /* A printed page has all its charts. The browser prints when the listener and the drawings that it
     starts have ended, as they wait for no task. */
  for (const [event, value] of [["beforeprint", true], ["afterprint", false]]) {
    window.addEventListener(event, () => {
      printing = value;
      charts.forEach(fitMedium);
      if (printing) charts.forEach(update);
    });
  }
})();
