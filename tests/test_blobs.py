"""Files kept outside git, pinned by SHA-256 in suite/blobs.json (verify/blobs.py, issue #484).

Every test serves its files from a local HTTP server on 127.0.0.1 and keeps its cache in a temporary directory, so
none touches the network, except `test_the_real_femoco_asset_is_served_and_matches_its_pin`, which is skipped offline.
"""

import ast
import hashlib
import http.server
import io
import json
import pathlib
import re
import shutil
import socket
import threading

import numpy as np
import pytest

import blobs
import board_memo
import check_submission_tree
import envelope_schema
import layout
import site_data
import verify

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPOSITORY, TAG = "owner/repo", "data"
H2_TASK = "molecular-evolution.h2-4q-uncontrolled-t1.5-eps1e-3"
H2_ENTRY = "baseline-h2-4q-parity-ancillas"
FEMOCO = "6f86e9065822e9199d7b0ee6e15853db3458c11a3f7e23d87dd36c937ced0107"


class Server:
    """A local release: {asset name: bytes}, served at /owner/repo/data/<name>, with switches for faults."""

    def __init__(self):
        self.files, self.redirect_to, self.no_length, self.hits = {}, None, False, []
        server = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                server.hits.append(self.path)
                if server.redirect_to:
                    self.send_response(302)
                    self.send_header("Location", server.redirect_to)
                    self.end_headers()
                    return
                data = server.files.get(self.path.rsplit("/", 1)[-1])
                if data is None:
                    self.send_error(404)
                    return
                self.send_response(200)
                if not server.no_length:
                    self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_HEAD(self):
                server.hits.append(self.path)
                if server.redirect_to:
                    self.send_response(302)
                    self.send_header("Location", server.redirect_to)
                    self.end_headers()
                    return
                data = server.files.get(self.path.rsplit("/", 1)[-1])
                if data is None:
                    self.send_error(404)
                    return
                self.send_response(200)
                if not server.no_length:
                    self.send_header("Content-Length", str(len(data)))
                self.end_headers()

            def log_message(self, *args):
                pass

        class Quiet(http.server.ThreadingHTTPServer):
            def handle_error(self, request, client_address):
                pass  # a client that hangs up on a refused download is expected here

        self.httpd = Quiet(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


@pytest.fixture
def server(tmp_path, monkeypatch):
    """The local release, with blobs.py allowed to fetch from it and caching into tmp_path/cache."""
    srv = Server()
    monkeypatch.setattr(blobs, "ALLOWED_HOSTS", frozenset({"127.0.0.1"}))
    monkeypatch.setattr(blobs, "ALLOWED_SCHEMES", frozenset({"http"}))
    monkeypatch.setattr(blobs, "RELEASE_URL", f"http://127.0.0.1:{srv.port}/{{repository}}/{{tag}}/{{name}}")
    monkeypatch.setenv(blobs.CACHE_ENV, str(tmp_path / "cache"))
    monkeypatch.delenv(blobs.OFFLINE_ENV, raising=False)
    monkeypatch.setattr(blobs, "_HASHED", {})
    yield srv
    srv.close()


def entry(data, fmt="text", role="artifact", *, port, size=None):
    sha = hashlib.sha256(data).hexdigest()
    name = sha + blobs.FORMATS[fmt]
    return {"sha256": sha, "name": name, "size": len(data) if size is None else size, "format": fmt, "role": role,
            "url": f"http://127.0.0.1:{port}/{REPOSITORY}/{TAG}/{name}", "description": "a test file",
            "license": "CC0-1.0", "citation": "none", "provenance": "made by the test"}


def write_pins(path, entries):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"schema_version": 1, "release": {"repository": REPOSITORY, "tag": TAG},
                                "blobs": entries}, indent=1) + "\n")
    return path


def publish(server, tmp_path, data, **kw):
    """Serve `data`, pin it, and return (sha256, pins)."""
    e = entry(data, port=server.port, **kw)
    server.files[e["name"]] = data
    return e["sha256"], blobs.load_pins(write_pins(tmp_path / "blobs.json", [e]))


def npz_bytes(**arrays):
    buf = io.BytesIO()
    np.savez(buf, **arrays)
    return buf.getvalue()


# The store.

def test_the_committed_pins_are_valid_and_hold_the_femoco_integrals():
    pins = blobs.load_pins()
    assert pins[FEMOCO]["size"] == 8_548_509 and pins[FEMOCO]["format"] == "npz"
    assert pins[FEMOCO]["url"].startswith("https://github.com/unitaryfoundation/synthesis-challenge/releases/download/data/")
    assert verify.blob_pins() == pins


