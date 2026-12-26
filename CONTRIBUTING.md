# Contributing

Most contributions are submissions: see [`SUBMIT.md`](SUBMIT.md). This file covers changes to the challenge itself: the verifier, the board, the suite, the checks and the baselines.

## Trusted paths

`verify/`, `site/`, `suite/`, `schemas/`, `calibration/`, `.github/`, `.githooks/`, `.python-version`, `pyproject.toml`, `uv.lock` and `conftest.py` decide what the board accepts and how it ranks entries.

- **Review.** A change to any of them gets a review request from the code owners (`.github/CODEOWNERS`). Reviews do not block the merge; the required `checks` and `tests` jobs do.
- **Re-pin.** The same pull request must re-pin the manifest:

  ```sh
  uv run --frozen python verify/check_validator_integrity.py --update
  ```

  The manifest diff shows exactly which trusted files changed, so a reviewer sees them at a glance, and the `checks` job fails if a trusted file drifts from its pin.
- **Dependabot.** Once a month Dependabot opens one grouped pull request that updates the pinned actions (`.github/dependabot.yml`). The workflows are pinned files, so its checks fail until a maintainer checks out its branch, re-pins `verify/validator_manifest.json` with the command above and pushes the result.
- **No mixing.** A pull request may change trusted paths or add a submission, never both. The one exception is a maintainer changing the suite together with its baselines; see [Adding a task](#adding-a-task).

Run the tests before opening a pull request:

```sh
uv sync --frozen --group dev
make test
```

## Adding a task

A new task or family usually starts as a pilot in `fieldnotes/`. When a pilot's verdict is go and it proposes one, open an issue labelled `task-proposal` at once and name it by number in the note; a contributor who cannot set labels asks the maintainer to add it. The suite change follows as a maintainer's pull request, as below, without waiting for outside demand. The label stays until that pull request lands, or until the maintainer declines the proposal with the reason on the issue.

A frozen task is never edited. Replacing one means adding a new task under a new id. Keep the old task in `suite/suite.json` and under `suite/tasks/` for as long as any merged entry names it: entries are immutable, and the verifier refuses one whose task it does not know. To add a task:

1. **Define it in `suite/suite.json`.** Give it its track, model, qubits, whether it is controlled, its caps and its time `t`.
   - `t` must follow the spectral rule: `t = π / (λ_max − λ_min)`, rounded to two significant figures. The task id carries it (`…-t<t>-eps1e-3`).
   - A molecular Hamiltonian is generated once with `suite/generate/make_hamiltonians.py` and committed as data under `suite/hamiltonians/`.
   - A lattice model is built in `suite/generate/build_suite.py`.
2. **Rebuild the task files:** `uv run --frozen python suite/generate/build_suite.py`. The builder checks:
   - the spectral rule;
   - the `expm` against `eigh` cross-check;
   - the non-triviality floor;
   - the 12-qubit limit.

   It refuses a task that fails any of them.
3. **Calibrate the caps** with `calibration/calibrate_caps.py` on the pinned `ubuntu-24.04` runner (via the `calibrate-caps` workflow, `.github/workflows/calibrate-caps.yml`), never on a workstation. Runner speed varies by up to about 45% between runs, so set each cap from the slowest of several runs. One dispatch runs three calibrations side by side, each on its own runner, for about 15 to 20 minutes of runner time each (more as tasks are added), and its last job reports the slowest figure per task with `calibration/slowest_caps.py`. The caps must let a worst-case legal circuit verify within 60 s, with about 20% margin below the measured value, since runs on the hosted image vary. The workflow fails when a draft dense-op cap does not fit, and keeps each run's `caps.json` and the combined `slowest.json` as run artifacts for the freeze pull request to cite; its `pinned_runner` and `runner` fields are read from the runner's environment, including the image version.
4. **Seed the baselines** before the task opens: `uv run --frozen python baselines/baselines.py --task <id> --source-revision <commit>`. Then list the new baseline ids under `baselines` in `suite/suite.json`. The baselines go in the same pull request as the task, opened by a maintainer.
   - **Check that ancillas matter.** If the task allows ancillas, at least one baseline should use them and stay on the frontier, with fewer T gates or less T-depth than the best baseline without them. If none does, find out why before the task is frozen: a cap of 0, or one that no known method can use, leaves that axis idle.
5. **Bump the suite's minor version** (recording the prior version in `compatible_versions` in `suite/suite.json` so previously merged immutable entries stay valid), re-pin the manifest and run the tests.

The scope check accepts submission changes next to a change of `suite/suite.json` when a maintainer opens the pull request and every one of them is a baseline:

- a new directory whose id the pull request lists under `baselines`;
- a changed directory whose id was already listed and still is;
- a deleted directory whose id was listed and no longer is.

A merged entry that is not a baseline stays immutable, and cannot be relabelled as one. The `checks` job runs `main`'s verifier. It verifies a new baseline's circuit if `main` already has the task, and otherwise reports the baseline as deferred. The sweep behind the required `tests` check verifies every entry in full, under the pull request's own suite.

### Adding a family

A family is an entry of `families` in `suite/suite.json`. It has an `id`, `track`, `role`, `description`, `status`, `suite_version` (the version that adds it), `model`, the evolution time `t` that all members share, and `members`. Each member has:

- `label`, which names its circuit file: `8q` for `circuit.8q.txt`;
- `task_id`, a pinned task file under `suite/tasks/` listed in `suite/tasks/MANIFEST.json`. It is not listed under `tasks`, so nobody can enter it on its own;
- `size`, its number of system qubits, and `scored`, the same for every member of one size;
- `max_ancillas`, `max_gates` and `max_dense_ops`. The dense-op cap may be a list with one cap for each ancilla count from 0 to `max_ancillas`, because each ancilla doubles the cost of a dense op;
- `field` and `field_seed`, for a model with a random field. The numbers are committed, and the seed only records where they came from.
- `U`, the on-site repulsion, for the Hubbard chain at several couplings (model `hubbard_chain_couplings`). The member's task description ends with it.

The status is `draft` or `open`:

- **Draft:** members, fields, time and caps can still change. The verifier accepts only baselines. A maintainer may also retire a baseline of a draft family that a newer baseline of the same formula and grouping beats on T-count and T-depth, without more ancillas: it would only add a point below the frontier. Once the family opens, its baselines stay like any other entry.
- **Open:** the members never change. Adding, removing or altering one would change what every merged entry was compared on, so a changed family is a new family with a new id, and the old one stays on the board. Adding a 12-qubit member later works the same way.

All members share one `t`, chosen for the family. The rule that sets `t` for a single task gives a different time at each size, and then the figures would mix the effect of size with the effect of time.

Give a size several members, such as different random fields, and an entry's figure there is the worst of them. `verify.load_family` refuses a malformed family. A family entry is verified one member after another, and the pull-request check stops after 10 minutes, so the members' caps must fit that together. `suite/generate/build_suite.py` writes the members' task files, and `calibration/calibrate_caps.py` measures each member and the family's total.

`uv run --frozen python baselines/baselines.py --family <family id>` tunes the family baselines: Suzuki formulas of order 2 and 4 with each grouping of the model. `--order bm4` or `--order o4` tunes an optimised fourth-order formula instead, of Blanes and Moan or of Ostmeyer. `--ancillas 0` runs the rotations of a group in parallel, and `--ancillas 1` or `2` also shares them through that many ancillas; this needs `--grouping even-odd` (Heisenberg) or `even-odd-hopping` (both Hubbard chains). `--grouping bond-blocks` (Heisenberg only, no ancillas) puts the exchange and the field of a bond into one gate. Add `--member 8q` to tune one member and print its recipe without writing anything. Members can be tuned at the same time this way, and `--recipes <output files>` then writes the baselines.

`uv run --frozen python baselines/baselines.py --layered <task id>` tunes the baselines of a molecular task with diagonalised groups in parallel layers, with single and with paired rotations, for every ancilla count the task allows. It writes only circuits inside the caps, and an ancilla only where it lowers the T-depth.

A task or family may set `gate_set` to `clifford+rz`. Its circuits then use `RZ` with an angle in place of T gates, in the format [`README.md`](README.md#cliffordrz-circuits) describes, and are ranked on rotation count, rotation depth and ancillas. All members of a family use one gate set, and the two gate sets are never ranked together.

### A task checked by a bound

A task with `"check": "bound"` in `suite/suite.json` is too large to simulate. `suite/generate/build_suite.py` writes its terms without any figure that needs the spectrum, and `verify/certified.py` judges its entries by a commutator bound. Such a task has no ancillas and two caps: `max_terms`, the terms of one step, and `max_work`, the units of work the bound may take. Set `max_work` so that the slowest legal entry verifies within the 10 minutes of the pull-request check on the pinned runner. `uv run --frozen python baselines/baselines.py --certified <task id> --order 4` tunes and writes its baseline. A one-dimensional task can also give `patch_windows`, `{"shape": "chain" or "ring", "width": 2 to 10}`, which `verify/certified.py` uses for the patch norm of the bound's rows; a mixed variant must give the same. The windows' cost counts towards `max_work`, and `calibration/calibrate_caps.py` sets the cap from the slower of the expansion's rate and the windows'. The tuner still uses the Pauli norm, so a baseline tuned for such a task has a step or more to spare.

## Regenerating the baselines

`baselines/baselines.py` tunes each variant against the verifier, with a verified error of at most 0.98 ε. It skips a variant that another variant of the same task matches or beats. `--rebuild` checks that every committed baseline still rebuilds byte for byte from its recipe; the tests run it. A merged baseline is never rewritten: when `--certified` later finds a cheaper formula for a task, the new one is a baseline of its own, with its step count in its id, and `SUPERSEDED_CERTIFIED` in `baselines/baselines.py` keeps the old id for the steps it was committed with.

A baseline joins the replay at its merge place: it raises the bar only for the entries merged after it, and never re-judges an earlier one, whose level was final when it merged. Its place is when its directory first appeared on `main`, so a baseline changed in place keeps its old place and would re-judge the entries merged since then; to raise the bar, add the stronger baseline under a new id. A baseline with no place in that history, as in a test tree outside git, counts from the start. Changing the baselines always comes with a suite version bump, in the same pull request and under the same rule as above.

Merge a pull request that changes the baselines with a merge commit, not a squash, so the commit named in each baseline's `provenance.source_revision` stays reachable from `main`.

## Merging

A maintainer merges a pull request into `main` directly once its required checks, `checks` and `tests`, pass. There is no merge queue, and a branch need not be up to date with `main` before it merges. So when a trusted change, or an entry on the same task, has merged since a pull request's checks ran, the maintainer runs them again before merging. The `checks` job reads the trusted tree from the current `main` each time it runs, so a re-run applies any stricter check, and the duplicate check sees a circuit that another pull request has merged in the meantime. Updating the branch, or closing and reopening the pull request, also tests its tree merged with the current `main`. The ranking does not depend on any of this: the board recomputes every level in merge order.

Merge with a merge commit. The board reads merge order from `main`'s first-parent history, and baseline pull requests need a merge commit (see above).

The `tests` check is the verdict on several parallel jobs in the same workflow. `scope` reads which paths changed, `unit` runs the test suite in three shards, and `sweep` verifies every committed entry in three shards when the pull request changes an input of a verdict: a file the board's receipt memo is keyed on (`memo_key_paths` in `site/site_data.py`: the verifier closure, `uv.lock`, `pyproject.toml` and `.python-version`) or anything under `suite/`. `verify/sweep_scope.py` decides, from that one list, so a change only to the board builder, a workflow or another check runs no sweep, and `tests` still reports. A test or an entry you add lands in one of the shards without being listed anywhere. `tests/durations.json` holds measured seconds of test files and of the slowest tests, only to balance the shards: when one `unit` job takes much longer than the others, update it from the durations pytest prints there. `pytest --shard 1/3` and `verify/verify_changed.py --root . --all --shard 1/3` run one shard locally.

**Time budget.** Each `unit` and `sweep` job has 15 minutes, half of its 30-minute limit, which leaves room for a slow runner. When the slowest job of either kind passes 15 minutes, add a shard to its matrix in `.github/workflows/pr-checks.yml`; `tests/test_shards.py` checks that the matrix lists every part. On 23 December 2026, with 57 entries after the families opened, the slowest `unit` job took 4 minutes 15 seconds and the slowest `sweep` job 3 minutes 40 seconds. The slowest family entry took 100 seconds, while the pull-request check allows one up to 10 minutes. So each `sweep` shard still has room for at least one family entry at that limit, or several of the size of today's baselines. On 24 December 2026, with 79 entries, the slowest `unit` job took 11 minutes 23 seconds and the slowest `sweep` job 9 minutes 15 seconds.

A `sweep` job over its 15 minutes still passes, but the run shows a warning. In the worst case, with every one of those 57 entries at its task's gate and dense-op caps, the slowest `sweep` job would take about 18 minutes: over the budget, but within the 30-minute limit. That estimate combines the costs per gate and per dense op that `calibrate-caps` measured on the runner (run 51172424245) with the caps in `suite/suite.json`, so make it again when you raise a cap or open a family. `reverify.yml` verifies every entry in one job with a 60-minute limit, and its worst case is about 47 minutes.

## When main fails

A pull request that adds only submission data skips the Python self-tests, so a test that depends on what is under `submissions/` can first fail on `main`. When the latest `pr-checks`, `hygiene`, `site` or `reverify` run on `main` fails, `.github/workflows/main-health.yml` opens one issue, "main is failing its checks", naming the commit the failures started at. It keeps the issue up to date and closes it once all four pass. If someone closes it by hand while `main` still fails, the next run opens a new one. Watch the repository's issues to be notified.

`.github/workflows/reverify.yml` runs weekly. It verifies every entry again without the board's receipt memo, so a change in the runner shows up as a report and not as a failed deploy, and it keeps the receipts as a run artifact. After fixing something it found, start it by hand from the Actions tab: the issue stays open until it passes. `hygiene` runs the prose check over every committed note and fieldnote on each push, so it catches a note that cites a path the push removed.

A test may read the committed entries, but it must not assume who wrote them, how many there are, or which one leads a task: any of these changes when a submission merges.

## Reviewing a pull request

**A submission** is judged by the checks, not by the reviewer. What is left to read:

- the comment `pr-diagnosis.yml` posts once the checks pass: the verified figures of each added entry on every ranked axis, and whether it would move the frontier, as of that run. "Would not move the frontier" means an existing entry matches or beats it on every ranked figure, which is also what a padded or reordered copy of a known circuit looks like; the run shows the same as a warning. The frontier line is provisional: levels are set on `main` in merge order. The comment gives figures only for an entry the pull request adds, and none for one that changes `.github/`, since that run used the pull request's own workflow;
- the method, its tags and the note, which nobody verifies.

**A trusted change** is judged by the reviewer. Start from the diff of `verify/validator_manifest.json`, which lists every trusted file that changed. Then ask whether the change could make an entry pass, fail or rank differently. If it can, the sweep over all committed entries (the `sweep` jobs behind the `tests` check) has to pass, and the pull request should say which entries move. The sweep runs only for a change to an input of a verdict (see [Merging](#merging)); if a change can move an entry through a file outside that list, add the file to `memo_key_paths`. The memo key hashes every file of the list, so the same edit makes the sweep watch the file and the board re-verify the entries when it changes.

**A baseline change** is allowed next to any edit of `suite/suite.json`, however small. A replaced baseline is judged only in the `sweep` jobs, by the pull request's own verifier; the `checks` job then says `no submission added: nothing to verify`. So review the suite, the baselines and any change under `verify/` as one thing.

**Several trusted changes** all edit the manifest, so each one conflicts with the next. Merge them one at a time. To resolve the conflict, take `main`'s manifest, merge, and re-pin; never merge the hashes by hand.

## The board

`site/build.py` builds the board into a directory (`make site`), with system fonts; `--fonts`, which the deploy passes, also downloads the pinned web fonts (`site/site_fonts.py`) and serves them with the pages. It re-verifies every submission and replays each task's levels in merge order, read from `main`'s first-parent history. `.github/workflows/site.yml` builds it on every push to `main` and deploys it to GitHub Pages. The built site is never committed.

### Changes

`ledger.json` (`site/site_ledger.py`) has one record per merged entry, in merge order: its `merged_at`, task or family, level and ranked figures, the earlier value each figure is compared with, the entry it is from and the change against it, and the entries it pushed off the frontier. A significant record is compared with its significance witness, as the replay gives it; any other entry, on each axis alone, with the lowest earlier value among entries with no more ancillas, as the board's ancilla cells group them. It reads the levels and the board-advancing flag the replay gave, and computes the frontier before each merge with `verify/frontier.py`, so it never disagrees with the board. The Changes page (`changes.html`) lists the merges that moved a frontier, newest first, and each `feed.xml` item carries the same figures. Like the rest of the site, the ledger is rebuilt from `main` on each build and never committed.

### Credit

The contributors page (`contributors.html`) lists every handle that an entry's `authors`, a write-up's entry or a fieldnote's `author:` line credits, in alphabetical order, never ranked. An entry page shows the entries it builds on, from the optional `builds_on` field of `submission.json` (see [`SUBMIT.md`](SUBMIT.md)), and the entries that build on it. The field is not in the shared envelope schema, which allows extra fields: `site/site_data.py` is the only code that reads it, and it ignores a malformed one with a warning rather than fail the build, as the board does for its other optional fields.

**First with a tag.** On each task or family, the board marks the first valid entry in merge order that uses a method tag, but only once a maintainer has confirmed that the entry does use it: tags are the submitter's own words, and an unconfirmed tag earns nothing. To confirm one, a maintainer adds the entry's id and the tags to `site/confirmed_tags.json` in a pull request of its own, and re-pins the manifest as for any change under `site/`. The build fails on a confirmation that names an entry that is not merged, or a tag its `submission.json` does not declare. Confirming an earlier entry's tag later moves the mark to it.

### Background

The Background page (`background.html`, built by `site/site_background.py`) introduces the problem to a newcomer: why Hamiltonian simulation matters, why T gates are the cost, and how a Hamiltonian becomes a Clifford+T circuit.

- **No figure of the board.** The page reads the suite and its task list, never the entries, so no merge changes it. A test builds it with and without entries.
- **No rule of its own.** Where it paraphrases a rule, "What counts" in [`README.md`](README.md#what-counts) stays the binding wording. A change to a rule may need a change to the page.
- **Every claim cites `refs.bib`.** A citation of a key that is missing there fails the build. Copy a new entry's title, authors, journal, DOI and arXiv id from its arXiv or publisher page, never from memory.
- **One figure, drawn twice.** The pipeline is laid out side by side for a wide screen and top to bottom for a narrow one, and a style rule shows one of the two.

## Copied files

Files copied from unitaryfoundation/qldpc-challenge start with a provenance header naming the source path, the commit and what was adapted. Keep the header accurate when you change such a file.
