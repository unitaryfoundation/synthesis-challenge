# Entry write-ups (`notes/`)

Optional short Markdown write-ups explaining how a committed submission was synthesized. Each file is named after its submission directory (`notes/<id>.md` for `submissions/<id>/`) and is rendered on that entry's page on the board.

## Format and rules

- **Filename:** `notes/<id>.md`, where `<id>` matches an existing `submissions/<id>/` directory in the same pull request or already on `main`.
- **Size and encoding:** regular UTF-8 file, up to 32 KiB.
- **Rendered Markdown subset:** headings (`#`–`####`), paragraphs, bullet lists, **bold**, inline code, fenced code blocks, pipe tables, and `https://` or `http://` links (rendered by `site/site_render.py`). Anything else is shown as literal text: numbered lists, italics, block quotes, level-5 headings, and relative links are not rendered, and images are not embedded.
- **Tables:** a GitHub pipe table, a header row and then a delimiter row with as many cells (`|---|---:|`; a colon sets the alignment), ends at a blank line. Its cells take the same inline subset as a paragraph. A table without a matching delimiter row stays literal text. On a narrow screen a table scrolls sideways in its own box, so prefer one to a fenced block of hand-aligned columns.
- **Ownership:** include `notes/<id>.md` alongside `submissions/<id>/` in the submission PR, or add/edit/remove it in a follow-up PR opened by one of `<id>`'s listed `authors`.
- **Prose check (`verify/check_prose.py`):**
  - Cite only paths that exist in this repository, or explicitly name and pin an external source (for example, `github.com/org/repo @ <commit>`).
  - A pinned external source does not cover a path that looks like one of this repository's: a path starting with one of its top-level directories (such as `scripts/`, `verify/` or `suite/`) and ending in a known file extension (such as `.py` or `.json`) must exist here. When citing a file from an external repository, write it as a full link or prefix it with that repository's name.
  - Never cite gitignored working output or absolute local filesystem paths.
  - Before opening a pull request, remove leftover scaffolding: HTML comments (including the instruction comment in the template), unticked checklist boxes, capitalised to-do, fix-me and to-be-decided markers, and the unedited `synth submit` draft footer. Other placeholders, such as a leftover `<task-id>`, are not caught, so replace them yourself.

Start from [`TEMPLATE.md`](TEMPLATE.md) when writing a new entry note. See [`../SUBMIT.md`](../SUBMIT.md) for full submission rules.
