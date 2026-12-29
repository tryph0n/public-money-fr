# Record 5: The public site is a set of static pages on GitHub Pages

## Context

The site was first a Streamlit application on a free instance of Render, which needs a server at
each visit. Its pages held only text ([issue
357](https://github.com/tryph0n/public-money-fr/issues/357)).

## Decision

The site is a set of static pages on GitHub Pages, with no server at the time of a visit. Reason,
in the words of [issue 357](https://github.com/tryph0n/public-money-fr/issues/357): *"because no
planned page needs a server at the time of a visit, and a free Render instance sleeps after 15
minutes without a visit and takes about a minute to wake"*.

The pages read the published tables of the datasets at the time of the build, not at the time of
a visit. The code of the site is in `web/`, the deploy is in `.github/workflows/pages.yml`, and
its rules are in the section "Site deploy" of the [Pipeline reference](../develop.md#site-deploy).

## Status

Accepted. Made by [issue 357](https://github.com/tryph0n/public-money-fr/issues/357).

## Consequences

- A page cannot compute at the time of a visit. A later feature that needs it needs a server,
  and so a new record that replaces this one. The tables that the pages show stay on Hugging Face,
  so that a server application can come back
  ([issue 357](https://github.com/tryph0n/public-money-fr/issues/357)).
- The site shows the data as of its last build, so a new publish reaches the site only at the
  next deploy.
- The deploy is one more step that can fail after a publish that passed. The site then stays at its
  last build until a later deploy passes, and the workflow opens an issue so that a person knows.