def test_a_good_blob_is_fetched_once_and_then_served_from_the_cache(server, tmp_path):
    data = b"synthesis-circuit 2\nnot really a circuit\n"
    sha, pins = publish(server, tmp_path, data)
    path = blobs.fetch(sha, pins)
    assert path == tmp_path / "cache" / f"{sha}.txt" and path.read_bytes() == data
    assert len(server.hits) == 1 and not list(path.parent.glob("*.part"))
    server.close()  # no network from here on
    blobs._HASHED.clear()
    assert blobs.read_bytes(sha, pins) == data
    assert blobs.load(sha, pins) == data and len(blobs._HASHED) == 1


def test_a_cached_file_is_hashed_once_per_process_until_it_changes(server, tmp_path, monkeypatch):
    sha, pins = publish(server, tmp_path, b"x" * 1000)
    path = blobs.fetch(sha, pins)
    calls = []
    real = hashlib.sha256
    monkeypatch.setattr(blobs.hashlib, "sha256", lambda *a: calls.append(1) or real(*a))
    blobs.fetch(sha, pins)
    blobs.fetch(sha, pins)
    assert calls == []
    path.chmod(0o644)
    path.write_bytes(b"y" * 1000)  # same size, other bytes: hashed again, and refused
    with pytest.raises(blobs.BlobError, match="does not match its pin"):
        blobs.fetch(sha, pins)


def test_a_file_whose_hash_is_wrong_is_refused_and_never_cached(server, tmp_path):
    sha, pins = publish(server, tmp_path, b"the pinned bytes")
    server.files[pins[sha]["name"]] = b"the served bytes"  # same length, other content
    with pytest.raises(blobs.BlobError, match="SHA-256 is .* not the pinned"):
        blobs.fetch(sha, pins)
    assert not any((tmp_path / "cache").iterdir())


@pytest.mark.parametrize("no_length", [False, True])
def test_a_file_over_its_pinned_size_is_refused(server, tmp_path, no_length):
    """Refused from Content-Length when the server sends one, else as soon as the stream passes the size."""
    sha, pins = publish(server, tmp_path, b"small")
    server.files[pins[sha]["name"]] = b"small" + b"!" * (3 * blobs.CHUNK)
    server.no_length = no_length
    with pytest.raises(blobs.BlobError, match="over the pinned|more than the pinned"):
        blobs.fetch(sha, pins)
    assert not any((tmp_path / "cache").iterdir())


def test_a_redirect_to_a_host_not_allowed_is_refused(server, tmp_path):
    sha, pins = publish(server, tmp_path, b"data")
    server.redirect_to = f"http://localhost:{server.port}/elsewhere"
    with pytest.raises(blobs.BlobError, match="redirects to a URL that has a URL on host 'localhost'"):
        blobs.fetch(sha, pins)


def test_a_pin_off_the_release_or_off_the_allowed_hosts_is_refused(tmp_path):
    good = {"sha256": "a" * 64, "name": "a" * 64 + ".npz", "size": 10, "format": "npz", "role": "task-data",
            "url": f"https://github.com/{REPOSITORY}/releases/download/{TAG}/{'a' * 64}.npz", "description": "d",
            "license": "l", "citation": "c", "provenance": "p"}
    assert set(blobs.load_pins(write_pins(tmp_path / "ok.json", [good]))) == {"a" * 64}
    for change, why in [({"url": "https://example.com/" + "a" * 64 + ".npz"}, "must have the URL of its asset"),
                        ({"name": "b" * 64 + ".npz"}, "must be named"),
                        ({"format": "json"}, "must be named"),
                        ({"size": blobs.MAX_BLOB_BYTES + 1}, "outside 1 to"),
                        ({"license": ""}, "does not match schemas/blobs.schema.json")]:
        with pytest.raises(blobs.BlobError, match=why):
            blobs.load_pins(write_pins(tmp_path / "bad.json", [{**good, **change}]))
    with pytest.raises(blobs.BlobError, match="pinned twice"):
        blobs.load_pins(write_pins(tmp_path / "bad.json", [good, good]))
    assert blobs._url_problem("https://evil.example/x") and blobs._url_problem("http://github.com/x")
    assert blobs._url_problem("https://user@github.com/x")
    assert blobs._url_problem("https://release-assets.githubusercontent.com/x") is None


