# Shortcuts for contributors. Every target runs from the repository root.
#
#   make test                                the whole test suite
#   make verify ID=<id>                      the verifier's receipt for submissions/<id>/
#   make format [BASE=<ref>]                 rewrite submission.json files in canonical form
#   make preflight AUTHOR=<login> [BASE=...] [PR=<N>]  every pull-request check, run locally against the upstream base
#   make hooks                               install the pre-commit and pre-push git hooks
#   make site                                build the board into build/site

.PHONY: test verify format preflight hooks site

PY := uv run --frozen python

test:
	uv run --frozen pytest -q

verify:
	@test -n "$(ID)" || { echo "usage: make verify ID=<submission id>"; exit 2; }
	$(PY) cli/synth.py verify $(ID)

format:
	$(PY) cli/synth.py format $(if $(BASE),--base $(BASE),)

preflight:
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

hooks:
	$(PY) cli/synth.py hooks

site:
	$(PY) site/build.py --out build/site
