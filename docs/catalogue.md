# Data catalogue

The catalogue lists the sources of the source manifest: producer, years, grain,
licence, date of last update, status and traps. The date of last update is the one that the
producer states, with the page where it was read; it must be read again when the pinned files of
a source change; for a source of kind `archive`, the pinned data is the header and the selected
series of the file (its `series_sha256`), so a change of the other rows needs no new reading. The Sphinx build writes it from the source manifest
(`core/sources/*.yaml`): one page per source and the table below. A new manifest file adds a page.

## Sources

```{include} _generated/catalogue/table.md
```

```{toctree}
:glob:
:hidden:

_generated/catalogue/*
```
