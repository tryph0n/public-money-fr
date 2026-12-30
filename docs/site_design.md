# Site design

This page gives the design rules of the site, with the reason of each, so that a new page or a new
project follows them without asking again. The site is in French; this page quotes its texts.

A project is a row of numbered tabs, always visible. A page is a paper folder: it
has the colour of its tab, its title is a question, its charts and tables lie on white sheets, and
its end opens the next folder.

## Names, order and folder colours

The project « Finances publiques » has eight pages, in this order. The first page has a name other
than the project, because one name for both hides the other pages. Each tab and each folder label
has its number, and no text says « le dossier bleu », because some folder colours are close (4 and
5, 6 and 7). The title (`h1`) of a page is its question.

| | File | Name | Question | Light | Dark |
|---|---|---|---|---|---|
| 1 | `finances-publiques.html` | Vue d’ensemble | Que dépense l’État, et avec quel argent ? | `#a3dcf7` | `#14547a` |
| 2 | `recettes-et-solde.html` | Recettes et solde budgétaire | Combien l’État encaisse-t-il, et que manque-t-il à la fin de l’année ? | `#ffd657` | `#73490b` |
| 3 | `depenses.html` | Dépenses | L’État dépense-t-il ce que le Parlement a voté ? | `#86dacb` | `#0b4f4c` |
| 4 | `ce-que-l-etat-possede-et-doit.html` | Patrimoine et dettes de l’État | Que possède l’État, et combien doit-il ? | `#afc0ff` | `#303c8c` |
| 5 | `administrations-publiques.html` | Toutes les administrations publiques | Et avec les collectivités locales et la Sécurité sociale ? | `#cdd7ff` | `#283163` |
| 6 | `budget-vote.html` | Cohérence du budget voté | Le budget voté est-il cohérent avec les finances publiques ? | `#c6ccd5` | `#414857` |
| 7 | `budget-execute.html` | Cohérence de l’exécution | L’exécution est-elle cohérente avec les finances publiques ? | `#d9dde4` | `#353b48` |
| 8 | `ecarts-marquants.html` | Écarts marquants | Où le budget s’est-il éloigné de ce qui était voté ou prévu ? | `#ffffff` | `#1d212b` |

- No address of a page changes, because other sites link them. The `id` of a section keeps its value
  too, for the same reason: it stays on the section, or goes on the fold that takes its content. The
  folder of the next page has the id `pour-aller-plus-loin` when no section or fold has it.
- A second project chooses its folder colours with its first page, because its pages are not known.
- Sécurité, Élection 2027 and « À propos des données » are not in a project: a plain sheet with the
  outline of a folder, no tabs, no folder colour and no next folder.

## Colours of the data and of the page

| Role | Light | Dark |
|---|---|---|
| Spending | `#009088` | `#22b2a6` |
| Revenue: line and outline / inside of a bar | `#a17606` / `#f0be3c` | `#c4923a` / `#c4923a` |
| Balance | `#a10967` | `#c2417f` |
| Debt | `#4656d3` | `#8993e4` |
| Comparison (other years, other series) | `#7c8290` | `#8b93a5` |
| Desk (page background) / sheet | `#f1f2f4` / `#ffffff` | `#13161d` / `#1d212b` |
| Text / second text | `#1b2030` / `#474d5c` | `#eceef3` / `#b3b9c7` |
| Thin line / border of a control | `#d5d8de` / `#7c8290` | `#3a4150` / `#80899b` |
| Trunk of the flow chart / text on a folder | `#1b2030` / `#1b2030` | `#b3b9c7` / `#f4f5f8` |

- **A colour is a meaning, not a decoration.** No text, link, button or decoration has a data
  colour. Links and the focus ring have the text colour.
- **Filled means done, an outline means voted, dashes mean a forecast.** A gap is always filled. On
  the pages of national accounts an outline means a forecast, not a vote, and the key says so.
- **Data colours, controls and second text are never on a coloured folder**, because their contrast
  there can fall under WCAG 2.2.
- **A revenue bar always has its 1 px outline**, because its inside alone has a contrast of 1.73 on
  the light sheet. The comparison grey beside spending needs a second sign (a thinner line, a name
  at the end), because some colour-blind readers cannot tell them apart.
- **A gap has the colour of what it measures.** The gap of « Dépenses » and the staff have the
  spending colour, because they are spending and the jobs that it pays. The gaps of pages 6 and 7 have the balance colour, and so does the debt gap of
  page 7, because it stands beside the gap of the balance, against the plan and on the same scale;
  its title says « dette ». Growth is apart.
