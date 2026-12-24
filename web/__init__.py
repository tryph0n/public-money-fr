"""The static site: pages as data, one writer that turns them into HTML files.

The seam: the module of a page gives its content as data (`web.model.Page`: title, sections,
text, links) and writes no HTML. One writer (`web.writer`) turns that content into HTML. A page
reads no file and no network: the rows of a mart reach it only through the loader of the data
layer (#317). So a page module loads, directly or through the modules it imports, nothing of
the writer, the template engine, `huggingface_hub` or a module that reads the network (`socket`,
`http.client`, `urllib.request`, `requests`, `httpx`). A page may import `web.model` and the
modules of `core` that load none of these, such as `core.publish.hub`. A test imports each page
module in a fresh interpreter and reads `sys.modules`.

Reason: the marts stay on Hugging Face, so a server application can come back if a later feature
needs compute at the time of a visit. It then replaces the writer and keeps the pages and the
loader.

The site depends on the data (`core`, `projects`) and not the reverse: `core` and `projects`
never import this package. The name is `web` and not `site`, because a top-level package `site`
would hide the module `site` of the standard library, which Python imports at start.

Build: `uv run python -m web.build [folder]` writes the pages into a folder that git ignores
(`data/site` by default).
"""
