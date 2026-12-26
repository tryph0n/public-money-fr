/*
 * The charts of a page. Each `.chart` holds one JSON data block, which web/writer.py writes from the
 * block of web/charts.py: the spec, the options of vega-embed, and the French form of each string
 * of the spec that is not in French typography.
 *
 * The rows of a chart keep their strings as they are, because filters and scales read them as
 * keys. The French form comes in when a text is drawn: `patch` wraps each text of the compiled
 * chart (titles and labels of axes, legends and facets, text marks, tooltips) in one Vega function.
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
        if (set.tooltip) set.tooltip = wrapped(set.tooltip, show);
      }
      wrapTexts(mark, show);
    }
    return group;
  }

  const charts = [...document.querySelectorAll(".chart")].map((chart) => ({
    chart,
    data: JSON.parse(chart.querySelector("script").textContent),
  }));
  /* One function for the page: a function of a Vega expression is global, like the locales. */
  const show = frenchText(Object.assign({}, ...charts.map(({ data }) => data.texts)));

  /* Put the sentence of failure in the place of a chart. This holds for the life of the page: after
     an error, Vega can leave a drawing that does not follow the controls. */
  function fail(chart, ...errors) {
    console.error(...errors);
    chart.querySelector(".chart-view").hidden = true;
    chart.querySelector(".chart-error").hidden = false;
  }

  /* Return the logger of a chart. Vega does not throw an error of an expression, at the first
     drawing or after a new choice in a control: it only gives it to the logger. */
  function loggerOf(chart) {
    return Object.assign(vega.logger(vega.Warn), {
      error(...errors) {
        fail(chart, ...errors);
        return this;
      },
    });
  }

  async function draw(chart, { spec, options }) {
    await vegaEmbed(chart.querySelector(".chart-view"), spec, {
      ...options,
      logger: loggerOf(chart),
      expressionFunctions: { [FUNCTION]: show },
      patch: (compiled) => wrapTexts(compiled, show),
    });
    chart.querySelector("summary").textContent = options.i18n.CLICK_TO_VIEW_ACTIONS;
  }

  for (const filters of document.querySelectorAll(".chart-filters")) filters.hidden = false;
  for (const { chart, data } of charts) {
    draw(chart, data)
      .catch((error) => fail(chart, error))
      .finally(() => {
        chart.querySelector(".chart-wait").hidden = true;
      });
  }
})();