- **The amounts passed on to local authorities and the European Union have the revenue colour**,
  because the State collects this money and does not spend it itself.
- **No green and red, no arrow, no word that judges a gap.** A gap is a measure: the site does not
  say that it is good or bad (see the [wording rules](wording_rules.md)). No rank either.
- **The accounting system is named** in the title or the source line of each chart (« comptabilité
  budgétaire de l’État », « comptabilité générale de l’État » or « comptabilité nationale », or the name of the series, for the two series in no system), and
  one chart never holds two systems ([accounting worlds](tests_common_rules.md#accounting-worlds)).
  A chart says « solde budgétaire de l’État » or « solde public », not « solde » alone, at first
  use.

## Text and spaces

- **Fonts.** Young Serif (one weight) for the name of the site and the titles; Rethink Sans (weights
  400 to 800) for the rest, charts included. Both are under the SIL Open Font License 1.1, they have
  no Reserved Font Name, so they keep their names, and the footer of each page names them and links
  their licence files. Neither source holds the narrow no-break space (U+202F), which the site sets
  before `? ! ;` and between a figure and its unit; the build script of the fonts adds it, and a
  test checks that each character of each page is in the font of its text (see
  [Fonts](develop.md#site-colours-and-fonts)). The digits of Rethink Sans are 0.60 em wide at weight 400,
  so a table of four years and the names of the narrow flow chart are sized for that width.
- **Sizes**, in px at the default browser font: `h1` 31 to 56, `h2` 26 to 34, `h3` 22, figure of a
  chart 24, first sentence 19, text 17, controls and table heads 16, notes, captions and tabs 15.
  Nothing on a page is smaller; the text of a chart is 14.5, and grows with the browser font up to
  22 px, except in the charts of the [limit](#charts).
- **Spaces**: 4, 8, 12, 16, 24, 32 and 48 px. Page margin 48, 28, 20 or 16 px. Widest content 1,344
  px. A line of text stops at 68 characters, because a longer line is harder to follow. The title of
  a page and the one-line note of the small charts may be wider, because each is read at a glance and
  its second line would push the first chart down.
- **Corners**: 12 px on top of a tab, 6 px on a control, none on a sheet. No shadow, no gradient.
- **Units**: sizes are in `rem` and breakpoints in `em`, so a larger browser font gets the narrower
  layout. The breakpoints, at the default font, are 1180, 1099, 939, 859, 799, 719, 559, 320 and 304
  px. The last one is for a phone with a large font: a long word of a title may take a hyphen there.
  From 320 px a verb and its pronoun (« dépense-t-il ») stay on one line of each title, from the
  question of the page to the one of a warning.
- **French text**: the typographic apostrophe `’` (U+2019); a narrow no-break space (U+202F) before
  `; ? ! %`, before a unit and between thousands; a no-break space (U+00A0) before `:` and `»` and
  after `«`. The functions of the site set these spaces, also in text that a script writes.

## Navigation

- **Header**: the name of the site, then « Finances publiques », « Sécurité », « Élection 2027 » and
  « À propos des données » as plain links.
- **Tabs**: an ordered list of links in a `nav`, always visible, also without JavaScript, one row
  from 940 px, two rows of four below, four rows of two on a phone. The current one has
  `aria-current="page"`, a heavier weight and a bar in the text colour, so colour is not the only
  sign; below 940 px it also has a frame, because most rows do not touch the folder.
  Never `role="tablist"`: these are links. At 760 px and less, tabs keep square bottom corners, so
  that they still look like folders. A name is never cut, also with a browser font at 200 %.
- **One list is the project**: its name and its pages, each with the key of its folder colour. The
  tabs, the numbers, the next folder, the home page and the browser title come from it, so a page
  added to the project cannot be forgotten.
- **Browser title**: « Vue d’ensemble – Finances publiques – Argent public », and
  « Sécurité – Argent public » for a page outside a project.
- **Next folder**: each page of the project ends with the summary of the next one, and the last page
  with the first, because no page is a dead end. The summary is the question, the answer with the
  last figures, and up to three small drawings. The drawings follow the forms of the charts, with no
  axis and no value on a bar, and a note gives the unit, the years and the accounting system.
  They are hidden from screen readers, because the answer beside them gives the result. A page whose
  data are not published shows its question alone.
- **Home page**: its title, then the project with the folders of its pages one under the other, never
  a grid of cards: the order of the questions is an order of reading. Each tab stands further right
  than the one above. The first folder has the three amounts of « Vue d’ensemble », with the link to
  their table. Then « Le reste du site » names the three other pages. The page loads no chart script.
- **Footer**: the choice of the theme, the statement « Site indépendant et non officiel », the
  fonts and their licences, and the licence line of Vega on a page with charts. It has two columns
  from 940 px.

## Order of a page

Question, contents, first chart, search or other charts, « Avant de comparer », folds, sources, next
folder. The first chart must show in the first screen, so there is no block of key figures and no
block of key points before it: each figure goes beside its chart, and each key point in « Avant de
comparer » or in a fold.

- **Limits of the head**: at the default font, the first drawing of the home page and of pages 1 to 7
  starts at most 800 px from the top on a phone of 390 px, and 600 px at 760, 960 and 1440 px. The
  spaces over it are the small ones of the scale, 8 to 16 px, so that a question of one more line
  still holds; the tabs and the question are never cut for it.
- **The chart comes first in its section**, then the paragraphs that explain it. A later section has
  a text before its chart only when the reader needs it to read the drawing or to choose (what a
  mission is, what an ETPT counts); the first section of a page never has one. The title of a chart
  is its question alone, the line of the figure says what the last value means, and the first
  paragraph under the chart defines the gap: a definition in the title gave it five lines on a phone.
- **A wide screen uses its width, not its height.** From 1180 px the words of a chart (its sentence,
  its source and its links) stand in a column beside the drawing, as the notes in the margin of a
  printed account: the sentence is read with the bars that it speaks of, and the drawing keeps the
  proportions that it has on a tablet in place of a strip as wide as the sheet. The table under them
  keeps the whole sheet. One paragraph stands beside the heading that it explains, and two stand
  side by side. Below 1180 px all is one column, because the drawing would be narrower than the 620
  px that the flow chart needs.
- **Target of the height**: at 1440 px, with the folds closed, « Dépenses » is at most 6,000 px high
  and « Écarts marquants » 6,500 px. They had 5,984 and 6,352 px on 30 December 2026. The test
  of these two heights reads the small tables of the tests, not the published ones, because new data
  can change them with no change of the code. When a page passes its target, a list shows 4 entries
  before its button and not 5; no content is removed.
- **A list of findings is a register.** From 940 px an entry has its years and its name on the left,
  its figures and its files on the right, over one hairline, as a line of an account. The figures of
  a list keep their columns, so the eye goes down them. What is the same for all entries is said
  once: « Sources et méthode » links the catalogue that describes the columns, and the sentence on
  spending with no vote stands above its list ([rule 5](highlights_rules.md)).
- **The search of the lists** is one field, never in a box of its own. The lists are words under it,
  or beside it from 1180 px, and one `select` below 940 px.
- **« Avant de comparer »** holds one to three questions, each a caveat that changes how the chart
  above reads. The caveats are independent, so they stand side by side where each keeps a line of 22
  rem. It is absent from a page with no chart. Other caveats, long tables and definitions go
  in folds.
- **« Sources et méthode »** keeps a short register open: the link to the method, then one line for
  each producer, with its sources, their links and their dates of update. A producer with more than
  three sources has their number, which leads to the fold. On a wide screen a register of more than
  six producers takes two columns, as an index does. The fold holds the licence, the credit, the
  notices, the changes and the ids of each source, because these texts serve a reuser and took a
  third to a half of a page. It is open on paper. The files to download are a list of lines, with
  what holds for all said once over them.
- **At 559 px and less** the contents become one closed fold, « Sur cette page », because its links
  push the first chart down.
- **Figures, years, counts, extremes and sign words** (« déficit » or « excédent », « de plus » or
  « de moins ») are computed at the build, because the data change each month. Exception: a figure
  of one dated document, with its link. The browser computes no gap, sum or name, because a
  subtraction in the browser gives a false gap to missions that the site calls « non calculable ».
- **A missing value** is « pas de valeur » (no amount in the source) or « non calculable » (a gap
  that cannot be computed), with the reason, never 0 or a blank. In a chart: « n. c. ».

## Charts

The charts are Vega-Lite. A chart reads alone: its title; the last figure with its unit and its
year; a key when there are two stages; the drawing; one visible sentence from the data (first, last
and highest values with their years, and the lowest for a balance or a gap; a balance that is never
above zero gives its smallest and its largest deficit; the balance sheet gives only its lowest
value, and the staff chart no extreme; a chart of one year gives its highest value with its name);
the source line, with the number of the chart; the links « Voir le tableau » and
« Télécharger (CSV) ». Each chart has its table and its file, and a chart has no tooltip and no
second axis. The build refuses a chart that lacks its table, its source, its accounting system or
its sentence, and names it.

- **The last figure is measured**: a forecast is never the figure of a chart, and a last year with no
  value gives the last measured year. The sentence then says « Pas de valeur ensuite. », « Non
  calculable ensuite. » for a gap, or « Des prévisions ensuite, jusqu’en 2028. »
- **The number is in the source line**, not in the title: the texts cite it, also on paper, and a
  title that is a question reads better without it.
- **A larger browser font** gives a larger text and a higher drawing, from 14.5 to 22 px. The page
  reads the font when it opens, so a reader who changes it opens the page again. The flow chart
  keeps its text in its narrow form (see below).

| Data | Form |
|---|---|
| One amount by year, up to 25 years | Bars at 66 % of the step. A value on the first and last bars, on all when they fit |
| Several amounts to compare | One chart each, side by side, same scale, zero lines level |
| Voted and done | Two bars side by side: outline, then filled |
| A level over more than 25 years, or by month | A 3 px line, no area. A dot and a value at the last measured point, and the first value |
| A forecast | The same line in dashes `6 5`, with the word « prévision » above it and its last value in normal weight. As a bar: an outline of 1.5 px with no fill |
| A gap | Filled bars from zero, the sign on the value. Over 25 years: at least 3 px wide, values only on the lowest, highest and last bars |
| Two series in one chart | Only with the same unit and accounting system. The first 3 px, the second 1.8 px, each named at the end of its line |

- Bars start at zero. The same kind of data is drawn in the same way on every page, by one shared
  function for each form (`web/chart_forms.py`, see [Chart scripts](develop.md#chart-scripts)).
- **The unit** stands over the drawing, on the left, and no axis has a title: the years need none, and
  a title along the axis of the values takes the width that a phone lacks.
- **The bars of two stages have no value**: two values do not fit over one year, and the table gives
  them.
- **The chosen year among others** is a 3 px line in front of the other years, which are in 1.2 px grey
  lines. Its year and its last value are at its end. Two views are words side by side over the chart,
  as the theme is: the total since January, or the bars of each month alone.
- **Break of 2023** in the net amounts of the budget: a line in dashes `5 5` between 2022 and 2023,
  labelled « Rupture de 2023 », on each chart that has it. The table repeats it as a line across.
  The sentence of such a series starts in 2023, because the amounts before do not compare directly.
  National accounts have no such break.
- **Reference lines** (3 %, 60 %, a year): dotted, 1.4 px, second text colour, named at the left end
  above the line. When a bar or a value is there, the name stands over the drawing beside a piece of
  the line. The name of a year with no room on either side becomes the year alone.
- **A missing year** shows « n. c. » on the zero line when the year has at least 24 px and no
  low value of the year beside it needs the room; else an empty place. The years are named under the chart at any width, or in the sentence of the chart when
  the reader chooses what it draws. A gap of zero has no bar, and the text says so.
- **Year labels** are under their bar with a 4 px tick: the first and last years, and between them
  only years of one regular step (10 over 25 years, else a step that fits) that leave 12 px between
  two labels. In a narrow chart: 2013, 2019, 2025.
- **The last value of a gap** stands on the side of zero of its sign, also when a longer bar beside it
  moves it away from its own bar: a reader takes a value under the zero line for one below zero. In
  a drawing too narrow for it and the lowest or the highest value of that side, it is left out: at
  the end of the longer bar it would read as the value of that bar, and the last figure gives it.
- **The first value of a line** follows the same rule: the lower one of two lines near zero is left
  out, because its place is under the zero line. The table gives it.
- No label covers another label, a bar or an axis label, at any width of the page.
- **The flow chart** has the inflows on the left, a dark trunk with the total, and the outflows on the
  right. The height of a band is its amount, on the same scale and in the same order each year. A band
  has 40 % opacity and ends in a bar of the full colour, with its name and amount. An end bar is at
  least 3 px high, so that a small amount shows, and the text says so. Under 720 px the chart is two
  lists of bars with the same data. With a larger browser font it takes this narrow form instead of a
  larger text, because its names are placed at the build. No name is cut. On paper it has its trunk
  from any screen and any font: the two lists are higher than a sheet, and made smaller to fit, their
  text could not be read.
- **What not to draw**: an area under a line, a second axis, a tooltip, a rank.

## Tables, folds and focus

- A long table shows its first 10 rows (6 for the staff table), then a button « Afficher les n
  autres lignes ». Without JavaScript, no row is behind a button, and a table of one chosen year
  says which year it shows and links the file with every year. Each table has a caption with its
  unit and its years. The caption of a table that follows the choices of the reader ends with them
  (« Emplois votés, ETPT exécutés et écart, par mission, 2023 »).
- On a phone, a table of up to five columns puts the name on its own line, and a column of phrases on
  a line under the figures; a wider one scrolls in its box, with the first column fixed, and the box
  keeps its name and its keyboard stop. A table of four years shows its last column with no scroll at
  390 px. With a larger browser font, the figures of a row take two lines, then one line each, so that
  a table of up to five columns does not scroll at 390 px up to a font of 200 %.
- A fold can hold any block. A link to a fold or to an element in it opens the fold. On paper, the
  folds are open and the rows behind a button print; a row that a filter leaves out does not. The
  contents and the folder of the next page do not print, because a link leads nowhere on a sheet.
- After the button of a table, the focus goes to the first row that it shows. After a choice, the
  focus stays on the control (WCAG 2.2, 3.2.2), and a hidden status text for each table that
  follows the control gives the number of the table, the choice and the number of rows.

## Widths and accessibility

- No page scrolls sideways at 320, 390, 760, 960 and 1440 px, also with the browser font at 200 %
  at 390, 760 and 1440 px, and no text covers or leaves its box. With the text spacing of WCAG 2.2,
  1.4.12, no content is lost.
- Text has a contrast of 4.5:1 on each of its backgrounds in both themes; a data line, an outline
  and the border of a control have 3:1 on the sheet. The light and the dark theme both follow these
  values, and a reader who chose a theme keeps it.
- Each target is at least 24 px in both directions, and the focus ring is 3 px and never hidden
  (WCAG 2.2, 2.5.8 and 2.4.7).
- Colour is never the only sign: a weight, an outline, a name or a dash comes with it.
- No two links or buttons of a page have the same accessible name with different targets: the name
  starts with the visible words, then hidden words name the chart, the entry or the file.
- A list with no marker (`list-style: none`) outside a `nav` has `role="list"`. Safari does not say
  such a list to a reader who uses VoiceOver ([MDN, `list-style`, section
  Accessibility](https://developer.mozilla.org/en-US/docs/Web/CSS/list-style#accessibility)), and
  the W3C allows the redundant role for this case
  ([ARIA in HTML](https://www.w3.org/TR/html-aria/#avoid-specifying-redundant-roles)).
- With forced colours, tabs, folders and sheets keep an edge, and the current tab and the checked
  option differ from the others.
- The page works without JavaScript: texts, tables, folds and contents. A sentence shown without
  JavaScript names no control and no file that is not there.

## The image for shared links

`preview.png` is what another site shows with a link of the site, often only 400 px wide, so it has
one idea: the budget that was voted next to the budget that was spent, by year.

- It looks like the page « Vue d’ensemble »: one folder with its tab, which holds the name of the
  site, and one white sheet. A voted budget is an outline and a spent one a full bar, as on the
  site, and a key over the bars names the two.
- Its only words are the name, the key, and the first and last year. Each one is at least 42 px
  high in the image of 1,200 px, so that it can be read at a third of that size, and stays 60 px
  from the left and right sides, because some sites crop the image.
- It gives no amount and no gap, because a figure goes false when the data change and nobody sees
  it on another site. The bars start at zero.
- A published total that differs from the sum of its lines is drawn as that sum, because the image
  has no room for the mark and the note of the page. The source gives for the spending of 2019 to
  2021 the total of the year before.
- The dashed line is the break of 2023, as in the charts. It has no name in the image; the text
  that describes the image and the pages explain it.

## What not to do

- Green and red, or arrows, that judge a gap; a rank of missions or years.
- Cards with shadows, gradients, glass effects, decorative shapes.
- Icons, emoji, a flag or the Marianne: the site is independent and not official.
- A data colour on a text, a link or a decoration.
- A chart text below 14.5 px, or any other text below 15 px.
- A second chart engine, because it needs its own themes, tests and print rules: Vega-Lite draws all
  charts, and only the small drawings of the folders are SVG made at the build. The image for shared
  links is a file made before the build ([The image for shared links](#the-image-for-shared-links)).
