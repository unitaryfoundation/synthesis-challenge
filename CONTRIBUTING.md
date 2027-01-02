# Contributing

Most contributions are submissions: see [`SUBMIT.md`](SUBMIT.md). This file covers changes to the challenge itself: the verifier, the board, the suite, the checks and the baselines.

## Trusted paths

`verify/`, `site/`, `suite/`, `schemas/`, `calibration/`, `.github/`, `.githooks/`, `.python-version`, `pyproject.toml`, `uv.lock` and `conftest.py` decide what the board accepts and how it ranks entries.

- **Review.** A change to any of them gets a review request from the code owners (`.github/CODEOWNERS`). A maintainer reviews it before merging, by convention: GitHub does not require the review (see [Merge policy](#merge-policy)).
- **Re-pin.** The same pull request must re-pin the manifest:

  ```sh
  uv run --frozen python verify/check_validator_integrity.py --update
  ```

  The manifest diff shows exactly which trusted files changed, so a reviewer sees them at a glance, and the `checks` job fails if a trusted file drifts from its pin.
- **Dependabot.** Once a month Dependabot opens one grouped pull request that updates the pinned actions (`.github/dependabot.yml`). The workflows are pinned files, so its checks fail until a maintainer checks out its branch, re-pins `verify/validator_manifest.json` with the command above and pushes the result.
- **No mixing.** A pull request may change trusted paths or add a submission, never both. The one exception is a maintainer changing the suite together with its baselines; see [Adding a task](#adding-a-task).
- **No unwired prototypes in `verify/`.** Modules under `verify/` are either part of the live `verify/verify.py` closure (and listed in `verify.VERIFIER_FILES`) or pinned standalone `check_*`/CI helper scripts. Experimental prototypes belong in `spikes/`; `tests/test_trusted_closure.py` enforces this.

Run the tests before opening a pull request:

```sh
uv sync --frozen --group dev
make test
```

## Adding a task

A new task or family usually starts as a pilot in `fieldnotes/`. When a pilot's verdict is go and it proposes one, open an issue labelled `task-proposal` at once and name it by number in the note; a contributor who cannot set labels asks the maintainer to add it. The suite change follows as a maintainer's pull request, as below, without waiting for outside demand. The label stays until that pull request lands, or until the maintainer declines the proposal with the reason on the issue.

When setting go/no-go criteria for a pilot, avoid rules that turn viable tasks or tracks into false no-gos:

- **A one-step leader is not by itself a reason to refuse a task.** On small simulated tasks the spectral rule often yields one or two steps (including on existing scored tasks such as stretched BeH₂, LiH, and the 8-qubit Hubbard tasks). If grouping, ordering, or compilation levers still separate methods clearly, document the step count transparently or pilot a fixed non-spectral time rather than imposing a hard three-step veto.
- **Do not fold pilot discoveries into the baseline used to judge headroom.** Benchmark a candidate track against real published single-paper constructions, not an unpublished combination of every technique discovered during the pilot. Judge a track by whether distinct methods compete on the Pareto frontier, not whether a short follow-up search beats a freshly maxed-out super-baseline.
- **Apply cap and headroom checks to frontier or competitive constructions, not dominated baselines.** For bound-checked tasks, judge `max_work` against the calibrated runner budget in `suite/suite.json` (about 200 million units within the 300 s check budget) rather than an uncalibrated guess.
- **Separate parameter selection from model viability.** Pre-commit a sensible parameter grid (such as field strength, lattice size, or expansion order) when an initial parameter choice is known to risk degeneracy or cap overflow, so a bad default does not look like a no-go for the whole model.
- **Test new metrics and scoring rules on metric-native methods and sensitive regimes.** Do not reject a new cost model, sector restriction, or channel rule solely by re-scoring circuits already tuned for the old metric or by testing only the instance least sensitive to the change.

Before opening a maintainer suite pull request for a new task or family, record these admission checks (T1–T4) in the `task-proposal` issue:

- **T1 (distinct lever):** name the structural lever the task exercises that existing boards do not already test.
- **T2 (reference / baseline):** cite at least one published reference or explain the single-paper baseline plan and why figures are or are not directly comparable.
- **T3 (room and way in):** confirm at least two constructions or formula families fit the task's caps with headroom (for simulated tasks, at least one `research/kit` or `general` recipe runs; for bound tasks, at least two formula families fit `max_work`; for block-encoding tasks, at least two constructions fit qubit and δ caps).
- **T4 (cost and CI fit):** state seeded baselines, measured per-entry `verify_seconds` on the pinned runner, expected `sweep`/`site` impact, and whether `heavy_check` is required under calibrated criteria.
- **Batch size and sibling ladders:** keep maintainer suite batches to at most 2 new standalone boards (a family counts as 1 board; a `-mixed` variant counts toward the cap) unless the PR description records an explicit exception. For application-scale bound tasks without fast exact simulation, link a fast-check sibling board (`related_boards`) or justify why none is paired.
- **Data provenance and license:** new tasks include a `source` block (`citation`, `license`, optional `url`/`revision`/`sha256`/`derivation`). If `license` is `"NOASSERTION"` or `"custom-unclear"`, record an explicit `license_note` documenting the maintainer's permission/determination before freezing the task. Existing frozen task files are left untouched.
- **`task-proposal` lifecycle:** when a suite PR lands a proposal as specified, its body uses `Closes #N`. When it lands an altered variant instead, leave an explicit disposition comment on the proposal issue explaining the difference and whether to close or keep the issue scoped.

A frozen task's Hamiltonian, time and error never change. Its caps and certification fields may change, with a [suite version bump](#suite-versions), when every merged entry keeps its verdict and ranked figures. Replacing the Hamiltonian, the time or the error means adding a new task under a new id. Keep the old task in `suite/suite.json` and under `suite/tasks/` for as long as any merged entry names it: entries are immutable, and the verifier refuses one whose task it does not know. To add a task:

1. **Define it in `suite/suite.json`.** Give it its track, model, qubits, whether it is controlled, its caps and its time `t`.
   - `t` must follow the spectral rule: `t = π / (λ_max − λ_min)`, rounded to two significant figures. The task id carries it (`…-t<t>-eps1e-3`).
     A single task may instead set `"time_rule": "fixed"` with a `time_reason`, when the spectral rule's time would leave the frontier at one or two steps (see "A one-step leader is not by itself a reason to refuse a task" above); the builder refuses a fixed time without a reason, and the Rules page lists the task with its reason.
   - A molecular Hamiltonian is generated once with `suite/generate/make_hamiltonians.py` and committed as data under `suite/hamiltonians/`.
   - A lattice model is built in `suite/generate/build_suite.py`.
   - A model whose Hamiltonian changes with time is built there too, in `DRIVEN_BUILDERS`: static Pauli terms and a drive of diagonal strings, each `[pauli, amplitude, phase, frequency]` for amplitude × cos(phase + frequency × t). Its task file says `"target": "time-ordered"`, and its target is the time-ordered exponential that `verify/time_ordered.py` integrates, with the steps, Taylor degree and order that its `integrator` entry in `suite/suite.json` pins. The spectral rule does not apply, so the task gives its reason for its time. The builder refuses the task unless the bound on the target's error is ten times below the floor of the numerical margin, and twice the steps agrees within the two bounds. Its baselines are tuned by `baselines/driven.py`.
2. **Rebuild the task files:** `uv run --frozen python suite/generate/build_suite.py`. The builder checks:
   - the spectral rule;
   - the `expm` against `eigh` cross-check;
   - the non-triviality floor;
   - the 12-qubit limit.

   It refuses a task that fails any of them.
3. **Calibrate the caps** with `calibration/calibrate_caps.py` on the pinned `ubuntu-24.04` runner (via the `calibrate-caps` workflow, `.github/workflows/calibrate-caps.yml`), never on a workstation. One dispatch runs six calibrations side by side, each on its own runner, for about 15 to 25 minutes of runner time each (more as tasks are added), and its last job combines them with `calibration/slowest_caps.py`. The rule for a dense-op cap:
   - **It fits the slowest of at least six runs.** A worst-case legal circuit at the task's gate and dense-op caps must verify within 60 s in the slowest run, with no further margin. `caps.json` files of an earlier dispatch on the same verifier may be added to the six.
   - **It is never lowered below a merged entry.** When the cap that fits is below the most dense ops of a committed circuit at that width, the cap goes to that count, rounded up to a multiple of 10, and the task's `caps_status` (a family's `dense_op_caps_status`) says how far over 60 s the worst case is in the slowest run. A single cap that only an entry at a narrower width holds becomes a list, one cap per ancilla count.
   - **New caps are rounded down** to a multiple of 10, and members of one size in a family share the lowest.

   `slowest.json` gives each row's `cap_under_rule`. The slowest of six runs is the margin, because the variance is large and not an outlier. In the 17 runs of December 2026 on image 20261129.29.1 (issue #355), a dense op at 12 qubits over 10 target qubits took 23 to 31 ms in eight runs and 42 to 61 ms in the other nine. One dispatch of three runs had no slow run at all. In the first dispatch that recorded the processor, the slow runs were on Intel Xeon and the fast ones on AMD EPYC. The cost of a monomial gate and of the error computation does not follow the dense-op cost, so no single speed probe could normalise it, and the slow runs are too common to drop as outliers.

   The workflow fails when a dense-op cap does not fit and is not held at a merged entry, or when fewer than six runs reported. It keeps each run's `caps.json` and the combined `slowest.json` as run artifacts for the freeze pull request to cite. Their `pinned_runner` and `runner` fields are read from the runner's environment, including the image version, and `cpu_model` from the processor.
4. **Seed the baselines** before the task opens: `uv run --frozen python baselines/baselines.py --task <id> --source-revision <commit>`. Then list the new baseline ids under `baselines` in `suite/suite.json` and classify each one in `site/baseline_provenance.json` as `"published_single_paper"` or `"tuned_combination"`. Where the literature provides one, seed at least one published single-paper baseline alongside any tuned combination. The baselines go in the same pull request as the task, opened by a maintainer.
   - **Check that ancillas matter.** If the task allows ancillas, at least one baseline should use them and stay on the frontier, with fewer T gates or less T-depth than the best baseline without them. If none does, find out why before the task is frozen: a cap of 0, or one that no known method can use, leaves that axis idle.
5. **Leave the suite version alone.** Adding a task, family or track bumps no version and reserves none. Leave `suite_version` out of the new entry of `suite/suite.json`: the build fills in the version in force (see [Suite versions](#suite-versions)). Re-pin the manifest and run the tests.

The scope check accepts submission changes next to a change of `suite/suite.json` when a maintainer opens the pull request and every one of them is a baseline:

- a new directory whose id the pull request lists under `baselines`;
- a changed directory whose id was already listed and still is;
- a deleted directory whose id was listed and no longer is.

A merged entry that is not a baseline stays immutable, and cannot be relabelled as one. The `checks` job runs `main`'s verifier. It verifies a new baseline's circuit if `main` already has the task, and otherwise reports the baseline as deferred. The sweep behind the required `tests` check verifies every entry in full, under the pull request's own suite.

### Adding a family

A family is an entry of `families` in `suite/suite.json`. It has an `id`, `track`, `role`, `description`, `status`, `suite_version` (the version in force when it is added, which the build fills in), `revised` (only once a bump has changed a member's file), `model`, the evolution time `t` that all members share, and `members`. Each member has:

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

A task with `"check": "bound"` in `suite/suite.json` is too large to simulate. `suite/generate/build_suite.py` writes its terms without any figure that needs the spectrum, and `verify/certified.py` judges its entries by a commutator bound. Such a task has two caps: `max_terms`, the terms of one step (the declared terms of the placed blocks included), and `max_work`, the units of work the bound may take, and an ancilla cap, `max_ancillas`, for the local blocks of `verify/certified.py`, at most 64 (50 on the tasks of 96 and 100 qubits, 0 on the 36-qubit lattice). Set `max_work` so that the slowest legal entry verifies within the 10 minutes of the pull-request check on the pinned runner. `uv run --frozen python baselines/baselines.py --certified <task id> --order 4` tunes and writes its baseline. A one-dimensional task can also give `patch_windows`, `{"shape": "chain" or "ring", "width": 2 to 10}`, which `verify/certified.py` uses for the patch norm of the bound's rows; a mixed variant must give the same. The windows' cost counts towards `max_work`, and so does each block's dense check (`verify/local_blocks.py`); `calibration/calibrate_caps.py` sets the cap from the slowest of the expansion's rate, the windows' and the blocks'. The tuner takes the patch norm as well, applying the verifier's own rule at every step count it judges, so a baseline of such a task is tuned against the bound the verifier checks.

## Adding a large dataset

A file too large for git, such as a molecule's integrals or an entry's artifact over the git caps, is never committed. A file in git stays in every clone, even after it is deleted. Such a file goes to the repository's [`data` pre-release](https://github.com/unitaryfoundation/synthesis-challenge/releases/tag/data) under its SHA-256, and `suite/blobs.json` pins it. The design is in issue #484.

1. **Convert the source** to a deterministic file: an `.npz` of plain arrays (no object arrays: the verifier loads it with `allow_pickle=False`), a JSON file, or a text artifact. Record the source file's own SHA-256 in it or in the pin.
2. **Name it by its hash:** `f=$(sha256sum FILE | cut -d' ' -f1); cp FILE "$f.npz"` (or `.json`, `.txt`).
3. **Upload it** as a maintainer: `gh release upload data "$f.npz"` (or to the release its pin names in `tag`, below). **Never overwrite an asset.** Leave out `--clobber`: a pinned hash always names the same bytes, and a changed file is a new hash.
4. **Pin it** in `suite/blobs.json`: its `sha256`, `name`, `size`, `format` (`npz`, `json` or `text`), `role` (`task-data`, or `artifact` for an entry's file), its `url` in the release, an optional `tag` when the release is not the top-level `release.tag`, a `description`, its `license`, a `citation` of the data's original publication, and its `provenance`: where the source came from and how it was converted. `schemas/blobs.schema.json` gives the fields.
5. **Check it:** `uv run --frozen python verify/blobs.py check` downloads every pinned file afresh and checks its size and SHA-256.
6. **Use it by hash:** a task file names its data as `"data_sha256": "<sha256>"`, and the verifier reads it through `verify.task_data`. A task without `"terms"` takes them from a JSON data file `{"terms": [...]}`. A baseline gives its artifact as `{"kind": ..., "path": "circuit.txt", "sha256": ..., "size": ..., "blob": true}` in `submission.json` and commits no `circuit.txt`.
7. **Open one ordinary trusted pull request** with the pin and the task file or baseline. Re-pin the manifest. No binary enters git.

`verify/blobs.py` takes a file from the cache (`$SYNTH_BLOB_CACHE`, by default `~/.cache/synthesis-challenge/blobs/`) or downloads it, only from `github.com` and GitHub's release-asset hosts. It refuses a file over its pinned size, and checks the SHA-256 before the file is renamed into the cache. With no network it names the missing file and the command that fetches it (`python verify/blobs.py fetch <sha256>`). CI keeps the cache in the Actions cache, keyed on `suite/blobs.json`; when the pins change, it restores the last cache (`restore-keys: blobs-`) and downloads only the files that cache lacks. The weekly `reverify` workflow downloads every pinned file afresh, so a deleted asset fails loudly.

Each pull request may add at most 5 MB to git across all its files (`verify/check_added_blobs.py`, `MAX_ADDED_BYTES`), no file over 2 MB (`MAX_BLOB_BYTES`), and no circuit over 2 MB (`MAX_GIT_CIRCUIT_BYTES`); a file that does not grow is never refused. A file that would break either cap belongs in the `data` release. The verifier's own caps per kind (8 MiB for a gate list, 16 MiB for a block-encoding recipe) are apart from these and say what it reads, not what git takes.

GitHub takes at most 1,000 assets per release. `python verify/blobs.py list` and `check` print the assets and bytes pinned in each release, and warn once one release holds 500 assets or the pins come to 2 GB; the weekly `reverify` run shows the warning. The board shows the totals on its Rules page and in `stats.json` (`data_release`), counted from the pins. When a release nears 500 assets, upload new files to a new release (`artifacts-1`, ...) and give their pins `"tag": "artifacts-1"`; no existing pin changes.

## Suite versions

The suite version in `suite/suite.json` labels the rules entries are judged by. It does not count the tasks.

- **Adding needs no bump.** A pull request that adds a task, family or track leaves the version as it is. `suite/generate/build_suite.py` records in each new task and family `suite_version`, the version in force when it is added. Pull requests that add tasks side by side all write that same version, so none of them reserves a number or conflicts on one.
- **Changing something existing does.** Bump the minor version in the same pull request, and only then, when it changes:
  - the caps or anything else in the file of an existing task, or of a family member, under `suite/tasks/`;
  - a verdict of the verifier on any entry;
  - the receipt format;
  - the baselines of an existing task or family.
- **A frozen task's Hamiltonian, time and error are fixed.** A bump may change a task's caps and certification fields, but only while every merged entry keeps its verdict and ranked figures.
- **Record a changed task.** A task whose file the bump changes records the new version as `revised`, and a family records it for a changed member. A new entry may then not name an older version.
- **Keep the old versions.** A bump moves the prior version into `compatible_versions`, so every merged entry stays valid.
- **Release labels.** The maintainer may also cut a release label by bumping the version when they want one. Such a bump changes no task file.

`verify/check_suite_versions.py` runs in the `checks` job and enforces these rules: a task file changed under the same id needs the bump and its `revised`, a new task's `suite_version` must be a version already accepted, a recorded `suite_version` is never rewritten, and a bump keeps every earlier version.

An entry may name the current version or any version in `compatible_versions`. The real pin is the task id and the SHA-256 of the task file, which every receipt records. The verifier judges every entry on the task file now on `main`, and refuses a new entry that names a version older than its task's `revised`, or than its `suite_version` for a task never revised. So a bump does not invalidate an open submission pull request unless it changes that entry's own task.

There is no handwritten changelog. The board's [Changes](https://unitaryfoundation.github.io/synthesis-challenge/changes.html) page lists the merges that moved a frontier, and the git history of `suite/suite.json` lists every suite change.

## Regenerating the baselines

`baselines/baselines.py` tunes each variant against the verifier, with a verified error of at most 0.98 ε. It skips a variant that another variant of the same task matches or beats. `--rebuild` checks that every committed baseline still rebuilds byte for byte from its recipe; the tests run it. The block-encoding baselines (`baselines/be_baselines.py`) start from LAPACK eigendecompositions and BLAS sums, whose last bits depend on the machine, so on another machine they pass if every ranked figure is the same and α agrees to 10⁻⁹. A merged baseline is never rewritten: when `--certified` later finds a cheaper formula for a task, the new one is a baseline of its own, with its step count in its id, and `SUPERSEDED_CERTIFIED` in `baselines/baselines.py` keeps the old id for the steps it was committed with.

A baseline joins the replay at its merge place: it raises the bar only for the entries merged after it, and never re-judges an earlier one, whose level was final when it merged. Its place is when its directory first appeared on `main`, so a baseline changed in place keeps its old place and would re-judge the entries merged since then; to raise the bar, add the stronger baseline under a new id. A baseline with no place in that history, as in a test tree outside git, counts from the start. Changing the baselines of an existing task or family comes with a suite version bump in the same pull request (see [Suite versions](#suite-versions)). Seeding the baselines of a task the pull request adds does not.

Merge a pull request that changes the baselines with a merge commit, not a squash, so the commit named in each baseline's `provenance.source_revision` stays reachable from `main`.

## Merge policy

This is what GitHub enforces on `main` (ruleset 29986004 and the repository settings), and what maintainers do on top of it.

- **Required checks.** A pull request merges only when the `checks` and `tests` jobs pass. GitHub requires no review, and the branch need not be up to date with `main`.
- **Admin bypass.** Repository admins can bypass these rules, including the required checks.
- **Review by convention.** A maintainer reviews every pull request that changes a trusted path before merging it. A pull request that only adds a submission needs no code owner: the checks judge it.
- **Merged by hand.** A maintainer merges each pull request. There is no merge queue and no auto-merge.
- **Merge order.** Levels are set in merge order on `main` (see [Merging](#merging)).
- **Maintainers.** CI's list of maintainers, the only accounts that may add baselines, is the `@logins` in `.github/CODEOWNERS` (read by `verify/run_pr_checks.py`).

## Merging

A maintainer merges a pull request into `main` directly once its required checks, `checks` and `tests`, pass. There is no merge queue, and a branch need not be up to date with `main` before it merges. So when a trusted change, or an entry on the same task, has merged since a pull request's checks ran, the maintainer runs them again before merging. The `checks` job reads the trusted tree from the current `main` each time it runs, so a re-run applies any stricter check, and the duplicate check sees a circuit that another pull request has merged in the meantime. Updating the branch, or closing and reopening the pull request, also tests its tree merged with the current `main`. The ranking does not depend on any of this: the board recomputes every level in merge order.

Merge with a merge commit. The board reads merge order from `main`'s first-parent history, and baseline pull requests need a merge commit (see above).

The `tests` check is the verdict on several parallel jobs in the same workflow. `scope` reads which paths changed, `unit` runs the test suite in three shards, and `sweep` verifies every committed entry in three shards when the pull request changes an input of a verdict: a file the board's receipt memo is keyed on (`memo_key_paths` in `site/site_data.py`: the verifier closure, `uv.lock`, `pyproject.toml` and `.python-version`) or anything under `suite/`. `verify/sweep_scope.py` decides, from that one list, so a change only to the board builder, a workflow or another check runs no sweep, and `tests` still reports. A test or an entry you add lands in one of the shards without being listed anywhere. `tests/durations.json` holds measured seconds of test files and of the slowest tests, only to balance the shards: when one `unit` job takes much longer than the others, update it from the durations pytest prints there. `pytest --shard 1/3` and `verify/verify_changed.py --root . --all --shard 1/3` run one shard locally.

**Time budget.** Each `unit` and `sweep` job has 15 minutes, half of its 30-minute limit, which leaves room for a slow runner. When the slowest job of either kind passes 15 minutes, add a shard to its matrix in `.github/workflows/pr-checks.yml`; `tests/test_shards.py` checks that the matrix lists every part. On 23 December 2026, with 57 entries after the families opened, the slowest `unit` job took 4 minutes 15 seconds and the slowest `sweep` job 3 minutes 40 seconds. The slowest family entry took 100 seconds, while the pull-request check allows one up to 10 minutes. So each `sweep` shard still has room for at least one family entry at that limit, or several of the size of today's baselines. On 24 December 2026, with 79 entries, the slowest `unit` job took 11 minutes 23 seconds and the slowest `sweep` job 9 minutes 15 seconds.

A `sweep` job over its 15 minutes still passes, but the run shows a warning. In the worst case, with every one of those 57 entries at its task's gate and dense-op caps, the slowest `sweep` job would take about 18 minutes: over the budget, but within the 30-minute limit. That estimate combines the costs per gate and per dense op that `calibrate-caps` measured on the runner (run 51172424245) with the caps in `suite/suite.json`, so make it again when you raise a cap or open a family. `reverify.yml` verifies every entry in one job with a 60-minute limit, and its worst case is about 47 minutes.

**Heavy tasks.** A task that `suite/suite.json` marks `"heavy_check": true` has a check that takes minutes and gigabytes: a FeMoco staged-check recipe of the block-encoding track takes ~5–6 minutes median (max ~6.1 minutes, ~6.3 GB RAM; measured on published CI receipts, 2026-12-31), and cold non-staged checks can be slower. Its entries never run inside the budgets above. `verify/verify_changed.py` leaves them out unless it is given `--heavy only`, the unit tests leave out their baselines (`HEAVY` in `tests/test_verifier.py`), and each is verified alone, one at a time, in a step with a 60-minute limit of its own:

- **A pull request that adds one:** the trusted step "verify added heavy entries" of the `checks` job, after the 600-second verification of the other entries. The job's limit is 85 minutes.
- **A change to an input of a verdict:** the `heavy` jobs of `pr-checks.yml`, next to the `sweep` jobs, under the pull request's own verifier, split over two runners as the sweep is (`--shard`). The `tests` check requires them whenever it requires the sweep. Add a shard when one passes about 40 minutes.
- **The board:** the `heavy` jobs of `site.yml`, before the build, split the same way. They verify the heavy entries the memo lacks and hand their receipts to the build as artifacts of the run, so the build, with its four workers and its 28-minute limit, finds them memoized. With a warm memo they take about a minute.
- **The weekly run:** a step of its own in `reverify.yml`, with a limit of 100 minutes, one entry at a time: two at once would need 13 GB of the runner's 16.
- **Calibration:** `calibrate-caps.yml` times the heavy tasks in six runs of their own (`calibrate_caps.py --heavy only`), against `--heavy-budget`, 2,400 seconds.

## When main fails

A pull request that adds only submission data skips the Python self-tests, so a test that depends on what is under `submissions/` can first fail on `main`. When the latest `pr-checks`, `hygiene`, `site` or `reverify` run on `main` fails, `.github/workflows/main-health.yml` opens one issue, "main is failing its checks", naming the commit the failures started at. It keeps the issue up to date and closes it once all four pass. If someone closes it by hand while `main` still fails, the next run opens a new one. Watch the repository's issues to be notified.

`.github/workflows/reverify.yml` runs weekly. It verifies every entry again without the board's receipt memo, so a change in the runner shows up as a report and not as a failed deploy, and it keeps the receipts as a run artifact. It then compares them with the memo the board last saved: every receipt the memo would serve must equal the fresh one, verify_seconds aside, with the float figures of each error block (the achieved error, its bounds and margin, the drift, the leakage and the phase) equal to within `FLOAT_TOL` times the larger of the figure and epsilon (`site/board_memo.py`). Those figures can change in their last bits from one processor to another, since OpenBLAS picks its kernels by processor; every other field, the verdict among them, must be equal exactly. Every verification runs with one BLAS thread (`verify/blas_threads.py`), in the main process or in a worker, so a receipt does not depend on the number of cores or of workers, and the board, the weekly run and the sweep each run one worker per core of the runner. After fixing something it found, `main-health.yml` automatically dispatches `reverify` once for the new `main` commit (or you can start it by hand from the Actions tab): the issue stays open until it passes. `hygiene` runs the prose check over every committed note and fieldnote on each push, so it catches a note that cites a path the push removed.

A test may read the committed entries, but it must not assume who wrote them, how many there are, or which one leads a task: any of these changes when a submission merges.

## Reviewing a pull request

**A submission** is judged by the checks, not by the reviewer. What is left to read:

- the comment `pr-diagnosis.yml` posts once the checks pass: the verified figures of each added entry on every ranked axis, and whether it would move the frontier, as of that run. "Would not move the frontier" means an existing entry matches or beats it on every ranked figure, which is also what a padded or reordered copy of a known circuit looks like; the run shows the same as a warning. The frontier line is provisional: levels are set on `main` in merge order. The comment gives figures only for an entry the pull request adds, and none for one that changes `.github/`, since that run used the pull request's own workflow;
- the method, its tags and the note, which nobody verifies.

**A trusted change** is judged by the reviewer. Start from the diff of `verify/validator_manifest.json`, which lists every trusted file that changed. Then ask whether the change could make an entry pass, fail or rank differently. If it can, the sweep over all committed entries (the `sweep` jobs behind the `tests` check) has to pass, and the pull request should say which entries move. The sweep runs only for a change to an input of a verdict (see [Merging](#merging)); if a change can move an entry through a file outside that list, add the file to `memo_key_paths`. Every memo key hashes each file of the list, so the same edit makes the sweep watch the file and the board re-verify the entries when it changes. A key holds a verifier file in part only where `site/board_memo.py` says which part an entry reads: its own task's entry in `suite/suite.json` and `MANIFEST.json`, the envelope schema's pin, and `verify/certified.py` or `verify/mixtures.py` on a path that does not run them. A change that makes `verify/verify.py` read another key of `suite/suite.json`, or another name from one of those two modules, fails `tests/test_board_memo.py` until that file says how the key holds it. `python site/build.py --cache-dir DIR --cold` verifies every entry again and memoizes it afresh.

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
