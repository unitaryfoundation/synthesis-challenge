# Shortcuts for contributors. Every target runs from the repository root, and all but `help` need uv
# (https://docs.astral.sh/uv/) and, once per clone, `uv sync --frozen --group dev`.
#
#   make help                                this list (the default goal)
#   make tasks [JSON=1]                      every task and family, with the best local figures
#   make frontier TASK=<id> [JSON=1]         a task's or a family's local Pareto frontier and ancilla cells
#   make targets [TASK=<id>] [JSON=1]        what a new entry has to reach on a task (all tasks if TASK is unset)
#   make recent [LIMIT=<n>] [JSON=1]         the last merged entries and the newest fieldnotes
#   make negatives [TASK=<id>] [JSON=1]      what past attempts found, and what would make a retry worthwhile
#   make test                                the whole test suite
#   make verify ID=<id>                      the verifier's receipt for submissions/<id>/
#   make format [BASE=<ref>]                 rewrite submission.json files in canonical form
#   make preflight AUTHOR=<login> [BASE=...] [PR=<N>]  every pull-request check, run locally against the upstream base
#   make hooks                               install the pre-commit and pre-push git hooks
#   make site                                build the board into build/site
#
# The first five only read the checkout.

.DEFAULT_GOAL := help
.PHONY: help need-uv tasks frontier targets recent negatives test verify format preflight hooks site

PY := uv run --frozen python
JSONFLAG = $(if $(JSON),--json,)

help:
	@sed -n 's/^#   \(make .*\)/  \1/p' $(firstword $(MAKEFILE_LIST))

# Stops with an install hint when uv is missing. A PY= given on the command line replaces uv, so it skips this.
UV_HINT = command -v uv >/dev/null 2>&1 || { \
	echo "uv is not installed. Install it with: curl -LsSf https://astral.sh/uv/install.sh | sh" >&2; \
	echo "or see https://docs.astral.sh/uv/getting-started/installation/ and then run: uv sync --frozen --group dev" >&2; \
	exit 127; }

need-uv:
	@$(if $(filter file,$(origin PY)),$(UV_HINT),true)

tasks: need-uv
	$(PY) cli/synth.py tasks $(JSONFLAG)

frontier: need-uv
	@test -n "$(TASK)" || { echo "usage: make frontier TASK=<task or family id>"; exit 2; }
	$(PY) cli/synth.py frontier $(TASK) $(JSONFLAG)

targets: need-uv
	$(PY) cli/synth.py targets $(TASK) $(JSONFLAG)

recent: need-uv
	$(PY) cli/synth.py recent $(if $(LIMIT),--limit $(LIMIT),) $(JSONFLAG)

negatives: need-uv
	$(PY) cli/synth.py negatives $(if $(TASK),--task $(TASK),) $(JSONFLAG)

test: need-uv
	uv run --frozen pytest -q

verify: need-uv
	@test -n "$(ID)" || { echo "usage: make verify ID=<submission id>"; exit 2; }
	$(PY) cli/synth.py verify $(ID)

format: need-uv
	$(PY) cli/synth.py format $(if $(BASE),--base $(BASE),)

preflight: need-uv
	@test -n "$(AUTHOR)" || { echo "usage: make preflight AUTHOR=<your GitHub login>"; exit 2; }
	@# set -e: a failed fetch stops here, rather than checking against a stale base.
	@set -e; base="$(BASE)"; \
	if [ -z "$$base" ]; then \
		remote=$$($(PY) -c "import sys; sys.path.insert(0, 'cli'); import synth; print(synth.default_upstream_remote())"); \
		git fetch -q "$$remote" main; \
		base="$$remote/main"; \
	else \
		case "$$base" in */*) \
			r="$${base%%/*}"; b="$${base#*/}"; \
			if git remote get-url "$$r" >/dev/null 2>&1; then git fetch -q "$$r" "$$b"; fi ;; \
		esac; \
	fi; \
	$(PY) cli/synth.py preflight --author $(AUTHOR) --base "$$base" $(if $(filter command line,$(origin PR)),$(if $(PR),--pr-number $(PR),),)

hooks: need-uv
	$(PY) cli/synth.py hooks

site: need-uv
	$(PY) site/build.py --out build/site
