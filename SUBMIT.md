# Submitting a circuit

A submission is one pull request that adds one directory, `submissions/<id>/`, holding exactly two files: `circuit.txt` and `submission.json`. CI verifies it with the trusted verifier from `main`. Once it merges, the board rebuilds and ranks it.

New here? [`starter/`](starter/) runs the whole loop on the smoke task, and the [FAQ](FAQ.md) covers common questions. To search for a better circuit, [`research/AUTORESEARCH.md`](research/AUTORESEARCH.md) goes from the frontier to a dry run with a small toolkit.

## What makes a submission interesting

Look at the task's frontier first: `uv run --frozen python cli/synth.py frontier <task id>`, or its page on the board. `cli/synth.py targets <task id>` turns it into numbers to aim for: per ancilla budget, the entries to beat and the T-count and T-depth that clear the 5% bar. `cli/synth.py history <task id>` replays the task's entries in merge order, as the board does: each one's level, training regime and witness.

- **It moves the frontier.** An entry is worth filing when no existing entry matches or beats it on all three of T-count, T-depth and ancillas. A dominated circuit can still be valid, but it adds nothing to the board.
- **It clears the 5% bar.** A significant record cuts T-count or T-depth by at least 5% while the other rises by at most 5%, against one point of the significance frontier that uses no more ancillas. A large gain on one axis bought with more than 5% on the other is a record, not a significant record.
- **It opens an ancilla cell.** Each task shows a frontier per ancilla budget (`ancillas ≤ k`). Matching an entry with fewer ancillas is a record, though never significant on that ground alone.
- **It explains itself.** A `notes/<id>.md` that says what was done and why it works, with code others can run, lets the next person build on it.

Three kinds of entry are welcome even when they lose. Each is verified and listed with its receipt like any entry, and a dominated one is never a frontier point.

- **A public compiler run as it is,** declared `"general"`. The gap to the tuned entries shows what the tuning is worth. File at most one per compiler and task, and name the compiler, its version and its settings in the note. [`spikes/public_compilers.py`](spikes/public_compilers.py) runs three of them.
- **A tool's own published configuration,** declared `"general"`. A tool's developers may file one more configuration per tool, beyond the run as it is: one entry with it on each task. It must meet four conditions:
  - **Published elsewhere:** it is published independently of this board, as a release preset or in a paper, and the note cites it by version.
  - **Every task:** it is filed on every scored task the tool supports, not only on those where it does well.
  - **Chosen blind:** it was chosen without running it on these tasks. Nobody can check this; it rests on the filer's word. A configuration picked by running it on these tasks is `"instance_specific"` under the rule in [section 3](#3-write-submissionjson), and this exception does not cover it.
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
   after I agree.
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
 "challenge_version": "<suite version from suite/suite.json>",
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
  "source_revision": "<its commit>"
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
- `training_regime` is required for a new entry. It says what you chose by looking at this task's own unitary or error, including by running the verifier:
  - `"general"`: nothing, or only the number of steps and one rotation precision shared by the whole circuit. Everything else follows from a rule that applies unchanged to other Hamiltonians. Example: a standard fourth-order Suzuki formula, with the precision loosened until the circuit only just passes.
  - `"instance_specific"`: anything else. Example: a term order found by annealing against the exact Trotter error. Fitted splitting coefficients, separate precisions for different rotations and searched gate words count too.
  - **Trying a few variants of a method** is `"instance_specific"` when the verifier, or this task's own unitary or error, decided which one you kept, however short the list was. Examples: the formula order, the order of the groups, or a threshold picked from a grid of three. It is `"general"` when the choice was fixed in advance, or follows from a rule that looks only at the Hamiltonian's terms, such as "group by Pauli type" or "apply terms below 1% of the largest once".
  - **Reusing another entry's structure.** A choice keeps the regime of how it was made. A grouping, order, weights or words that anyone picked by looking at this task's unitary or error is `"instance_specific"` when reused. A part that follows from a rule on the terms stays `"general"`, wherever you read it. A search on other instances, fixed beforehand, stays `"general"`.
    - `submissions/hubbard-2x2-8q-suzuki4-diagonalised/` takes its three groups from `submissions/hubbard-2x2-8q-term-order-search/`, which found them by annealing against this task's exact error. Its author chose only the formula, the steps and one precision, but the groups make it `"instance_specific"`, as it declares.
    - The even-odd hopping groups of `submissions/baseline-hubbard-chain-suzuki4-even-odd-hopping-parallel/` follow from a rule on the terms (`even-odd-hopping` in `baselines/baselines.py`). Reused on the Hubbard 1x4 task, they stay `"general"`.
  - Merged entries keep what they declared before these rules, so some that would now be `"general"` say `"instance_specific"`, and the reverse may happen.
  - The board shows the value as self-reported, filters on it and exports it in `leaderboard.json`. Below a task's frontier it names the lowest T-count and T-depth among the baselines and the entries that declare `"general"`, as an unranked comparison, unless the frontier holds only those. The value never affects the ranking.
- `provenance` decides how the board marks your entry's source, which never affects its rank. A public web address with a full commit hash is marked `declared-source`, as your claim and not as checked. Without both, the entry is marked `unpublished`. If nothing is public, write `"unpublished"` in both fields. A merged [recipe](recipes/README.md) changes the mark to `recipe`, the only one the tests check. `leaderboard.json` exports the mark as `source_status`.
- `builds_on` is optional: a list of the ids of entries already on the board that yours builds on, such as `"builds_on": ["hubbard-1x4-8q-dst-splitting-mitm"]` for a circuit that starts from that entry's. Your entry page links to each one, and each one's page links back to yours. Name only baselines and entries merged before yours; the board drops any other id. It is a board-only field: the verifier and the pull-request checks do not read it, and the board ignores the whole field, with a warning in its build log, unless it is a non-empty list of entry ids. Nothing checks the claim, and it never affects the ranking. Credit an outside source, such as a paper or another repository, in `method.name` or your write-up instead.
- The method, any self-reported numbers and the provenance are shown on the board as declared by you. Everything ranked is recomputed by the verifier.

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