def test_a_pin_may_name_its_own_release_tag_and_its_url_follows_it(tmp_path):
    """Artifacts can spread over several releases: a pin's own tag, else the top-level release.tag (issue #484)."""
    base = {"name": "a" * 64 + ".npz", "sha256": "a" * 64, "size": 10, "format": "npz", "role": "task-data",
            "description": "d", "license": "l", "citation": "c", "provenance": "p"}
    url = "https://github.com/{}/releases/download/{}/" + "a" * 64 + ".npz"
    assert blobs.release_url({"repository": REPOSITORY, "tag": TAG}, base) == url.format(REPOSITORY, TAG)
    assert blobs.release_url({"repository": REPOSITORY, "tag": TAG}, {**base, "tag": "artifacts-1"}) == url.format(
        REPOSITORY, "artifacts-1")
    tagged = {**base, "tag": "artifacts-1", "url": url.format(REPOSITORY, "artifacts-1")}
    assert set(blobs.load_pins(write_pins(tmp_path / "ok.json", [tagged]))) == {"a" * 64}
    for pin, why in [({**tagged, "url": url.format(REPOSITORY, TAG)}, "artifacts-1/"),  # the tag, not release.tag
                     ({**base, "url": url.format(REPOSITORY, "artifacts-1")}, f"/{TAG}/"),  # no tag: release.tag
                     ({**tagged, "tag": "no/slash"}, "does not match schemas/blobs.schema.json")]:
        with pytest.raises(blobs.BlobError, match=why):
            blobs.load_pins(write_pins(tmp_path / "bad.json", [pin]))


def test_a_file_pinned_in_another_release_is_fetched_from_it(server, tmp_path):
    data = b"in another release"
    e = entry(data, port=server.port)
    e = {**e, "tag": "artifacts-1", "url": e["url"].replace(f"/{TAG}/", "/artifacts-1/")}
    server.files[e["name"]] = data
    pins = blobs.load_pins(write_pins(tmp_path / "blobs.json", [e]))
    assert blobs.read_bytes(e["sha256"], pins) == data and server.hits == [f"/{REPOSITORY}/artifacts-1/{e['name']}"]


def test_no_committed_pin_names_a_tag_and_every_one_is_in_the_data_release():
    doc = json.loads((ROOT / "suite" / "blobs.json").read_text())
    assert doc["release"]["tag"] == "data" and all("tag" not in p for p in doc["blobs"])


def test_the_release_is_counted_from_the_pins_and_warns_before_githubs_limit(tmp_path, monkeypatch, capsys):
    def pin(i, size, **kw):
        sha = f"{i:064x}"
        tag = kw.get("tag", TAG)
        return {"sha256": sha, "name": sha + ".txt", "size": size, "format": "text", "role": "artifact",
                "url": f"https://github.com/{REPOSITORY}/releases/download/{tag}/{sha}.txt", "description": "d",
                "license": "l", "citation": "c", "provenance": "p", **kw}
    path = write_pins(tmp_path / "blobs.json", [pin(1, 10), pin(2, 20), pin(3, 5, tag="artifacts-1")])
    usage = blobs.release_usage(path)
    assert usage == {"assets": 3, "bytes": 35, "releases": {"artifacts-1": {"assets": 1, "bytes": 5},
                                                             TAG: {"assets": 2, "bytes": 30}}}
    assert blobs.usage_warnings(usage) == []
    monkeypatch.setattr(blobs, "WARN_ASSETS", 2)
    monkeypatch.setattr(blobs, "WARN_BYTES", 35)
    warned = blobs.usage_warnings(usage)
    assert len(warned) == 2 and f"the release {TAG!r} holds 2 pinned assets" in warned[0] and "35 bytes" in warned[1]
    assert blobs.main(["list", "--pins", str(path)]) == 0
    out = capsys.readouterr().out
    assert "3 pinned asset(s), 35 bytes" in out and out.count("::warning::") == 2


def test_the_committed_pins_are_well_inside_the_release_budget():
    usage = blobs.release_usage()
    assert blobs.usage_warnings(usage) == [] and usage["assets"] == len(blobs.load_pins())
    assert (blobs.WARN_ASSETS, blobs.WARN_BYTES) == (500, 2_000_000_000)


def test_no_network_and_no_cache_say_what_is_missing_and_how_to_fetch_it(server, tmp_path, monkeypatch):
    sha, pins = publish(server, tmp_path, b"wanted")
    server.close()
    with pytest.raises(blobs.BlobError) as e:
        blobs.fetch(sha, pins)
    msg = str(e.value)
    assert f"{sha}.txt" in msg and "is not in the cache" in msg and "could not be downloaded" in msg
    assert f"python verify/blobs.py fetch {sha}" in msg and blobs.CACHE_ENV in msg
    monkeypatch.setenv(blobs.OFFLINE_ENV, "1")
    with pytest.raises(blobs.BlobError, match=f"{blobs.OFFLINE_ENV} is set"):
        blobs.fetch(sha, pins)


def test_a_hash_not_pinned_or_pinned_in_another_role_is_refused(server, tmp_path):
    sha, pins = publish(server, tmp_path, b"data", role="task-data")
    with pytest.raises(blobs.BlobError, match="is not pinned"):
        blobs.fetch("0" * 64, pins)
    with pytest.raises(blobs.BlobError, match="not a SHA-256"):
        blobs.fetch("../../etc/passwd", pins)
    with pytest.raises(blobs.BlobError, match="pinned as 'task-data', not 'artifact'"):
        blobs.fetch(sha, pins, role="artifact")


