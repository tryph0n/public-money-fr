# Data catalogue

The catalogue lists the sources of the source manifest: producer, years, grain, licence, date of
last update, status and traps. The date of last update is the one that the producer states, with the
page where it was read; a publish stops when the pinned checksums of a source do not match that
date ([Changed pins and the series checksum](develop.md#changed-pins-and-the-series-checksum)). The Sphinx build writes it from the source manifest (`core/sources/*.yaml`): one page
per source and the table below. A new manifest file adds a page.

## Sources

```{include} _generated/catalogue/table.md
```

```{toctree}
:glob:
:hidden:

_generated/catalogue/*
```