The tasks checked by a bound, at 36 and 100 qubits, take a product formula instead of a circuit, because their error is certified and never simulated (see the README). The entry still holds `circuit.txt` and `submission.json`, and `circuit.txt` reads:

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

No block-encoding task is open yet; [the README](README.md#the-block-encoding-track) states the track's rules. An entry there is a circuit U whose block ⟨0|U|0⟩ encodes (H + shift) / α. As a gate list, `circuit.txt` reads:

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
- **The bases** are each factor's Givens angles at `basis_bits`. The verifier rebuilds every label's angles from them and quantises them to `angle_bits`, so the file stays small: about 8.1 MB for FeMoco at 28 basis bits, under the 8 MiB cap.
- **Nothing in it is trusted:** a wrong table, sign or basis builds a circuit whose block is not (H + shift) / α, and the check fails it. The receipt records the SHA-256 of the gate list the verifier built.
- **The writer** of [`spikes/be_recipe_writer.py`](spikes/be_recipe_writer.py) makes a recipe from integrals, as an entrant's own tool would.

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

- **Entry write-up (`notes/<id>.md`):** a short UTF-8 Markdown note (up to 32 KiB) explaining how `<id>` was synthesized, rendered on the entry's page. Add it alongside `submissions/<id>/` or in a follow-up PR opened by one of `<id>`'s authors.
- **Rebuild recipe (`recipes/<id>.py`):** a short script that builds the merged entry again, byte for byte. The tests check it and the entry's page links to it. See [`recipes/`](recipes/).
- **Fieldnotes (`fieldnotes/YYYY-MM-DD-<slug>.md`):** dated Markdown notes (up to 32 KiB) on failed, abandoned, or exploratory synthesis attempts, rendered on the board's Fieldnotes page. Start with YAML frontmatter crediting your GitHub handle (`title`, `date`, `author: "@your-handle"`, `task` with one task id or several separated by commas; one lowercase `key: value` per line, each key once), and note the method/settings tried, the error and cost reached, why it was abandoned, and what would make a retry worthwhile.
- Only the authors of an entry may later change or remove its `notes/<id>.md`, and only a fieldnote's author may change or remove that fieldnote (its `author:` line never changes).
- Both `notes/` and `fieldnotes/` are checked by `verify/check_prose.py`: cite only paths that exist in the repository (or pin an external repository), leave no placeholder comments or checklist scaffolding, and never cite gitignored outputs.

## How it is ranked

The rules are on the board's Rules page and in the [README](README.md#what-counts):
- **Record:** your entry is on its task's Pareto frontier of T-count, T-depth and ancillas.
- **Board-advancing:** it moved that frontier when it merged.
- **Significant record:** it cleared the 5% bar against a frontier point that uses no more ancillas than it does.

A [family entry](#family-entries) has a figure on each axis at each size, the worst of that size's members, and nothing is summed across sizes. Sizes marked unscored are verified and shown, but never count.
- **Record:** no other entry is at least as good on every axis at every scored size and better on one.
- **Significant record:** against one frontier point, it clears the 5% bar at one scored size or more, and at every other scored size T-count and T-depth are each at most 5% worse. That point uses no more ancillas than the entry at any scored size.

**T-depth** is counted on the raw circuit in submitted gate order (no commutation or simplification): each qubit carries a counter starting at 0, `T` and `Tdg` increment it by 1, single-qubit Cliffords leave it unchanged, and every `CNOT`/`CZ` sets both qubits' counters to their maximum. T-depth is the largest final counter.

**Scheduling is part of the challenge.** The verifier takes your gate order as it is and does not look for a better one, so the ranked T-depth is not a physical depth, and it need not be the smallest one your gates could have. Two kinds of reordering leave the unitary unchanged:
- **Swapping neighbouring gates on disjoint qubits** never changes the T-depth. The duplicate check counts the result as the same circuit and refuses it.
- **Moving a gate past a commuting one that shares a qubit with it**, such as a T past the control of a CNOT, can change the T-depth. The result is a different circuit, so an order with a lower T-depth can be filed and is ranked like any other entry. Try such orders before you file: one entry with your best schedule is better than several that differ only in order.

Entries are judged in merge order alone, against the baselines and the significant records merged before them. A baseline merged after your entry never changes its level. If two pull requests on the same task are open together, the one merged first counts: if it is a significant record, the other is measured against it too, however early its circuit was written.

Once the checks pass, a comment on the pull request gives your entry's verified figures and whether it would move the frontier as of that run. That is provisional: an entry merged before yours can change it. Maintainers merge a pull request directly once its checks pass; there is no merge queue. If something has merged on your task since your checks ran, a maintainer may run them again first, and the duplicate check then refuses a circuit that is already on `main`. Before you ask for a merge, pull `main` and run `cli/synth.py frontier <task id>` again: if a merged entry now matches or beats yours, it adds nothing.

The suite is at `0.10.0`, so a new submission names `0.10.0` in `challenge_version` and in the `@` suffix of each entry in `task_ids`, for a v0.1 task as for a family. Entries merged earlier, which name `0.9.0`, `0.7.0`, `0.6.0`, `0.5.0`, `0.4.0`, `0.3.0`, `0.2.0`, `0.1.0` or `0.1.0-draft`, stay valid.