def test_an_npz_is_read_without_pickle_and_read_only(server, tmp_path):
    data = npz_bytes(one_body=np.eye(3), two_body_unique=np.arange(21.0), name=np.array("abc"))
    sha, pins = publish(server, tmp_path, data, fmt="npz", role="task-data")
    arrays = blobs.load(sha, pins)
    assert sorted(arrays) == ["name", "one_body", "two_body_unique"]
    assert np.array_equal(arrays["one_body"], np.eye(3)) and not arrays["one_body"].flags.writeable


def test_an_npz_that_needs_pickle_is_refused(server, tmp_path):
    data = npz_bytes(objects=np.array([{"a": 1}, None], dtype=object))
    sha, pins = publish(server, tmp_path, data, fmt="npz", role="task-data")
    with pytest.raises(blobs.BlobError, match="without pickle"):
        blobs.load(sha, pins)


def test_an_npz_that_unpacks_past_the_cap_is_refused(server, tmp_path, monkeypatch):
    data = npz_bytes(big=np.zeros(10_000))
    sha, pins = publish(server, tmp_path, data, fmt="npz", role="task-data")
    monkeypatch.setattr(blobs, "MAX_UNPACKED_BYTES", 1000)
    with pytest.raises(blobs.BlobError, match="unpacks to"):
        blobs.load(sha, pins)


def test_nothing_in_the_verifier_unpickles():
    """No module of verify/ imports pickle, and every numpy.load there passes allow_pickle=False."""
    for path in sorted((ROOT / "verify").glob("*.py")):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
                assert not any(n.split(".")[0] in ("pickle", "cPickle", "dill", "joblib") for n in names), path
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "load" \
                    and isinstance(node.func.value, ast.Name) and node.func.value.id in ("np", "numpy"):
                kw = {k.arg: k.value for k in node.keywords}
                assert isinstance(kw.get("allow_pickle"), ast.Constant) and kw["allow_pickle"].value is False, path


def test_the_cli_checks_every_pin_afresh(server, tmp_path, capsys):
    sha, _ = publish(server, tmp_path, b"checked")
    assert blobs.main(["check", "--pins", str(tmp_path / "blobs.json")]) == 0
    assert not (tmp_path / "cache").exists()  # check never fills the cache
    server.files.clear()
    assert blobs.main(["check", "--pins", str(tmp_path / "blobs.json")]) == 1
    assert "HTTP 404" in capsys.readouterr().out


def _online():
    try:
        socket.create_connection(("github.com", 443), timeout=5).close()
        return True
    except OSError:
        return False


@pytest.mark.skipif(not _online(), reason="offline: github.com cannot be reached")
def test_the_real_femoco_asset_is_served_and_matches_its_pin(tmp_path, monkeypatch):
    monkeypatch.delenv(blobs.OFFLINE_ENV, raising=False)
    arrays = blobs.load(FEMOCO, cache=tmp_path)
    assert arrays["one_body"].shape == (54, 54) and arrays["two_body_unique"].shape == (1_103_355,)
    assert str(arrays["fcidump_sha256"]) == "8890968d443c714e7b8949caa3ea41560e72df0527cc798f7a1ff542e0707474"


# The verifier: a task's data and an entry's artifact by hash.

@pytest.fixture
def tree(tmp_path, monkeypatch, server):
    """A copy of the verifier's inputs and of the H2 baseline, with the verifier reading it."""
    root = tmp_path / "repo"
    for rel in (*verify.VERIFIER_FILES, "uv.lock", "pyproject.toml", ".python-version"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, root / rel)
    shutil.copytree(ROOT / "schemas", root / "schemas", dirs_exist_ok=True)
    shutil.copytree(ROOT / "suite" / "tasks", root / "suite" / "tasks", dirs_exist_ok=True)
    shutil.copytree(ROOT / "submissions" / H2_ENTRY, root / "submissions" / H2_ENTRY)
    monkeypatch.setattr(verify, "ROOT", root)
    monkeypatch.setattr(verify, "SUITE_DIR", root / "suite")
    monkeypatch.setattr(verify, "TASKS_DIR", root / "suite" / "tasks")
    monkeypatch.setattr(envelope_schema, "SCHEMAS", root / "schemas")
    return root


def pin_in_tree(tree, server, *pairs):
    """Serve each (bytes, format, role) and pin them all in the tree's suite/blobs.json. Their SHA-256s, in order."""
    entries = [entry(data, fmt, role, port=server.port) for data, fmt, role in pairs]
    for e, (data, _, _) in zip(entries, pairs):
        server.files[e["name"]] = data
    write_pins(tree / "suite" / "blobs.json", entries)
    return [e["sha256"] for e in entries]


