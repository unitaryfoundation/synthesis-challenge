# Fieldnotes (`fieldnotes/`)

Dated exploratory notes on failed, abandoned, or negative synthesis attempts. Fieldnotes are rendered on the board's Fieldnotes page so contributors can share what did not work and save others from repeating dead ends.

## Format and rules

- **Filename:** `fieldnotes/YYYY-MM-DD-<slug>.md`, directly in this directory, with a slug of lowercase `[a-z0-9-]`. The prose check refuses any other new file here, because the board would not show it. Submit fieldnotes in their own pull request, separate from any submission under `submissions/<id>/`.
- **Size and encoding:** regular UTF-8 file, up to 32 KiB.
- **YAML frontmatter (`verify/frontmatter.py`):**
  - Start the file with a block delimited by `---` lines.
  - Every non-blank line must be `key: value` with a lowercase key (`[a-z][a-z0-9_-]*`) at column 0, and no key may appear more than once in any letter case.
  - Required: `author: "@<your-github-login>"`, matching the GitHub account that opens the pull request.
  - Recommended: `title`, `date` (by convention `YYYY-MM-DD`; the format is not checked), and `task` (the target task id from `suite/suite.json`, or several separated by commas; leave it out for a note about the whole suite). The prose check refuses an id that is not in the suite.
- **Order on the page:** newest first, sorted by the frontmatter `date` value compared as text, then by filename. The date in the filename does not set the order, so give `date` in `YYYY-MM-DD` form for it to sort correctly.
- **Ownership:** only the author credited in a fieldnote's `author:` line may later modify or delete it, and the `author:` line may not change.
- **Rendered Markdown subset:** headings (`#`–`####`), paragraphs, bullet lists, **bold**, inline code, fenced code blocks, pipe tables, and `https://` or `http://` links (rendered by `site/site_render.py`). Anything else is shown as literal text: numbered lists, italics, block quotes, level-5 headings, and relative links are not rendered, and images are not embedded.
- **Tables:** a GitHub pipe table, a header row and then a delimiter row with as many cells (`|---|---:|`; a colon sets the alignment), ends at a blank line. Its cells take the same inline subset as a paragraph. A table without a matching delimiter row stays literal text. On a narrow screen a table scrolls sideways in its own box, so prefer one to a fenced block of hand-aligned columns.
- **Prose check (`verify/check_prose.py`):**
  - Cite only paths that exist in this repository, or explicitly name and pin an external source. A pinned external source does not cover a path that starts with one of this repository's top-level directories and ends in a known file extension; see [`../notes/README.md`](../notes/README.md).
  - Never cite gitignored working output or absolute local filesystem paths.
  - Before opening a pull request, remove leftover scaffolding: HTML comments (including the instruction comment in the template), unticked checklist boxes, capitalised to-do, fix-me and to-be-decided markers, and the unedited `synth submit` draft footer. Other placeholders, such as a leftover `<task-id>`, are not caught, so replace them yourself.

Start from [`TEMPLATE.md`](TEMPLATE.md) when writing a new fieldnote. See [`../SUBMIT.md`](../SUBMIT.md) for full details.
