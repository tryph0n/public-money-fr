"""The static site: pages as data, one writer that turns them into HTML files.

The seam: the module of a page names the marts that it reads and gives a function that returns its
content as data (`web.model`: sections, text, links); it writes no HTML and reads no file and no
network. The build (`web.build`) is the one place that reads the marts, with the loader
`core.publish.reader`, and it gives them to the function of the page. One writer (`web.writer`)
turns the content into HTML. So a page module loads, directly or through the modules it imports,
nothing of the writer, the template engine, `huggingface_hub` or a module that reads the network
(`socket`, `http.client`, `urllib.request`, `requests`, `httpx`). A page may import `web.model`,
`web.marts` and the modules of `core` that load none of these, such as `core.publish.hub`. A test
imports each page module in a fresh interpreter and reads `sys.modules`.

Reason: the marts stay on Hugging Face, so a server application can come back if a later feature
needs compute at the time of a visit. It then replaces the writer and keeps the pages and the
loader.

The site depends on the data (`core`, `projects`) and not the reverse: `core` and `projects`
never import this package. The name is `web` and not `site`, because a top-level package `site`
would hide the module `site` of the standard library, which Python imports at start.

Build: `uv run python -m web.build [folder]` writes the pages into a folder that git ignores
(`data/site` by default).
"""