def rewrite_task(tree, tid, change):
    """Change a task file, and re-pin it in MANIFEST.json and suite.json."""
    path = tree / "suite" / "tasks" / f"{tid}.json"
    task = json.loads(path.read_text())
    change(task)
    path.write_text(json.dumps(task, indent=1) + "\n")
    manifest_path = tree / "suite" / "tasks" / "MANIFEST.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["tasks"][tid]["sha256"] = verify.sha256_file(path)
    manifest_path.write_text(json.dumps(manifest, indent=1) + "\n")
    suite_path = tree / "suite" / "suite.json"
    suite = json.loads(suite_path.read_text())
    suite["tasks_manifest_sha256"] = verify.sha256_file(manifest_path)
    suite_path.write_text(json.dumps(suite, indent=1) + "\n")


def test_a_task_takes_its_terms_from_a_data_file_named_by_hash(tree, server):
    task, _ = verify.load_task(H2_TASK)
    terms = task["terms"]
    (sha,) = pin_in_tree(tree, server, (json.dumps({"terms": terms}).encode(), "json", "task-data"))

    def by_hash(t):
        del t["terms"]
        t["data_sha256"] = sha
    rewrite_task(tree, H2_TASK, by_hash)
    loaded, _ = verify.load_task(H2_TASK)
    assert loaded["terms"] == terms and verify.task_data(loaded) == {"terms": terms}
    assert len(server.hits) == 1
    verify._TARGET_UNITARY_CACHE.clear()
    receipt = verify.verify_submission_dir(tree / "submissions" / H2_ENTRY)
    assert receipt["passed"], receipt["reason"]


def test_a_task_naming_a_hash_not_pinned_is_a_fault(tree, server):
    pin_in_tree(tree, server)
    rewrite_task(tree, H2_TASK, lambda t: t.update({"data_sha256": "0" * 64}))
    with pytest.raises(blobs.BlobError, match="is not pinned"):
        verify.load_task(H2_TASK)


def blob_entry(tree, sha, size, *, keep_circuit=False):
    """Turn the H2 baseline into an entry whose artifact is given by hash."""
    d = tree / "submissions" / H2_ENTRY
    env = json.loads((d / "submission.json").read_text())
    env["artifact"] = {"kind": "synthesis-circuit", "path": "circuit.txt", "sha256": sha, "size": size, "blob": True}
    (d / "submission.json").write_text(json.dumps(env, indent=1) + "\n")
    if not keep_circuit:
        (d / "circuit.txt").unlink()
    return d


def test_an_artifact_given_by_hash_verifies_like_its_circuit_file(tree, server):
    d = tree / "submissions" / H2_ENTRY
    data = (d / "circuit.txt").read_bytes()
    before = verify.verify_submission_dir(d)
    (sha,) = pin_in_tree(tree, server, (data, "text", "artifact"))
    blob_entry(tree, sha, len(data))
    receipt = verify.verify_submission_dir(d)
    assert receipt["passed"], receipt["reason"]
    assert receipt["artifact_sha256"] == sha == before["artifact_sha256"]
    assert receipt["resources"] == before["resources"] and receipt["error"] == before["error"]
    assert check_submission_tree.problems(tree) == []


@pytest.mark.parametrize("case, reason", [
    ("unlisted", "is not listed in suite/blobs.json as an artifact"),
    ("task-data", "pinned as 'task-data', not 'artifact'"),
    ("size", "artifact.size must be"),
    ("with circuit.txt", "must hold submission.json alone"),
])
def test_an_artifact_by_hash_that_is_not_a_pinned_artifact_is_refused(tree, server, case, reason):
    d = tree / "submissions" / H2_ENTRY
    data = (d / "circuit.txt").read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    if case == "unlisted":
        pin_in_tree(tree, server, (b"another file", "text", "artifact"))
    else:
        pin_in_tree(tree, server, (data, "text", "task-data" if case == "task-data" else "artifact"))
    blob_entry(tree, sha, len(data) + (case == "size"), keep_circuit=case == "with circuit.txt")
    receipt = verify.verify_submission_dir(d)
    assert not receipt["passed"] and reason in receipt["reason"]
    assert server.hits == []  # refused before anything is fetched


def test_the_layout_and_the_tree_sweep_take_an_entry_by_hash(tree, server):
    raw = json.dumps({"artifact": {"kind": "k", "path": "circuit.txt", "sha256": "a" * 64, "blob": True}})
    assert layout.blob_artifact(raw.encode())["sha256"] == "a" * 64
    assert layout.blob_artifact(b"not json") is None and layout.blob_artifact(b'{"artifact": {"blob": 1}}') is None
    assert layout.problem(["submission.json"], blob=True) is None
    assert layout.problem(["submission.json", "circuit.txt"], blob=True)
    assert layout.problem(["submission.json"])  # without the flag, a circuit file is needed
    d = tree / "submissions" / H2_ENTRY
    data = (d / "circuit.txt").read_bytes()
    (sha,) = pin_in_tree(tree, server, (data, "text", "artifact"))
    blob_entry(tree, sha, len(data))
    shutil.copytree(d, tree / "submissions" / "another-copy")
    assert check_submission_tree.problems(tree) == [
        f"submissions/{H2_ENTRY}: duplicate of submissions/another-copy: the same artifact {sha}"]


