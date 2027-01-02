# Submitting a circuit

A submission is one pull request that adds one directory, `submissions/<id>/`, holding exactly two files: `circuit.txt` and `submission.json`. CI verifies it with the trusted verifier from `main`. Once it merges, the board rebuilds and ranks it.

New here? [`starter/`](starter/) runs the whole loop on the smoke task, and the [FAQ](FAQ.md) covers common questions. To search for a better circuit, [`research/AUTORESEARCH.md`](research/AUTORESEARCH.md) goes from the frontier to a dry run with a small toolkit.

## What makes a submission interesting

Look at the task's frontier first: `uv run --frozen python cli/synth.py frontier <task id>`, or its page on the board. `cli/synth.py targets <task id>` turns it into numbers to aim for: per ancilla budget, the entries to beat and the T-count and T-depth that clear the 5% bar. `cli/synth.py history <task id>` replays the task's entries in merge order, as the board does: each one's level, training regime and witness.

- **It moves the frontier.** An entry is worth filing when no existing entry matches or beats it on all three of T-count, T-depth and ancillas. A dominated circuit can still be valid, but it adds nothing to the board.
- **It clears the 5% bar.** A significant record cuts T-count or T-depth by at least 5% while the other rises by at most 5%, against one point of the significance frontier that uses no more ancillas. A large gain on one axis bought with more than 5% on the other is a record, not a significant record.
- **It opens an ancilla cell.** Each task shows a frontier per ancilla budget (`ancillas ≤ k`). Matching an entry with fewer ancillas is a record, though never significant on that ground alone.
- **It explains itself.** A `notes/<id>.md` that says what was done and why it works, what was searched and what did not work, and how to rebuild the circuit, lets the next person build on it. Code others can run, a [recipe](recipes/README.md) or a pinned public source, is best; without one, the note writes the circuit's final choices down as data.

Three kinds of entry are welcome even when they lose. Each is verified and listed with its receipt like any entry, and a dominated one is never a frontier point.

- **A public compiler run as it is,** declared `"general"`. The gap to the tuned entries shows what the tuning is worth. File at most one per compiler and task, and name the compiler, its version and its settings in the note. [`spikes/public_compilers.py`](spikes/public_compilers.py) runs three of them.
- **A tool's own published configuration,** declared `"general"`. A tool's developers may file one more configuration per tool, beyond the run as it is: one entry with it on each task. It must meet four conditions:
  - **Published elsewhere:** it is published independently of this board, as a release preset or in a paper, and the note cites it by version.
  - **Every task:** it is filed on every scored task the tool supports, not only on those where it does well.
  - **Chosen blind:** it was fixed without running it on these tasks, not even to set its steps or precisions. Nobody can check this; it rests on the filer's word. A configuration tuned by running it on these tasks may well be `"general"` under the rule in [section 3](#3-write-submissionjson), but this exception does not cover it: it is an ordinary entry, worth filing only if it reaches the frontier.
  - **From the developers:** the handle that opens the pull request is a public maintainer handle of the tool, such as one listed in its repository.
- **The first entry with a method tag.** One dominated entry per method tag per task may be filed when no entry on that task uses the tag yet. It needs a `notes/<id>.md` and a [recipe](recipes/README.md) or a pinned public source. Tags are self-declared, so a maintainer checks at review that the tag fits the method. A person decides to file it; an agent does not file one on its own initiative.

Two commands show what others have done, offline, from your local checkout:

- `cli/synth.py recent` lists the last merged entries, with their figures and methods, and the newest fieldnotes. `--limit N` changes how many.
- `cli/synth.py negatives --task <task id>` prints what the fieldnotes on that task found, and what would make a retry worthwhile. It also prints the notes that name no task, since those are about the whole suite.

[`research/OPEN_PROBLEMS.md`](research/OPEN_PROBLEMS.md) lists, per task, method families the rules admit that no entry has tried, each with a paper to start from and a reason it may fail.

