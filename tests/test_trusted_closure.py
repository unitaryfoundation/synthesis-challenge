"""Meta-tests enforcing that verify/ holds only live trusted code and pinned checks (issue #649)."""

import ast
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
VERIFY_DIR = ROOT / "verify"
if str(VERIFY_DIR) not in sys.path:
    sys.path.insert(0, str(VERIFY_DIR))

import verify  # noqa: E402

# Standalone CLI / CI helpers under verify/ that are not imported by verify/verify.py.
STANDALONE_VERIFY_MODULES = {
    "attribution",
    "frontmatter",
    "main_health_issue",
    "mirror_blob",
    "pr_diagnosis_comment",
    "references",
    "run_pr_checks",
    "shards",
    "sweep_scope",
    "verify_changed",
    "worker_pool",
}


def _local_imports(path: pathlib.Path, known: set[str]) -> set[str]:
    """Return local verify/ module names imported anywhere in `path` (including inside functions)."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                name = alias.name.split(".")[0]
                if name in known:
                    found.add(name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            name = node.module.split(".")[0]
            if name in known:
                found.add(name)
    return found


def _verifier_closure() -> set[str]:
    known = {p.stem for p in VERIFY_DIR.glob("*.py")}
    seen = set()
    stack = ["verify"]
    while stack:
        mod = stack.pop()
        if mod in seen:
            continue
        seen.add(mod)
        for dep in _local_imports(VERIFY_DIR / f"{mod}.py", known):
            if dep not in seen:
                stack.append(dep)
    return seen


def test_every_non_check_module_in_verify_is_in_closure_or_allowlisted():
    closure = _verifier_closure()
    all_modules = {p.stem for p in VERIFY_DIR.glob("*.py")}
    orphan = sorted(
        m for m in all_modules
        if not m.startswith("check_") and m not in closure and m not in STANDALONE_VERIFY_MODULES
    )
    assert not orphan, f"Unwired non-check module(s) in verify/: {orphan}"


def test_every_verifier_closure_module_is_in_verifier_files():
    closure = _verifier_closure()
    pinned = {pathlib.PurePosixPath(p).stem for p in verify.VERIFIER_FILES if p.startswith("verify/")}
    missing = sorted(closure - pinned)
    assert not missing, f"Verifier closure module(s) missing from verify.VERIFIER_FILES: {missing}"


def test_no_verify_module_docstring_declares_not_trusted_code():
    flagged = []
    for path in sorted(VERIFY_DIR.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        doc = ast.get_docstring(tree) or ""
        if "not trusted code" in doc.lower():
            flagged.append(path.name)
    assert not flagged, f"Prototype docstring found in verify/: {flagged}"