def test_the_memo_key_of_an_entry_by_hash_is_its_hash_and_the_pins_it_reads(tree, server):
    d = tree / "submissions" / H2_ENTRY
    data = (d / "circuit.txt").read_bytes()
    (sha,) = pin_in_tree(tree, server, (data, "text", "artifact"))
    blob_entry(tree, sha, len(data))

    def key():
        ctx = board_memo.Context(tree, verify.load_suite(), site_data.memo_key_paths())
        return board_memo.dependencies(d, H2_ENTRY, ctx)

    k, circuit_sha, deps = key()
    assert circuit_sha == sha
    assert deps["verifier"]["suite/blobs.json"] == ["pins", {sha: blobs.load_pins(tree / "suite" / "blobs.json")[sha]}]
    assert deps["verifier"]["suite/tasks/MANIFEST.json"].keys() == {H2_TASK}
    # Pinning another file leaves the key as it is; changing this entry's pin changes it.
    pins = json.loads((tree / "suite" / "blobs.json").read_text())
    other = entry(b"another", "text", "artifact", port=server.port)
    write_pins(tree / "suite" / "blobs.json", [*pins["blobs"], other])
    assert key()[0] == k
    write_pins(tree / "suite" / "blobs.json", [{**pins["blobs"][0], "description": "changed"}])
    assert key()[0] != k
    # A memoized receipt is served for it, and equals a fresh one.
    receipt = verify.verify_submission_dir(d)
    memo = board_memo.Memo(tree / "memo", tree, verify.load_suite(), site_data.memo_key_paths())
    assert memo.lookup(H2_ENTRY, d) is None
    memo.store(H2_ENTRY, receipt)
    memo = board_memo.Memo(tree / "memo", tree, verify.load_suite(), site_data.memo_key_paths())
    hit = memo.lookup(H2_ENTRY, d)
    assert hit is not None and {k: v for k, v in hit.items() if k != "verify_seconds"} == {
        k: v for k, v in receipt.items() if k != "verify_seconds"}


# CI.

@pytest.mark.parametrize("workflow, jobs", [
    ("pr-checks.yml", ("unit", "sweep", "checks")),
    ("site.yml", ("build",)),
    ("reverify.yml", ("reverify-sweep", "reverify-heavy")),
    ("calibrate-caps.yml", ("calibrate",)),
    ("first-commands.yml", ("first-commands",)),
])
def test_every_job_that_verifies_caches_the_pinned_blobs_on_their_pins(workflow, jobs):
    text = (ROOT / ".github" / "workflows" / workflow).read_text()
    for job in jobs:
        body = re.split(r"\n  [a-z-]+:\n", text.split(f"\n  {job}:\n", 1)[1], maxsplit=1)[0]
        step = body.split("~/.cache/synthesis-challenge/blobs", 1)
        assert len(step) == 2, (workflow, job)
        pins = "trusted/suite/blobs.json" if job == "checks" else "suite/blobs.json"
        assert f"key: blobs-${{{{ hashFiles('{pins}') }}}}" in step[1].split("\n      - ", 1)[0], (workflow, job)
        assert re.search(r"uses: actions/cache(/restore)?@[0-9a-f]{40} # v", step[0].rsplit("\n      - ", 1)[-1])
        # A new pin restores the last cache under the prefix and downloads only the new file (issue #484).
        assert re.search(r"^          restore-keys: blobs-$", step[1].split("\n      - ", 1)[0], re.M), (workflow, job)


def test_every_blob_cache_that_restores_falls_back_on_the_prefix_and_every_action_is_pinned():
    for path in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
        for step in path.read_text().split("\n      - ")[1:]:
            if "~/.cache/synthesis-challenge/blobs" not in step:
                continue
            uses = re.search(r"uses: (actions/cache(?:/restore|/save)?)@([0-9a-f]{40}) # v", step)
            assert uses, (path.name, step)
            restores = re.search(r"^          restore-keys: blobs-$", step, re.M) is not None
            assert restores == (uses[1] != "actions/cache/save"), (path.name, step)


def test_reverify_downloads_every_pin_afresh():
    text = (ROOT / ".github" / "workflows" / "reverify.yml").read_text()
    assert "run: uv run --frozen --no-dev python verify/blobs.py check --submissions submissions" in text


# Step 4 (#484): contributor large entries (GitHub release URL, optional gzip, mirror-first fallback).

