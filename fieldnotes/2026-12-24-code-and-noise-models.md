---
title: "Should the board test the code and the noise model, not only the circuit?"
date: 2026-12-24
author: "@MathysRennela"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
task: "lattice-evolution.hubbard-2x2-8q-uncontrolled-t0.26-eps1e-3, lattice-evolution.hubbard-1x4-8q-controlled-t0.28-eps1e-3, molecular-evolution.n2-stretched-10q-uncontrolled-t0.64-eps1e-3"
---

## Question and sources

Today an entry is a static circuit, or for the two 100-qubit tasks a product formula. The trusted verifier on `main` checks it exactly or by a proven bound, and ranks it on T-count, T-depth and ancillas. Nothing self-reported is ranked. This note asks whether the board would be better if it also tested:

- **the code** that produced a circuit, run by CI on instances it has not seen, with its compile time measured;
- **a fault-tolerance model**: physical cost under a surface code with magic-state factories, a lattice-surgery layout, or logical error under noise.

Read on 2026-12-24 at `origin/main` 9db3f96:

- `README.md` ("Scope"), `TRACKS.md`, `SUBMIT.md`, `CONTRIBUTING.md` ("Trusted paths"), `AGENTS.md`, `recipes/README.md`, `.github/workflows/pr-checks.yml`, `count_resources` and `pauli_layers` in `verify/verify.py`.
- `fieldnotes/2026-12-24-lessons-from-ecdsa-fail.md`, the sibling note on ECDSA.fail. This note only cross-references it.
- The Microsoft resource estimator, Python package `qdk` 1.35.0 from PyPI (installed as a wheel in a throwaway environment, telemetry off with `QDK_PYTHON_TELEMETRY=none`). Its model is that of Beverland et al., arXiv:2211.07629.
- Precedents, checked on the web: Benchpress (arXiv:2409.08844), MQT Bench (arXiv:2204.13719), QASMBench (arXiv:2005.13018), the Lattice Surgery Compiler (arXiv:2302.02459, https://github.com/latticesurgery-com), the SAT Competition rules (https://satcompetition.github.io/2026/rules.html, https://satcompetition.github.io/2024/tracks.html) and GitHub's page on `pull_request_target` (https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target).

The figures below come from one short script: the verifier's own `count_resources` on the committed circuits, and the estimator on their counts. It ran in about a second.

## What the board already does

- **Code already runs in CI.** The `tests` job in `.github/workflows/pr-checks.yml` runs the pull request's own tests on its own tree, read-only and without secrets. `tests/test_recipes.py` rebuilds every recipe there. The `checks` job runs only `main`'s code against the submitted tree, so a pull request cannot change a check before it judges it. A result from `tests` can block a merge, but it cannot be trusted as a ranked figure, because the pull request wrote the code that produced it.
- **Recipes exist but prove little about method.** `recipes/README.md` asks for the final circuit, "not the search that found it", with the search's result written down as data, down to the word chosen for each rotation. A recipe that holds every word is close to a copy of the circuit. Two recipes exist today. A sibling session is backfilling more (issue 239).
- **Generality is partly tested already.** The Heisenberg family has three pinned random fields at each scored size, and an entry's figure at a size is the worst of its members (`TRACKS.md`). The fields are public, so each member's circuit can still be tuned on its own.
- **`training_regime` is self-reported.** Of the 45 entries that are not baselines, 19 declare `general` and 26 `instance_specific`. Every entry on the Hubbard 2×2 and 1×4 frontiers is `instance_specific`.
- **Fault-tolerance figures are already reported, unranked.** Receipts give Toffoli-equivalents (T-count / 4), a logical space-time volume (total qubits × T-count / 4), two-qubit count and depth, and Pauli layers, the layers of commuting π/8 rotations left after pulling every Clifford to the end (arXiv:1808.02892).

## Testing the code

### Running untrusted code in CI

The safe pattern is the one the board already uses, split one step further:

- **One job runs the generator.** It is triggered by `pull_request` (never `pull_request_target`, which gets the base repository's token and secrets; GitHub's page says the common way it breaks is checking out the pull request's head and running it). It has a read-only token, no secrets, and nothing it writes is trusted. On a GitHub-hosted runner the job gets a fresh virtual machine, so the risk inside it is limited to that job. Network access is on by default; turning it off needs a container run with no network, or a sandbox such as the bubblewrap setup ECDSA.fail uses (see the sibling note).
- **The generator must not see the answer.** Its sandbox has to omit `submissions/`. Otherwise "rebuilds the circuit" can mean "reads `circuit.txt` and prints it".
- **Its output is data.** The job uploads the generated circuit text. The trusted job parses it with the strict parser it already has and verifies it like any entry. It never runs anything from the generator job.
- **This adds a workflow and changes `verify/`,** both trusted paths: a code owner's review and a re-pinned `verify/validator_manifest.json`.

So running a generator is feasible without new trust. What it proves depends on the inputs: on the pinned instance it proves nothing a recipe does not already prove; on unseen instances it measures something new.

### Held-out instances

- **Secrecy is not available in practice.** Fork pull requests get no secrets, CI logs are public, and a circuit for an instance reveals that instance, since its rotation angles follow from the coefficients. A secret instance is burned the first time it is used.
- **Single-use fresh instances do the same job without secrets.** The family's distribution is written down as data (for the Heisenberg family: couplings 1, fields uniform in [−1, 1]). Instances are drawn from a seed fixed after the generator is frozen and outside the submitter's control, for example the SHA of a later maintainer commit on `main`. The seed must not be a hash of the submission itself. The sibling note shows ECDSA.fail's leading code grinding exactly such a hash.
- **It fits the verifier.** At 12 qubits or fewer the verifier computes the exact error of any instance, so fresh fields can be checked as the pinned ones are. Only the Heisenberg family has a natural distribution. The molecules and the Hubbard tasks have none: a held-out molecule is a new task, chosen by a person.
- **It measures something other than `training_regime`.** A generator that runs an instance-specific search at run time, inside the time limit, passes on fresh instances. Under today's rule its entries are `instance_specific`. A held-out check separates "automated" from "tuned by hand", not "general" from "tuned". That is arguably the more useful line, but it is a different one, and the rules would have to say which they mean.

### Reproducibility

- **Pin everything the run reads.** `recipes/README.md` already limits recipes to the repository's `dev` dependency group, pinned by `uv.lock`, with no network and about a minute of run time.
- **Byte-for-byte rebuilds are fragile across dependency updates.** `recipes/README.md` warns that gridsynth's output changes in discrete jumps with its precision setting. So a dependency update could, in our reading, break an old entry's rebuild. The entry stays valid, because the circuit is what is verified, but a "rebuilds" label would have to name the lock it rebuilt under.
- **Immutability is not at stake.** The circuit stays the ranked artifact. A generator check is a label next to it. When the verifier or the environment is re-pinned, a generator check against old entries would have to be rerun, much as the `sweep` jobs rerun the verifier on every entry today.

### Compile time

Do not rank it. GitHub-hosted runners do not guarantee one CPU model, and the jobs share the machine with the rest of the suite. Benchpress measures compile time, but on a fixed machine run by its authors, outside any pull request. Here a time limit works as a rule ("finishes in 10 minutes on the standard runner"), not as a figure. Compile time also matters little for this board's question: a circuit is compiled once and run many times.

## Fault-tolerance figures

### Prototype: the estimator on three frontiers

The estimator takes logical counts, `LogicalCounts({"numQubits": Q, "tCount": T})`, and returns physical qubits and runtime under a stated qubit model, with error budget 10⁻³. Its input has no T-depth field. Its default layout (parallel synthesis, sequential Pauli computation) runs one T gate per logical cycle, so the runtime is T-count × the logical cycle time: in every run the reported logical depth equalled the T-count.

Results for `qubit_gate_ns_e3` (gate-based, nanosecond gates, 10⁻³ error) and `qubit_gate_ns_e4` (10⁻⁴), with Q = target qubits + ancillas:

- **Hubbard 2×2** (frontier of two):
  - `hubbard-2x2-8q-ffft-hamming-weight`, Q = 10, T = 1,144, T-depth 313: ns_e3 116,620 physical qubits, 5.95 ms; ns_e4 12,940 qubits, 3.20 ms.
  - `hubbard-2x2-8q-ffft-splitting-word-choice`, Q = 8, T = 1,568, T-depth 314: ns_e3 124,610 qubits, 8.15 ms; ns_e4 12,450 qubits, 4.39 ms.
  - Under ns_e3 the first is better on both qubits and runtime, so the frontier becomes one entry. Under ns_e4 the second keeps 490 fewer qubits, so both stay.
- **Hubbard 1×4, controlled** (frontier of two):
  - `hubbard-1x4-8q-dst-hamming-weight`, Q = 10, T = 2,324: ns_e3 199,420 qubits, 12.1 ms; ns_e4 12,940 qubits, 6.51 ms.
  - `hubbard-1x4-8q-dst-splitting-mitm`, Q = 9, T = 2,520: ns_e3 198,744 qubits, 13.1 ms; ns_e4 30,184 qubits, 7.06 ms.
  - The receipt's logical space-time volume ranks these the other way round: 5,810 for the first, 5,670 for the second. On physical qubits × runtime the first wins under all four models tried.
- **Stretched N₂** (frontier of four baselines):
  - `-layered-pairs-1-ancilla` (T = 35,264, T-depth 9,630) and `-layered-pairs` (T = 35,264, T-depth 10,516) get the same runtime, 212 ms under ns_e3; the ancilla costs 1,350 more physical qubits.
  - `-layered-1-ancilla` (T = 58,936, T-depth 7,892) and `-layered` (T = 58,936, T-depth 8,448) also tie, at 401 ms.
  - The two entries with an ancilla, which exist only to cut T-depth, drop off. Two remain on physical qubits against runtime, and one on their product.

Two further qubit models, `qubit_gate_us_e3` and `qubit_maj_ns_e4` with the Floquet code, gave the same order on the product in all three tasks.

### What the prototype shows

- **A ranked figure from this tool would change today's frontiers.** T-depth stops counting, and entries that spend ancillas to cut T-depth fall off. Of the eight entries above, three or four leave their frontier, depending on the model. The ranking becomes, in effect, T-count first and qubits second.
- **The figure has cliffs.** Under ns_e4 with 10 logical qubits, a T-count of 2,347 needs 12,940 physical qubits and 2,348 needs 30,380, because the factory count jumps from 10 to 14. Above it, the count moves between 13 and 14 factories, and the physical qubits between 28,224 and 30,184, with no steady trend. The 1×4 pair sits on either side of this cliff, which is why its physical qubits differ by 2.3×. A figure in which one T gate can more than double the cost rewards tuning to the model, not better circuits.
- **Factories dominate at this size.** For the Hubbard 2×2 entry with 10 qubits, the layout's 30 logical qubits take 10,140 of 116,620 physical qubits under ns_e3 (9%) and 2,940 of 12,940 under ns_e4 (23%); the factories take the rest. Ancillas, the board's third axis, barely register, and the estimate mostly measures T-count through the factory model.
- **It is deterministic and fast.** Repeated calls gave identical numbers, and all estimates took under a second. Speed and determinism are not the obstacle.

### Assumptions that would freeze into the rules

- **The layout.** Sequential Pauli computation makes T-depth irrelevant. A time-optimal layout with enough factories would make runtime follow Pauli layers instead. Which of the board's two time axes "matters" is decided by this choice, not by physics.
- **The qubit and code parameters** (error rate, gate and measurement times, the code, the factory designs). These set the code distance and the cliffs above.
- **The error budget split.** The board already spends ε = 10⁻³ on synthesis error. A full model would have to split one budget between synthesis, logical errors and T states.
- **Measurement and feed-forward.** The estimator's layout assumes measurement-based computation, which the board's gate set leaves out (`README.md`, "Scope").
- **The tool's version.** Its models can change between releases. Pinning it adds a compiled package from outside the repository to `uv.lock`, a trusted file.

Each assumption becomes part of every task's rules. A change to any one re-ranks every entry, and frozen tasks cannot be edited.

### Logical error under a noise model

- **Simulating noise adds nothing at first order.** Under stochastic Pauli noise of rate p_g per gate type, the logical failure probability is Σ p_g n_g to first order: a weighted gate count. The receipt already has the counts. A simulation would only add higher-order terms, which matter when the total is large, that is, for circuits that fail anyway.
- **A weighted count is a frozen assumption.** The weights of T against Cliffords (and of CNOT against single-qubit Cliffords) decide the ranking. Two-qubit count and depth are already in the receipt, unranked.
- **Robustness to rotation-synthesis error is already measured exactly.** The verifier computes the full unitary error of the whole circuit against ε, which is stronger than any noisy model of the same rotations.
- **Cost.** A density-matrix simulation at 12 qubits holds 4¹² complex numbers, and the larger circuits have tens of thousands of gates. That is too slow for the verifier's time budget, and buys nothing over the count.

### Lattice-surgery layouts

The Lattice Surgery Compiler (arXiv:2302.02459) compiles Clifford+T circuits into lattice-surgery instructions and has a resource estimator. A layout figure would measure that compiler's routing heuristic as much as the submission. At 8 to 12 logical qubits the layout question is small, and it adds a C++ build to the trusted environment. It is research for a fieldnote, not a ranked figure.

## Precedents

- **Benchpress** (arXiv:2409.08844) benchmarks quantum SDKs: the code is what is tested, on circuits its authors fix, timed on hardware its authors chose, outside any contributor's pull request.
- **MQT Bench** (arXiv:2204.13719) offers each benchmark at four abstraction levels, from algorithm to device-mapped circuit. The hardware model is its own level, not folded into one score.
- **QASMBench** (arXiv:2005.13018) is a low-level OpenQASM suite for NISQ evaluation and simulation. Like MQT Bench, it fixes the circuits; the tools are what is compared.
- **The SAT Competition** is the closest precedent for running submitted code on unseen instances. Submitted solvers must have their source code available for research use (2026 rules). The organisers build and run them on their own cluster, on benchmarks they choose, under a time limit; 2024 ranked by PAR-2 (runtime, plus twice the timeout for unsolved instances). It is a yearly event on organiser hardware, not a continuous check in a pull request.
- **ECDSA.fail** runs the contestant's generator in a sandbox in CI and scores its output with a separate trusted binary. Its sampled check takes its inputs from a hash of the submission, which the leading code grinds. See `fieldnotes/2026-12-24-lessons-from-ecdsa-fail.md`.
- **The estimator's own paper** (arXiv:2211.07629) presents its estimates as a way to compare architectures and design choices, not as a contest metric.

None of these ranks a contest entry on a physical fault-tolerance figure. Where code is run, it is run on hardware and instances the organisers control, or in a sandbox whose output is checked by separate trusted code.

## Recommendations, ranked

### 1. Rank nothing new; explain the axes in fault-tolerance terms

- **What changes:** one paragraph in `README.md` ("Scope") or `FAQ.md`. T-count sets factory count and, under a sequential layout, runtime. T-depth and Pauli layers set runtime when factories are plentiful. Ancillas are data qubits, small next to factories at this size. The paragraph cites this note's numbers, including the cliff.
- **Trust and security:** none; no code.
- **Cost:** an hour. `README.md` and `FAQ.md` are not trusted paths.
- **Frozen tasks and entries:** unchanged.
- **Gaming:** none.
- **Why first:** the board's three axes already span the two common layouts, and the prototype shows that picking one model would collapse them into a ranking that rewards sitting below a factory cliff. With one outside circuit contributor so far (sibling note), a new axis would also split a thin field.

### 2. An opt-in, unranked held-out check for families

- **What is checked:** a generator, in the form of a recipe whose `build` takes the task, is run on fresh members drawn from the family's written-down distribution with a seed fixed after merge. The trusted verifier checks every output. The board shows "passes on k of k fresh instances" and the worst figures, next to the ranked ones.
- **Trust and security:** the generator runs in a `pull_request` or scheduled job with no secrets, no write token, no network and no `submissions/` directory. The trusted job only parses and verifies its output.
- **Cost:** medium. A new workflow, distribution data in `suite/`, a seed rule and a verifier entry point: changes to `.github/`, `suite/` and `verify/`, all trusted, with a re-pin. CI time grows with the number of fresh instances; three fresh members per scored size is the work of verifying one Heisenberg family entry today, which already has three fields per size. Only the Heisenberg family has a distribution today.
- **Frozen tasks and entries:** unchanged. Old entries without a generator show nothing.
- **Gaming:** a seed taken from the submission can be ground, so it must come from a later commit the submitter does not control. A generator can hard-code a fallback circuit for the pinned members and fail on fresh ones; that shows as a failure, which is the point. A run-time search passes, so the label must be named for what it measures ("automated"), not called "general".
- **When to do it:** when a second size family with a real distribution exists, or when entrants ask to show that a method transfers. Not before.

### 3. Keep recipes optional; do not rank on having one

- **What is checked:** as today, a byte-for-byte rebuild in the `tests` job.
- **Why not required:** a recipe may hold every gate word as data, so having one says little about the method, and requiring one adds a barrier for new entrants. The backfill for frontier entries (issue 239) gets most of the value.

### 4. Compile time as a cap inside recommendation 2, never as a figure

A time limit on the standard runner keeps the generator check cheap. Runner hardware varies, so a measured time is noise, not a ranking.

### 5. A fault-tolerance figure only as an unranked export, and only if asked

- **What is checked:** the estimator's physical qubits and runtime for each entry, under one or two named models, computed at site build time from receipt counts and shown as "model-dependent, unranked".
- **Trust and security:** a pinned compiled package in the site build; nothing from a pull request runs.
- **Cost:** adds `qdk` to `uv.lock` and code in `site/`, both trusted. Each estimate takes a fraction of a second.
- **Gaming:** none while unranked, but people will read it as a ranking. The board already shows two unranked space-time figures, and on the Hubbard 1×4 pair they disagree. Adding a third invites tuning to the cliff.
- **Prefer instead:** leave the numbers in this note, recompute them on request, and add the export only if users ask for it.

### 6. Do not rank simulated logical error or a lattice-surgery layout

At first order, simulated logical error is a weighted gate count with frozen weights. Rotation-synthesis robustness is already checked exactly. A layout figure measures a third-party compiler, and is out of proportion at 8 to 12 qubits.

### When doing nothing is the right call

Doing nothing beyond recommendation 1 is right while the tasks stay at ≤ 12 qubits plus two bound-checked 100-qubit tasks, and while entries are few. At this size factories swamp every other cost, so any physical model mostly re-weights T-count. The question is worth reopening when the suite has tasks big enough that data qubits and routing matter, or a track that allows measurement and feed-forward, which the estimator's layouts assume.

## Limits

- The estimates use counts only: T-count and qubit count, no T-depth, rotations or measurements. That is what the estimator's count input accepts, and it is the most favourable case for the tool. A full-program estimate was not tried.
- The estimates use `qdk` 1.35.0 and its built-in models. Another version or tool, for example a time-optimal layout, would order the entries differently; showing that the order depends on the model is the point.
- Three tasks were examined. The two size families, whose frontiers take longer to compute, were not.
- No sandbox was built or tested on a GitHub-hosted runner. The CI design above follows the repository's existing split and GitHub's documented `pull_request` rules.
- The estimator package can send telemetry, which was turned off. It was installed in a scratch environment that has since been deleted.