If an idea did not beat the frontier, a [fieldnote](#write-ups-and-fieldnotes-optional) is the better contribution: it saves others from repeating it.

## Contribute with an AI agent

Agents are welcome. You open the pull request, you are the author, and the model and tool are named in `provenance`. Start the agent in a clone of the repository with a prompt like this one, after filling in the first two lines:

```text
Task: <task id from `uv run --frozen python cli/synth.py tasks`>
My GitHub login: <login>

Find a cheaper Clifford+T circuit for this Synthesis Challenge task.

1. Read AGENTS.md and SUBMIT.md, and follow them. Read the task's file under suite/tasks/.
2. Run `uv run --frozen python cli/synth.py frontier <task id> --json`, and the same with `targets`. Run
   `uv run --frozen python cli/synth.py recent --json` and `uv run --frozen python cli/synth.py negatives --task <task id> --json`.
   Read the notes/ files of the entries on that frontier, and the fieldnotes that bear on your idea, so that you do not
   repeat what was tried.
3. Propose two or three approaches, with the gain you expect from each, and wait for my choice.
4. Build the circuit as a gate list. Check it with `uv run --frozen python cli/synth.py new ... --dry-run`.
   Only the verifier's receipt counts: do not report a figure it did not print.
5. If the circuit advances the frontier, write the entry and notes/<id>.md, then run
   `uv run --frozen python cli/synth.py submit <id> --author <login>`. It prints the branch, commit, preflight,
   push and pull request it would make, and changes nothing. Show me its output, and rerun it with `--yes` only
   when I ask you to open the pull request; an agent stays stage-only and opens nothing on its own initiative.
6. If it does not, draft a fieldnote on what was tried and why it fell short.
```

## 1. Pick a task

The tasks are listed in the [README](README.md#tasks) and on the board, and pinned in [`suite/tasks/`](suite/tasks/). Each task file gives:
- the Hamiltonian, as Pauli terms;
- the evolution time `t` and ε;
- whether the target is controlled (qubit 0 is then the control);
- the caps on ancillas, gates and dense ops.

Your circuit implements e^{−iHt}, or its controlled version, within ε = 10⁻³ in the phase-invariant clean-ancilla spectral norm.

## 2. Write `circuit.txt`

```text
synthesis-circuit 2
task <task id>
qubits <total qubits, ancillas included>
<run lines and two-qubit lines>
```

The format is strict: only the order of two-qubit gates on disjoint qubits is yours to choose, and changing it does not make a new circuit. See [the README](README.md#a-submission) for the grammar and [`starter/`](starter/) for an end-to-end example. The easiest way is the `synth` CLI, which accepts either a JSON gate list (`--gates`) or an OpenQASM 2.0 Clifford+T file (`--qasm`), writes both files, verifies them, and reports whether your circuit advances the Pareto frontier of your local checkout, so pull main first (pass `--dry-run` to test without writing, or `--training-regime general|instance_specific` to record the compiler regime):

```sh
uv run --frozen python cli/synth.py tasks
uv run --frozen python cli/synth.py frontier <task id>
uv run --frozen python cli/synth.py new <task id> <id> --gates gates.json --author @you --method "what you did" --tag trotter-product --training-regime general
```

Add `--note-file note.md` to copy your write-up into `notes/<id>.md`; without it, and with no `notes/<id>.md` already there, `new` and `make preflight` warn that the entry will have no write-up. Add `--reference arXiv:2209.03478` (repeatable; also `doi:<DOI>` or a `refs.bib` key) to record the works the entry builds on.

To start from the recipe of an entry on the frontier, run `uv run --frozen python cli/synth.py start <task id> [<entry id>] <folder>`: it copies the recipe into the folder, checks that it rebuilds the entry, and writes the gate list `new` takes (see [`research/AUTORESEARCH.md`](research/AUTORESEARCH.md)).

To convert an OpenQASM 2.0 file to a JSON gate list directly, run `uv run --frozen python cli/synth.py import-qasm circuit.qasm --out gates.json`.

Or build a gate list and let the verifier write the file:

```python
import sys; sys.path.insert(0, "verify")
import verify
text = verify.dumps_circuit(task_id, n_qubits, gates)  # gates: [["H", 0], ["CNOT", 0, 1], ...]
```

Gates are H, S, Sdg, X, Y, Z, T, Tdg, CNOT and CZ. Qubits 0 to `target_qubits − 1` are the target; any qubit above that is an ancilla, which starts in |0⟩ and must end in |0⟩.

### Check a circuit before synthesis

If your circuit is a product formula with `RZ` rotations, `check-rz` measures its error before you synthesize them, for a single task or for one member of a family (by the member's task id):

```sh
uv run --frozen python cli/synth.py check-rz <task id> --gates rotations.json
```

- **Input:** the gates above plus `["RZ", q, angle]`, meaning diag(e^(−iθ/2), e^(iθ/2)) with the angle in radians, or `--qasm` with `rz(angle)`. Any angle will do. Write other rotations and controlled rotations in terms of these gates.
- **Output:** the error of the formula alone, how much of ε it leaves for synthesis, and the dense ops the circuit will need once each rotation is a Clifford+T word, against the task's cap. If the error is far over ε, it also tests for reversed qubits and, on a controlled task, for a missing identity term.
- **It is not a submission check.** Entries for these tasks are Clifford+T only, and `new` and `import-qasm` refuse `RZ`.

## 3. Write `submission.json`

```json
{
 "schema_version": "0.1.0",
 "challenge_id": "ft.block-synthesis",
 "challenge_version": "<the current suite version, version in suite/suite.json>",
 "track_id": "<the task's track>",
 "task_ids": [
  "<task id>@<suite version>"
 ],
 "submission_id": "<id, the directory name>",
 "authors": [
  "@your-github-handle"
 ],
 "method": {
  "name": "<what you did, in a few words>",
  "tags": [
   "<method tag>"
  ]
 },
 "artifact": {
  "kind": "synthesis-circuit",
  "path": "circuit.txt",
  "sha256": "<SHA-256 of circuit.txt>"
 },
 "provenance": {
  "source_repository": "<where your code lives>",
  "source_revision": "<its commit>",
  "references": [
   "<optional: arXiv:<id>, doi:<DOI> or a refs.bib key>"
  ]
 },
 "training_regime": "<general or instance_specific>"
}
```

- `<id>` is 1 to 128 characters of lowercase `[a-z0-9-]`, starting with a letter or digit.
- `method.tags` must come from `method_tags` in `suite/suite.json`, the pinned list of method filters; `other` covers anything it lacks.
- `authors` must include the GitHub account that opens the pull request. A maintainer filing on someone's behalf adds themselves as a co-author.
- Only the baselines listed in `suite/suite.json` may set `"baseline": true`.
- The file must be written exactly as `json.dumps(doc, indent=1, ensure_ascii=False)` writes it, plus a final newline; `uv run --frozen python verify/check_submissions_format.py --fix` rewrites it that way.
- If an AI model or tool helped, name it in `provenance.agent_model` and `provenance.agent_harness`, not in `authors`.
- `provenance.references` is optional: leave it out, or list the works the entry builds on, each once. An item is an arXiv id (`arXiv:2209.03478`, or `arXiv:quant-ph/0505030`), a DOI (`doi:10.1073/pnas.1801723115`) or a key of [`refs.bib`](refs.bib) such as `childs2018toward`. The entry page links them to arxiv.org, doi.org and the board's References page. The pull-request checks refuse a key `refs.bib` lacks; cite such a work by its arXiv id or DOI. Check every item against its arXiv or DOI page: never list a work you have not read.
- `training_regime` is required for every entry that is not a baseline: the envelope schema (`schemas/submission.schema.json`) requires it, so `verify` fails without it. It tells a reader whether your result would carry over to a new Hamiltonian without a new search on this one. The line falls between the circuit's accuracy and its structure. Running the verifier counts as looking at this task's own unitary or error.
  - `"general"`: what you chose by looking at this task's own unitary or error sets only how accurate the circuit is, or picks a method from a fixed list you named in advance. That covers:
    - the number of steps;
    - rotation precisions, one for the whole circuit or one per class of rotation;
    - bit widths and truncation thresholds, such as a block encoding's coin, angle and basis bits, its `pg_delta` and its factorization truncation;
    - how many factors or terms to keep;
    - a pick among standard methods named in advance, such as "Suzuki 2, Suzuki 4 or BM4, whichever is cheapest at ε".

    Tuning these with the verifier in the loop is fine. The test: a reader could run the same procedure on another Hamiltonian of the same kind and get a comparable circuit, with no search that depends on this instance. Examples: a standard fourth-order Suzuki formula, with the precision loosened until the circuit only just passes; a double-factorized block encoding whose coin, angle and basis bit widths and factorization truncation were chosen to meet the task's δ.
  - `"instance_specific"`: the circuit's structure was searched or fitted to this instance. Examples: a term order or grouping found by annealing against the exact Trotter error; fitted splitting coefficients or angles; searched gate words; per-term choices made by looking at this task's exact error; constants fitted on a set of instances that includes this one, as for the layered BeH₂ baselines.
  - **Trying a few variants of a method.** What you varied decides, not how the one you kept was picked. Keeping the cheapest of a list of methods named in advance, or of a grid of steps, precisions, bit widths or thresholds, is `"general"`, even when the verifier decided. Keeping the best of several term orders, groupings, splittings or words, judged on this task's unitary or error, is `"instance_specific"`, however short the list was. A structure that follows from a rule that looks only at the Hamiltonian's terms, such as "group by Pauli type" or "apply terms below 1% of the largest once", is `"general"`.
  - **Reusing another entry's structure.** A choice keeps the regime of how it was made. A grouping, order, weights or words that anyone searched or fitted against this task's unitary or error is `"instance_specific"` when reused. A part that follows from a rule on the terms stays `"general"`, wherever you read it. A search on other instances, fixed beforehand and excluding this one, stays `"general"`.
    - `submissions/hubbard-2x2-8q-suzuki4-diagonalised/` takes its three groups from `submissions/hubbard-2x2-8q-term-order-search/`, which found them by annealing against this task's exact error. Its author chose only the formula, the steps and one precision, but the groups make it `"instance_specific"`, as it declares.
    - The even-odd hopping groups of `submissions/baseline-hubbard-chain-suzuki4-even-odd-hopping-parallel/` follow from a rule on the terms (`even-odd-hopping` in `baselines/baselines.py`). Reused on the Hubbard 1x4 task, they stay `"general"`.
  - **Arithmetic examples.** Choosing a polynomial degree from a fixed list named in advance, uniform segment count, bit widths, or iteration counts to meet the tolerance — or a published shift-and-add/polynomial circuit family parameterized only by precision or iterations — is `"general"`. Searching for polynomial coefficients, specific domain split points/pivots, table masks, or word/basis choices fitted against this task's fixed function table or exact output error is `"instance_specific"`, unless produced by a fixed published algorithm rule.
  - **Non-DF block-encoding examples.** A Pauli-LCU construction built by a fixed rule from the Hamiltonian's terms (coefficients to alias amplitudes, canonical sign handling), tuning only truncation thresholds, coin/coefficient bit widths and lookup block bits to meet δ, is `"general"`. Rotating factor directions or optimizing coefficients specifically against this task's two-body integrals to cancel truncation error, or searching groupings/basis choices against this task's exact block error, is `"instance_specific"`.
  - Merged entries keep what they declared under earlier, stricter rules, so many that would now be `"general"` say `"instance_specific"`. Their files are not changed.
  - The board shows the value as self-reported, filters on it and exports it in `leaderboard.json`. Below a task's frontier it names the lowest T-count and T-depth among the entries that declare `"general"` and the baselines that don't declare `"instance_specific"`, as an unranked comparison, unless the frontier holds only those. The value never affects the ranking.
- `provenance` decides how the board marks your entry's source, which never affects its rank. A public web address with a full commit hash is marked `declared-source`, as your claim and not as checked. Without both, the entry is marked `unpublished`. If nothing is public, write `"unpublished"` in both fields, and give the circuit's final choices as data in the Reproduction section of `notes/<id>.md` (see [Write-ups and fieldnotes](#write-ups-and-fieldnotes-optional)). A merged [recipe](recipes/README.md) changes the mark to `recipe`, the only one the tests check. `leaderboard.json` exports the mark as `source_status`.
- `builds_on` is optional: a list of the ids of entries already on the board that yours builds on, such as `"builds_on": ["hubbard-1x4-8q-dst-splitting-mitm"]` for a circuit that starts from that entry's. Your entry page links to each one, and each one's page links back to yours. Name only baselines and entries merged before yours; the board drops any other id. It is a board-only field: the verifier and the pull-request checks do not read it, and the board ignores the whole field, with a warning in its build log, unless it is a non-empty list of entry ids. Nothing checks the claim, and it never affects the ranking. Credit an outside source, such as a paper or another repository, in `method.name` or your write-up instead.
- The method, any self-reported numbers and the provenance are shown on the board as declared by you. Everything ranked is recomputed by the verifier.
- **A circuit over 2 MB is given by hash.** A committed circuit file takes at most 2 MB (2,000,000 bytes) in git (`verify/check_added_blobs.py`, `MAX_GIT_CIRCUIT_BYTES`, mirrored by the pre-commit hook), matching any other file. That cap is apart from what the verifier reads, which stays 8 MiB for a gate list or formula and 16 MiB for a block-encoding recipe. A larger artifact is not committed: your directory holds `submission.json` alone, and its `artifact` pins the file outside git (issue #484).
  1. **Host the file** as a release asset on your own public GitHub repository or fork (for example, `gh release upload <tag> <file>`). Only `https://github.com/<owner>/<repo>/releases/download/<tag>/<asset>` URLs are fetched.
  2. **Optionally compress with gzip** (`gzip -n -9 circuit.txt`, recommended for large block-encoding recipes). When compressed, set `"encoding": "gzip"` and include `"compressed_sha256"` and `"compressed_size"` for the downloaded `.gz` asset; `"sha256"` and `"size"` always refer to the **uncompressed** canonical circuit file so receipts and duplicate checks are invariant to compression settings. Decompression stops at the format's uncompressed cap (16 MiB for recipes, 8 MiB for gate lists/formulas). A `.gz` may not be declared larger than its contents by more than 0.1% plus 4 KiB (`verify/blobs.py`, `max_compressed_size`), and nothing may follow the gzip member.
  3. **Write `submission.json`** with `"blob": true`:
     ```json
     "artifact": {
       "kind": "synthesis-circuit",
       "path": "circuit.txt",
       "sha256": "<uncompressed SHA-256>",
       "size": 14412269,
       "blob": true,
       "url": "https://github.com/<owner>/<repo>/releases/download/<tag>/circuit.txt.gz",
       "encoding": "gzip",
       "compressed_sha256": "<compressed SHA-256>",
       "compressed_size": 2150432
     }
     ```
     For an uncompressed upload, omit `"encoding"`, `"compressed_sha256"`, and `"compressed_size"`. An optional `"tag"` names the target release tag on this repository (default: `data`).
  4. **Mirror before merge.** Pull-request checks verify mirror-first from this repository's release and may fall back to your `artifact.url` on HTTP 404. Before merging, a maintainer runs the `mirror-blob` workflow (`.github/workflows/mirror-blob.yml`, backed by `verify/mirror_blob.py`), which fetches your asset, verifies every hash and size, and uploads `<sha256>.txt` (or `<compressed_sha256>.txt.gz`) to this repository's release without `--clobber`. It then re-runs the failed jobs of your pull request's checks, so nothing is left for you to do. On `main` and in weekly `reverify.yml`, only this repository's mirrored release is trusted. Existing task baselines pinned in `suite/blobs.json` continue to omit `url`.

### Family entries

Three families are open: the Heisenberg chain, the Hubbard chain and the Hubbard chain at three couplings, listed under `families` in `suite/suite.json`. A family whose status is `draft` takes no entries yet. A family is one model at several sizes, listed under `families`, and an entry for it holds one circuit for every member:

- **Files:** `submission.json` and one `circuit.<member>.txt` per member, such as `circuit.8q.txt`, each in the format of section 2 and naming that member's task. A missing or extra file is refused.
- **Envelope:** `family_id` names the family, `task_ids` lists every member's task in the order of `suite/suite.json`, and `artifact` has kind `synthesis-circuit-family` with the SHA-256 of each circuit file.
- **Command:** `synth.py new` writes all of it from one gate list or OpenQASM file per member:

```sh
uv run --frozen python cli/synth.py new <family id> <id> --member 8q=8q.json --member 10q=10q.qasm \
  --author @your-github-handle --method "<what you did>" --tag <tag> --training-regime general
```

The entry passes only if every member does. [How it is ranked](#how-it-is-ranked) covers family records.

### Entries for a task checked by a bound

The tasks checked by a bound, at 36 and 100 qubits, take a product formula instead of a circuit, because their error is certified and never simulated (see the README). The entry still holds `circuit.txt` and `submission.json`, and `circuit.txt` reads, for a formula of words only:

```text
synthesis-formula 1
task <task id>
steps <how many times the step is repeated>
order <1 to 8: how far the bound is expanded>
factor
X0X1 0.0123 HTSHTHtH
Y0Y1 0.0123 HTSHTHtH
factor
Z0 -0.0481 THTSHT
```

- **A term** is a Pauli string, a coefficient c and a word. It stands for the rotation e^{-i c P}, and the word, over the letters of section 2 and applied left to right, approximates e^{-i c Z}. Write `-` for an empty word.
- **A factor** is a set of terms that commute. The step applies the factors in file order, and the circuit is `steps` copies of the step.
- **One spelling:** qubits rise within a string, and a coefficient is the shortest decimal of its double.
- **The check:** `steps` × (the bound on the step + the summed word errors) ≤ ε. A higher `order` gives a tighter bound and takes more work, up to the task's `max_work`. A formula one order above its own is the least that is useful. On the chains and the ring, whose task files give `patch_windows`, the rows of the bound take the patch norm over windows of 8 consecutive qubits, a tighter bound than the Pauli norm whose windows count towards `max_work`; [the README](README.md#tasks-at-application-size) describes it.
- **Command:** `synth.py new <task id> <id> --formula formula.json ...`, with `{"steps": 12, "order": 6, "factors": [[["X0X1", 0.0123, "HTSHTHtH"], ...], ...]}`.

`baselines/baselines.py` has a worked example in `certified_formula` and `tune_certified`.

#### Local blocks

A factor may also hold *local blocks*: small Clifford+T circuits, each checked densely against the exponential of the terms it declares. A block can implement several terms at once, such as the three exchange terms of a Heisenberg bond as one rotation on the AND of its two qubits, held in an ancilla. The file then starts with `synthesis-formula 2` and lists its blocks before its factors:

```text
synthesis-formula 2
task <task id>
steps 7
order 6
block 2 1
term X0X1 0.0123
term Y0Y1 0.0123
term Z0Z1 0.0123
gates H:0 CNOT:0:1 T:2 Tdg:2 CNOT:0:1 H:0
factor
Z0 -0.0481 THTSHT
place 0 1,2 100
place 0 3,4 101
```

- **A block** is `block <system qubits> <ancillas>`, at most 10 qubits in all, then its declared terms, `term <Pauli string> <coefficient>` on its system qubits 0, 1, ..., and one line of gates over H, S, Sdg, X, Y, Z, T, Tdg, CNOT and CZ on its qubits, system qubits first, then ancillas. The terms of a block need not commute. It stands for e^{-i H_b}, H_b the sum of its declared terms.
- **A placement** is `place <block> <system qubits> <ancillas>`: where the block's system qubits go on the task's qubits, and where its ancillas go, on qubits from the task's width up to its ancilla cap (100 to 149 on the 100-qubit tasks), or `-` for none. Ancillas start in |0⟩ once, for the whole circuit. A block may assume its ancillas are clean and must leave them clean; two placements may share an ancilla, and then run one after the other.
- **A factor** lists its terms first, then its placements. Its operator is the sum of its terms and of its placed blocks' declared terms, each Pauli string at most once. Two strings of different terms or placements that share a qubit must commute; within one block they need not.
- **One spelling:** blocks are numbered from 0 in the order they are first placed, each is placed at least once and no two are the same, and a block's terms rise by their bit masks (x, then z, with qubit q on bit q).
- **The check:** each block's error is the distance, up to a phase, of its circuit, ancillas starting and ending in |0⟩, from e^{-i H_b} with its ancillas in |0⟩. [`verify/local_blocks.py`](verify/local_blocks.py) computes it by dense simulation with a proven allowance for rounding, and it counts towards `max_work`. Then `steps` × (the bound on the step + the word errors + the error of every placement) ≤ ε.
- **The figures:** a placement adds its block's T gates, and its block's T-depth by the rule of section 2 counts in the layout as a word's T gates do; a placement shares a layer with no item on its qubits or its ancillas. The ancillas are the highest one placed, less the task's width, plus one.
- **Command:** the JSON for `--formula` takes `"blocks": [{"qubits": 2, "ancillas": 1, "terms": [["X0X1", 0.0123], ...], "gates": [["H", 0], ["CNOT", 0, 1], ...]}]`, and a factor also takes placements `{"block": 0, "qubits": [1, 2], "ancillas": [100]}`; `synth.py new` writes the one spelling. [`schemas/formula_input.schema.json`](schemas/formula_input.schema.json) describes the JSON.

Ancillas are ranked, so an entry with blocks that uses ancillas lands in its own ancilla cell of the frontier and displaces no entry without them. The construction in `spikes/certified_blocks.py` builds bond and on-site blocks for the Heisenberg and Hubbard chains ([`fieldnotes/2026-12-25-certified-blocks-pilot.md`](fieldnotes/2026-12-25-certified-blocks-pilot.md)).

#### Segments

A formula may also split the time t into *segments*, each a formula of its own with its own step size, order and factors: a multiscale or multirate schedule, or a cheap first and last step around a costlier middle. The file then starts with `synthesis-formula 3`, lists any blocks as `synthesis-formula 2` does, and then its segments:

```text
synthesis-formula 3
task <task id>
segment 1/4
steps 2
order 4
factor
Z0 -0.012 THTSHT
segment 3/4
steps 3
order 6
factor
X0X1 0.0123 HTSHTHtH
Y0Y1 0.0123 HTSHTHtH
factor
Z0 -0.0241 THTSHT
```

- **A segment** is `segment <share>`, `steps <count>`, `order <1 to 8>`, then its factors, with terms and placements as above. The share is the segment's part of t, an exact fraction: `p/q` in lowest terms with 0 < p < q. Segment j stands for e^{-i H t share_j}, and its circuit is `steps` copies of its step.
- **The shares add up to exactly 1**, checked in exact rational arithmetic, so that the segments multiply to e^{-iHt}. Shares of t rather than times keep the check exact when t, such as 0.4, is not a binary fraction.
- **The circuit** is the segments in file order, the first one first.
- **The blocks** are declared once, before the first segment, and any segment may place them. Ancillas start in |0⟩ once, for the whole circuit, and every placement leaves them clean, so the segments share the task's one range of ancillas.
- **One spelling:** 2 to 256 segments; one segment is `synthesis-formula 1` or `2`. Blocks are numbered in the order they are first placed, over the whole file. Two adjacent segments with the same step size (share / steps), order and factors are one segment, and must be written as one.
- **The check:** the sum over the segments of `steps` × (the bound on the segment's step + its word errors + its block errors) ≤ ε. Each segment's bound is the one above, for its own step of t × share / steps. On a `-mixed` task the sum bounds half the diamond distance, which adds up over segments as it does over steps. [`verify/certified.py`](verify/certified.py) has both proofs.
- **The caps:** `max_terms` caps the declared terms of one step of each segment, `max_work` the work of all segments together (each block's dense check counts once), and the steps of all segments add up to at most 1,000,000. The ancilla range is unchanged.
- **The figures:** T-count is the sum over segments of `steps` × the T gates of its step, and T-depth the sum of `steps` × its step's T-depth: factors follow one another, so this is the T-depth of the whole circuit unrolled. The receipt's `terms` and `factors` are the most of one step of any segment, and `segments` counts them.
- **Command:** the JSON for `--formula` takes `{"segments": [{"share": "1/4", "steps": 2, "order": 4, "factors": [...]}, ...]}` in place of `steps`, `order` and `factors`, and `"blocks"` as above; `synth.py new` writes the one spelling, the share in lowest terms.

### Entries with mixtures

Only the tasks whose id ends in `-mixed`, with `"mixtures": true` in their task file, take a mixture. The verifier refuses one anywhere else. A *mixture* is one token that lists Clifford+T words with integer counts. Each time the circuit runs, word j is drawn with probability nⱼ / N, where N is the sum of the counts, afresh and independently of every other draw.

```text
synthesis-circuit 2
task molecular-evolution.h4-chain-8q-uncontrolled-t0.62-eps1e-3-mixed
qubits 8
3 H{2:HTHtS,1:ZHTHTZ,1:sHTHtSS}H
```

- **The token:** `{n1:word1,n2:word2,...}`, with 2 to 64 elements. A word is over the letters of section 2, applied left to right, or `-` for the empty word. A count is a positive integer without leading zeros, and the counts sum to at most 2⁵³.
- **One spelling:** the words are distinct and in ASCII order, so `-` comes first and capitals before lowercase. The counts have no common factor. `synth.py new` writes the token from a gate list: `["MIX", 3, [[2, "HTHtS"], [1, "sHTHtSS"], [1, "ZHTHTZ"]]]`, in any order and with any common factor.
- **In a circuit:** a mixture is a single-qubit operation, so it sits in a run, between letters or alone, as in `3 H{...}H` above.
- **In a formula:** the token takes the place of a term's word, and each element approximates the term's e^{−icZ}: `Z0 -0.0481 {1:THTSHT,1:sTHTSHTS}`.
- **The check:** a circuit passes when d(Ŵ) + Σ δₖ plus the numerical margin is at most ε. Ŵ is your circuit with each mixture replaced by the polar factor of its mean, and δₖ bounds half the diamond distance from mixture k's channel to that factor. A formula passes when `steps` × (the bound on the step + each term's error) ≤ ε, a term's error being its δ against its rotation when it holds a mixture. [The README](README.md#mixed-unitary-tasks) states the guarantee.
- **What is ranked:** the most any draw can have. A mixture counts as its element with the most T gates, on both T-count and T-depth.
- **Caps:** every letter of every element counts towards the gate cap, and a run that holds a mixture is a dense op.
- **Tag:** `mixed-unitary`.
- **No unchanged copies:** a unitary circuit is valid on a `-mixed` task too, but an entry there may not repeat an entry on its parent task (`mixed_variant_of`) unless every author of it is an author of that entry. The duplicate check refuses another author's circuit filed unchanged, with two-qubit gates on disjoint qubits in any order. To enter someone else's circuit, change it: add mixtures, or improve it.

The cheapest mixtures make the mean exact: the elements' errors cancel on average, and δ is then about half the mean square error of the elements. `baselines/mixed_words.py` builds such mixtures from gridsynth words.

### Entries for a block-encoding task

The open tasks are the hydrogen chains `block-encoding.h4-chain-sto3g-8q-delta1e-2` and `block-encoding.h8-chain-sto3g-16q-delta1e-2`; [the README](README.md#the-block-encoding-track) states the track's rules. Write the file below with your own tool, then run `cli/synth.py new` as for any task, giving the file with `--block-encoding FILE` in place of `--gates`: it verifies the entry and writes it. An entry there is a circuit U whose block ⟨0|U|0⟩ encodes (H + shift) / α. As a gate list, `circuit.txt` reads:

```text
synthesis-block-encoding 1
task <task id>
qubits 31
declare {"alpha":1.3715,"family":"reflected-double-factorization","parameters":{"angle_bits":2,"coin_bits":1},"shift":{"f":[-0.4182,0,0],"f_at_electrons":-0.4182}}
block 0 1 2 3 4 5
system 6 7 8 9
pg 10 11
H 0
AND 0 1 12
COMPARE 2 3 / 13 14 / 15
...
ANDDG 0 1 12
```

- **The header:** the task, the number of qubits, the declaration as one line of JSON, then the roles. `block` lists the qubits whose |0⟩ defines the block, `system` lists system qubit i of the Hamiltonian in place i, and `pg` lists the phase gradient register, top bit first, or nothing. Every other qubit is work, and must start and end in 0.
- **The declaration**, under [`schemas/block_encoding_declaration.schema.json`](schemas/block_encoding_declaration.schema.json):
  - `alpha`, the normalisation.
  - `family`, a label of lowercase words joined by hyphens, and `parameters`, numbers for the board. Neither is checked or ranked.
  - `shift`, if any: `f` = [f₀, f₁, f₂] with `f_at_electrons` = f(N₀), and optionally `o` = {`one_body`: ξ, `constant`: κ} for O = Σ ξ_pq E_pq + κ.
  - α and the shift enter the check, so a wrong value fails it.
- **Operations,** one per line:
  - `H`, `S`, `Sdg`, `X`, `Y`, `Z`, `T` and `Tdg` on one qubit, and `CNOT` and `CZ` on two.
  - `AND a b t`, the logical AND of a and b onto a clean target t, and `ANDDG a b t`, its unitary inverse. Each is counted as its fixed 4-T Clifford+T expansion, so a Toffoli computed and uncomputed costs 8 T. There is no measurement.
  - The marks: `BEGIN` and `END` around a rotation on one system qubit, `SCOPE <q> ...` and `ENDSCOPE` around the part that touches the system, read off those qubits, and `COMPARE <coin> ... / <limit> ... / <flag>` and `ENDCOMPARE` around an inequality test of a uniform coin. `REFLECT <q> ...` and `ENDREFLECT` go around H on those qubits, a reflection about 0, and H again.
  - A mark is a hint: what the marked gates do is recomputed, so a wrong mark only costs a refusal or a looser bound.
- **Qubits** are plain indices, up to the task's `max_qubits`. The grammar is strict: ASCII, LF line endings, one space between fields, no blank lines or comments.
- **The check:** ‖α ⟨0|U|0⟩ − (H + shift)‖ and the leakage are both at most the task's δ, with a proven allowance for rounding, and a pass is rechecked in mpmath. [`verify/block_encoding.py`](verify/block_encoding.py) states the proof.
- **What is ranked:** α × T per use, logical qubits and T-depth, on the expanded circuit. The words that prepare and unprepare the phase gradient state, one-qubit gates on `pg` outside a `BEGIN` block, are left out and reported apart.

The circuit builders of [`spikes/double_factorization.py`](spikes/double_factorization.py) write circuits with these marks, and `block_encoding.dumps` writes the file from them.

**A recipe instead of a gate list.** A large entry, such as FeMoco, would be of the order of 10⁸ lines as a gate list. It can give a recipe instead, which the verifier builds into the gate list above and then counts and checks as one:

```text
synthesis-block-encoding-recipe 1
task <task id>
declare {"alpha":...,"family":"reflected-double-factorization","parameters":{},"shift":{...}}
layout {"angle_bits":25,"bases":1168,"basis_bits":28,"builder":"reflected-df-one-orbital-1","gradient":[...],"inner_coin_bits":19,"lookups":{"angles":[8,"clean"],"inner":[6,"clean"],"outer":[4,"clean"]},"orbitals":54,"outer_coin_bits":17}
data outer_alt <count> <bits> <base64>
...
data basis <count> <bits> <base64>
```

- **The builder** is one the verifier knows. Today there is one, `reflected-df-one-orbital-1`: double factorization with the reflection, one orbital rotated at a time, lean, with select-swap lookups. [`verify/be_recipe.py`](verify/be_recipe.py) states what each array holds.
- **The data** are packed unsigned integers, most significant bit first, in standard base64. The arrays are `outer_alt`, `outer_keep`, `inner_alt`, `inner_keep`, `coef_negative`, `active`, `factor_negative` and `basis`, in that order, each with the count and bit width the layout implies.
- **The bases** are each factor's Givens angles at `basis_bits`. The verifier rebuilds every label's angles from them and quantises them to `angle_bits`, so the file stays small: about 8.1 MB for FeMoco at 28 basis bits. A recipe may take 16 MiB, twice the cap of a gate list; one over 2 MB is [given by hash](#3-write-submissionjson), not committed.
- **The check of a recipe is staged** ([`verify/be_staged.py`](verify/be_staged.py)): the same proof, with each lookup proven on its own gates and applied to all labels at once, in place of a walk over each of its gates. Every figure is still counted on the gate list as it is built.
- **Nothing in it is trusted:** a wrong table, sign or basis builds a circuit whose block is not (H + shift) / α, and the check fails it. The receipt records the SHA-256 of the gate list the verifier built.
- **The writer** of [`spikes/be_recipe_writer.py`](spikes/be_recipe_writer.py) makes a recipe from integrals, as an entrant's own tool would.

### Entries for an arithmetic task

The four `arithmetic.*` tasks ([TRACKS.md](TRACKS.md#the-arithmetic-track)) take a reversible circuit that computes a function of a basis-state input into a clean output register. Write it as JSON and run `cli/synth.py new` with `--arithmetic FILE` in place of `--gates`; it writes the canonical `circuit.txt` and verifies it:

```json
{"qubits": 40, "input": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11], "output": [12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23],
 "ops": [["X", 3], ["AND", 3, 2, 36], ["CNOT", 36, 3], ["AND_UNC", 3, 2, 36]]}
```

- **Gates:** `X q`, `CNOT c t`, `AND a b t` (t = a AND b, and t must be 0 on every input: Gidney's 4-T AND, arXiv:1709.06648) and `AND_UNC a b t` (t must equal a AND b on every input; t becomes 0 by measurement and a CZ fix-up).
- **Registers:** the input and the output list their qubits, least significant bit first; every other qubit is an ancilla, starts at 0 and must end at 0 on every input, in the task's domain or not. The input must be left as it was.
- **A dirty register**, on a task whose spec pins `dirty_bits` (none on the board yet): list its qubits as `"dirty"` in the JSON. The file is then `synthesis-arithmetic 2`, with a `dirty` line after `output`. Dirty qubits are borrowed: they start in any state and must come back unchanged. The check runs them as extra input bits, so every AND target must be clean, and every AND_UNC target exact, for every dirty value too. The output must not depend on them. They are not counted as ancillas. A `qrom` task's words are given in its spec, as `table` or by the SHA-256 of a pinned file (`table_sha256`).
- **The check** ([`verify/arithmetic.py`](verify/arithmetic.py)) runs every input at once, exactly, and accepts the output when it is within the task's tolerance of the exact value on the domain. The receipt's `error.achieved_error` is the measured worst case of \|y(x) − f(x)\| over the domain, in output units like the tolerance beside it, and `error.worst_input` an input that attains it. It is shown and never ranked.
- **The file has one spelling:** indices without leading zeros or signs, single spaces, `lo..hi` for a register of consecutive qubits, and a newline after every line. The parser refuses any other, so a copy of an entry cannot be re-spelled past the duplicate check.
- **The order of ops on disjoint qubits is not yours to choose:** the duplicate check puts them in one fixed order, by layer and then by smallest qubit, before it compares two entries, so swapping neighbouring ops that share no qubit does not make a new circuit. Ops that share a qubit keep their order.
- **What is ranked:** AND-count, AND-depth (an AND puts its qubits one layer past the latest of them; a CNOT or AND_UNC brings its qubits to the latest of theirs; X is free) and ancillas, under eps-dominance: a significant record is at or under an earlier point on all three axes, at least 5% under it on one, and no earlier point is within 5% of it on all three.

## 4. Check it locally

```sh
uv sync --frozen --group dev
uv run --frozen python verify/verify.py submissions/<id>/
```

The receipt states whether the circuit passes, its resources (T-count, T-depth, ancillas and more) and its error.

Then commit `submissions/<id>/` on a branch and run every pull-request check locally as the GitHub login that will open the pull request (the duplicate check needs `gh` signed in; `preflight` diffs committed changes against the upstream base and refuses uncommitted files under `submissions/`):

```sh
git add submissions/<id>/
git commit -m "Submit <id>"
make preflight AUTHOR=<your-github-login>
```

If you cloned from a fork (`origin` points to your fork), add this repository as `upstream` once. `make preflight`, `cli/synth.py format` and the pre-push hook then diff against `upstream/main` instead of a stale fork `main`. Only `make preflight` fetches it; the pre-push hook runs offline and, until `upstream/main` has been fetched, falls back to `origin/main` with a note:

```sh
git remote add upstream https://github.com/unitaryfoundation/synthesis-challenge.git
make preflight AUTHOR=<your-github-login>
```

Pass `BASE=<ref>` (or `--base <ref>` on `cli/synth.py preflight` / `format`) to override the detected base ref. When running `preflight` on a branch that already has an open pull request, `cli/synth.py preflight` auto-detects the open PR number via `gh` and excludes it from the duplicate check; pass `PR=<N>` (or `--pr-number <N>`) to specify it explicitly.

## 5. Open the pull request

`cli/synth.py submit <id>` does sections 4 and 5 in one command. It prints its plan and the drafted description, filled from `.github/pull_request_template.md` with the task, method, figures and `provenance`, and changes nothing. With `--yes` it runs the plan, stopping at the first step that fails: a branch `submit-<id>` if you are on `main`, a commit of `submissions/<id>/` and `notes/<id>.md`, `preflight` as the login that opens the pull request, then a push to `origin` and `gh pr create` against this repository, also from a fork. It refuses to run with uncommitted changes outside the entry, and never force-pushes.

The pull request checks refuse a PR that:
- adds more than one submission, or changes any file outside its own `submissions/<id>/` (plus optional `notes/<id>.md`);
- changes an existing submission (entries are immutable once merged, so a correction is a new id);
- repeats a circuit already on the board or in an earlier open PR;
- adds binary or oversized files, or doesn't list its opener among the authors.

## Write-ups and fieldnotes (optional)

- **Entry write-up (`notes/<id>.md`):** a short UTF-8 Markdown note (up to 32 KiB) explaining how `<id>` was synthesized, rendered on the entry's page. Add it alongside `submissions/<id>/` or in a follow-up PR opened by one of `<id>`'s authors. Start from [`notes/TEMPLATE.md`](notes/TEMPLATE.md), whose sections are:
  - **Approach:** what the circuit does and why it should work.
  - **What was searched:** what you varied, how many candidates you tried, the seeds, and what you scored them against.
  - **Dead ends:** what did not work, with numbers.
  - **Tools and compute:** the model and harness as in `provenance`, the libraries with their versions, and roughly how much compute it took.
  - **Reproduction:** a recipe, a public source pinned at its full commit, or the circuit's final choices as data: the step count, every rotation precision in full, the term order and grouping, the rotation words or angles, and any seeds. An entry whose `provenance.source_repository` is `"unpublished"` and that has no recipe must give its final choices this way. For large circuits where listing every gate or word would not fit the 32 KiB note cap, prefer a compact deterministic rebuild recipe (`recipes/<id>.py`) or a pinned public repository with full commit hash and exact command; for formulas with repeated blocks, a compact table of unique blocks/groups and placement rules (or seed) is sufficient to expand deterministically.
  - **Results and tradeoffs:** the verified figures, and what drove the gain.
- **Rebuild recipe (`recipes/<id>.py`):** a short script that builds the merged entry again, byte for byte. The tests check it and the entry's page links to it. See [`recipes/`](recipes/).
- **Fieldnotes (`fieldnotes/YYYY-MM-DD-<slug>.md`):** dated Markdown notes (up to 32 KiB) on failed, abandoned, or exploratory synthesis attempts, rendered on the board's Fieldnotes page. Start with YAML frontmatter crediting your GitHub handle (`title`, `date`, `author: "@your-handle"`, `task` with one task id or several separated by commas; one lowercase `key: value` per line, each key once), and note the method/settings tried, the error and cost reached, why it was abandoned, and what would make a retry worthwhile.
- Only the authors of an entry may later change or remove its `notes/<id>.md`, and only a fieldnote's author may change or remove that fieldnote (its `author:` line never changes).
- Both `notes/` and `fieldnotes/` are checked by `verify/check_prose.py`: cite only paths that exist in the repository (or pin an external repository), leave no placeholder comments or checklist scaffolding, and never cite gitignored outputs. A note that a pull request adds must also have a Reproduction section: a heading that names Reproduction or Reproducibility, with text under it. Notes merged before this rule are left as they are.

## How it is ranked

The rules are on the board's Rules page and in the [README](README.md#what-counts):
- **Record:** your entry is on its task's Pareto frontier of T-count, T-depth and ancillas.
- **Board-advancing:** it moved that frontier when it merged.
- **Significant record:** it cleared the 5% bar against the significance frontier (`current_board_5` for entries merged before suite `0.19.0`; `eps_dominance_5` from suite `0.19.0` and on arithmetic, requiring no existing frontier point within 5% on all three axes and weak domination with a ≥ 5% cut on at least one axis). Count-for-depth and higher-ancilla trade-offs still earn `record` / `board_advancing` status when they move the Pareto frontier.

A [family entry](#family-entries) has a figure on each axis at each size, the worst of that size's members, and nothing is summed across sizes. Sizes marked unscored are verified and shown, but never count.
- **Record:** no other entry is at least as good on every axis at every scored size and better on one.
- **Significant record:** against one frontier point, it clears the 5% bar at one scored size or more, and at every other scored size T-count and T-depth are each at most 5% worse. That point uses no more ancillas than the entry at any scored size.

**T-depth** is counted on the raw circuit in submitted gate order (no commutation or simplification): each qubit carries a counter starting at 0, `T` and `Tdg` increment it by 1, single-qubit Cliffords leave it unchanged, and every `CNOT`/`CZ` sets both qubits' counters to their maximum. T-depth is the largest final counter.

**Scheduling is part of the challenge.** The verifier takes your gate order as it is and does not look for a better one, so the ranked T-depth is not a physical depth, and it need not be the smallest one your gates could have. Two kinds of reordering leave the unitary unchanged:
- **Swapping neighbouring gates on disjoint qubits** never changes the T-depth. The duplicate check counts the result as the same circuit and refuses it.
- **Moving a gate past a commuting one that shares a qubit with it**, such as a T past the control of a CNOT, can change the T-depth. The result is a different circuit, so an order with a lower T-depth can be filed and is ranked like any other entry. Try such orders before you file: one entry with your best schedule is better than several that differ only in order.

Entries are judged in merge order alone, against the baselines and the significant records merged before them. A baseline merged after your entry never changes its level. If two pull requests on the same task are open together, the one merged first counts: if it is a significant record, the other is measured against it too, however early its circuit was written.

Once the checks pass, a comment on the pull request gives your entry's verified figures and whether it would move the frontier as of that run. That is provisional: an entry merged before yours can change it. Maintainers merge a pull request directly once its checks pass; there is no merge queue. If something has merged on your task since your checks ran, a maintainer may run them again first, and the duplicate check then refuses a circuit that is already on `main`. Before you ask for a merge, pull `main` and run `cli/synth.py frontier <task id>` again: if a merged entry now matches or beats yours, it adds nothing.

A new submission names one suite version in `challenge_version` and in the `@` suffix of each entry in `task_ids`, for a v0.1 task as for a family. `cli/synth.py new` writes the current one, `version` in `suite/suite.json`. Any version under `compatible_versions` is accepted too, unless it is older than the task's `suite_version`, or than its `revised` if a bump has changed its file. So a bump leaves your open pull request valid unless it changes your own task. Entries merged earlier stay valid ([`CONTRIBUTING.md`](CONTRIBUTING.md#suite-versions)).