def test_github_release_url_problem():
    ok = "https://github.com/alice/synthesis-challenge/releases/download/v1.0/circuit.txt.gz"
    assert blobs.github_release_url_problem(ok) is None
    for bad in (
        "",
        "http://github.com/alice/repo/releases/download/v1/a.txt",
        "https://evil.example/alice/repo/releases/download/v1/a.txt",
        "https://user:pass@github.com/alice/repo/releases/download/v1/a.txt",
        "https://github.com/alice/repo/releases/download/v1/a.txt?token=1",
        "https://github.com/alice/repo/releases/download/v1/a.txt#frag",
        "https://github.com/alice/repo/raw/main/a.txt",
        "https://github.com/alice/repo/releases/download/v1/../../etc/passwd",
    ):
        assert blobs.github_release_url_problem(bad) is not None, bad


def test_decompress_gzip_checks_cap_truncation_and_trailing_bytes():
    import gzip

    plain = b"synthesis-block-encoding-recipe 1\n" * 100
    compressed = gzip.compress(plain, mtime=0)
    assert blobs.decompress_gzip(compressed, len(plain)) == plain
    with pytest.raises(ValueError, match="exceeds"):
        blobs.decompress_gzip(compressed, len(plain), max_size=10)
    with pytest.raises(ValueError, match="exceeds"):
        blobs.decompress_gzip(compressed, len(plain) - 1)
    with pytest.raises(ValueError, match="truncated"):
        blobs.decompress_gzip(compressed[:-5], len(plain))
    with pytest.raises(ValueError, match="trailing data"):
        blobs.decompress_gzip(compressed + b"junk", len(plain))
    with pytest.raises(ValueError, match="invalid"):
        blobs.decompress_gzip(b"not gzip at all", len(plain))
    with pytest.raises(ValueError, match="trailing data"):
        blobs.decompress_gzip(gzip.compress(plain, mtime=0) * 2, len(plain))  # a second member


def test_decompress_gzip_refuses_trailing_junk_without_collecting_it(monkeypatch):
    import gzip
    import zlib

    plain = b"x" * 1000
    data = gzip.compress(plain, mtime=0) + b"\0" * (5 * blobs.CHUNK)
    fed = []
    real = zlib.decompressobj

    class Spy:
        def __init__(self, *a):
            self._d = real(*a)

        def decompress(self, chunk, n):
            fed.append(len(chunk))
            return self._d.decompress(chunk, n)

        def __getattr__(self, name):
            return getattr(self._d, name)

    monkeypatch.setattr(blobs.zlib, "decompressobj", Spy)
    with pytest.raises(ValueError, match="trailing data"):
        blobs.decompress_gzip(data, len(plain))
    assert len(fed) == 1  # refused on the first chunk, not after reading all of it


def test_artifact_pin_caps_compressed_size_near_the_uncompressed_size():
    import gzip
    import os as _os

    release = {"repository": "unitaryfoundation/synthesis-challenge", "tag": "data"}
    url = "https://github.com/alice/fork/releases/download/v1/circuit.txt.gz"
    size = 2_500_000
    art = {
        "kind": "synthesis-circuit", "path": "circuit.txt", "blob": True, "sha256": "a" * 64, "size": size,
        "url": url, "encoding": "gzip", "compressed_sha256": "b" * 64,
    }
    most = blobs.max_compressed_size(size)
    blobs.artifact_pin({**art, "compressed_size": most}, release)
    with pytest.raises(ValueError, match="compressed_size must be an integer between 1 and"):
        blobs.artifact_pin({**art, "compressed_size": most + 1}, release)
    with pytest.raises(ValueError, match="compressed_size"):
        blobs.artifact_pin({**art, "compressed_size": blobs.MAX_BLOB_BYTES}, release)
    # The allowance covers gzip's real worst case: random bytes, which do not compress at all.
    for n in (blobs.MIN_UNCOMPRESSED_BYTES + 1, blobs.DEFAULT_UNCOMPRESSED_CAP):
        raw = _os.urandom(n)
        for level in (1, 9):
            assert len(gzip.compress(raw, compresslevel=level)) <= blobs.max_compressed_size(n)


def test_artifact_pin_plain_and_gzip_validation():
    release = {"repository": "unitaryfoundation/synthesis-challenge", "tag": "data"}
    sha_u, sha_c = "a" * 64, "b" * 64
    url = "https://github.com/alice/fork/releases/download/v1/circuit.txt.gz"
    plain_art = {
        "kind": "synthesis-circuit", "path": "circuit.txt", "blob": True,
        "sha256": sha_u, "size": 2_500_000, "url": url,
    }
    entry_p, upstream = blobs.artifact_pin(plain_art, release)
    assert upstream == url and entry_p["encoding"] == "identity" and entry_p["name"] == f"{sha_u}.txt"
    assert entry_p["url"] == f"https://github.com/unitaryfoundation/synthesis-challenge/releases/download/data/{sha_u}.txt"

    gz_art = {
        **plain_art, "encoding": "gzip", "compressed_sha256": sha_c, "compressed_size": 250_000, "tag": "artifacts-1",
    }
    entry_g, _ = blobs.artifact_pin(gz_art, release)
    assert entry_g["encoding"] == "gzip" and entry_g["name"] == f"{sha_c}.txt.gz"
    assert entry_g["sha256"] == sha_c and entry_g["size"] == 250_000
    assert entry_g["uncompressed_sha256"] == sha_u and entry_g["uncompressed_size"] == 2_500_000
    assert "/releases/download/artifacts-1/" in entry_g["url"]

    with pytest.raises(ValueError, match="at or under the"):
        blobs.artifact_pin({**plain_art, "size": blobs.MIN_UNCOMPRESSED_BYTES}, release)
    with pytest.raises(ValueError, match="only allowed when encoding is 'gzip'"):
        blobs.artifact_pin({**plain_art, "compressed_sha256": sha_c, "compressed_size": 250_000}, release)
    with pytest.raises(ValueError, match="compressed_sha256 is required"):
        blobs.artifact_pin({**plain_art, "encoding": "gzip"}, release)
    with pytest.raises(ValueError, match="encoding must be one of"):
        blobs.artifact_pin({**plain_art, "encoding": "zstd"}, release)
    with pytest.raises(ValueError, match="over the"):
        blobs.artifact_pin({**plain_art, "size": blobs.DEFAULT_UNCOMPRESSED_CAP + 1}, release)


def test_contributor_gzip_entry_mirror_first_and_upstream_fallback(tree, server, monkeypatch):
    import gzip

    d = tree / "submissions" / H2_ENTRY
    data = (d / "circuit.txt").read_bytes()
    before = verify.verify_submission_dir(d)
    gz_data = gzip.compress(data, mtime=0)
    sha_u = hashlib.sha256(data).hexdigest()
    sha_c = hashlib.sha256(gz_data).hexdigest()
    pin_in_tree(tree, server)  # empty suite/blobs.json on local test server
    upstream_url = f"https://github.com/alice/fork/releases/download/v1/{sha_c}.txt.gz"

    env = json.loads((d / "submission.json").read_text())
    env["artifact"] = {
        "kind": "synthesis-circuit", "path": "circuit.txt", "blob": True,
        "sha256": sha_u, "size": len(data), "url": upstream_url,
        "encoding": "gzip", "compressed_sha256": sha_c, "compressed_size": len(gz_data),
    }
    (d / "submission.json").write_text(json.dumps(env, indent=1) + "\n")
    (d / "circuit.txt").unlink()

    # Without lowering the cap, a small circuit given by hash is refused so it cannot bypass gate-order dedup.
    small_receipt = verify.verify_submission_dir(d, new_entry=False)
    assert not small_receipt["passed"] and "at or under" in small_receipt["reason"]

    # With min_uncompressed lowered for the small H2 test fixture, test mirror-first & upstream fallback.
    monkeypatch.setattr(blobs, "MIN_UNCOMPRESSED_BYTES", 0)
    monkeypatch.setattr(blobs, "MIN_CONTRIBUTOR_BLOB_BYTES", 0)
    # Mirror has not been uploaded yet: main (new_entry=False) raises BlobError on HTTP 404.
    with pytest.raises(blobs.BlobError, match="HTTP 404"):
        verify.verify_submission_dir(d, new_entry=False)

    # Read from upstream fallback (PR verification path).
    release = {"repository": "unitaryfoundation/synthesis-challenge", "tag": "data"}
    entry_g, _ = blobs.artifact_pin(env["artifact"], release, min_uncompressed=0)
    entry_g["url"] = blobs.RELEASE_URL.format(repository=release["repository"], tag="data", name="missing.txt.gz")
    assert blobs.check_mirror_exists(entry_g) is False
    local_upstream = blobs.RELEASE_URL.format(repository=release["repository"], tag="data", name=f"{sha_c}.txt.gz")
    server.files[f"{sha_c}.txt.gz"] = gz_data
    got = blobs.read_artifact_bytes(entry_g, upstream_url=local_upstream)
    assert got == data
    assert hashlib.sha256(got).hexdigest() == before["artifact_sha256"]
    entry_g["url"] = local_upstream
    assert blobs.check_mirror_exists(entry_g) is True

    # load_submission_pins finds the contributor entry and skips suite/blobs.json entries.
    found, errors = blobs.load_submission_pins(tree / "submissions", release)
    assert errors == [] and sha_c in found
    found_excl, _ = blobs.load_submission_pins(tree / "submissions", release, exclude_shas={sha_u})
    assert found_excl == {}

