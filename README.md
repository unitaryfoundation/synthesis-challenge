# Synthesis Challenge

[![submissions](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Funitaryfoundation.github.io%2Fsynthesis-challenge%2Fstats.json&query=%24.submissions&label=submissions&color=blue)](https://unitaryfoundation.github.io/synthesis-challenge/) [![tasks](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Funitaryfoundation.github.io%2Fsynthesis-challenge%2Fstats.json&query=%24.tasks&label=tasks&color=blue)](https://unitaryfoundation.github.io/synthesis-challenge/) [![significant records](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Funitaryfoundation.github.io%2Fsynthesis-challenge%2Fstats.json&query=%24.significant_records&label=significant%20records&color=brightgreen)](https://unitaryfoundation.github.io/synthesis-challenge/) [![suite draft](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Funitaryfoundation.github.io%2Fsynthesis-challenge%2Fstats.json&query=%24.draft&label=suite%20draft&color=lightgrey)](https://unitaryfoundation.github.io/synthesis-challenge/)

The badges read the board's published [`stats.json`](https://unitaryfoundation.github.io/synthesis-challenge/stats.json) with shields.io, so they track the live board without a commit.

Find cheaper fault-tolerant circuits for Hamiltonian evolution. A submission is a Clifford+T circuit for e^{−iHt}, or its controlled version, for a pinned Hamiltonian. A static verifier checks it to ε = 10⁻³, and each task ranks circuits on an exact Pareto frontier of T-count, T-depth and ancillas.

## The question to beat

Can a certified circuit for the [Heisenberg ring of 100 spins](https://unitaryfoundation.github.io/synthesis-challenge/tasks/lattice-evolution.heisenberg-ring-100q-t100-eps1e-3.html) take fewer T gates than Childs, Maslov, Nam, Ross and Su could only estimate? The task, `lattice-evolution.heisenberg-ring-100q-t100-eps1e-3`, is the instance they costed ([arXiv:1711.10980](https://arxiv.org/abs/1711.10980), PNAS 2018) at n = 100, t = n and ε = 10⁻³.

- **The figure to beat:** their best product formula takes 970,090,617 T (about 9.7 × 10⁸) by an empirical error estimate, and their fourth-order formula 1,352,640,988 T (about 1.35 × 10⁹).
- **Where the board stands:** as of 2026-12-30, the best entries are [`submissions/ring100-transported-fields/`](submissions/ring100-transported-fields/) at 345,472,996 T (T-depth 7,381,352, 50 ancillas) and [`submissions/ring100-balanced-transport/`](submissions/ring100-balanced-transport/) at 491,093,746 T (T-depth 11,569,052, 0 ancillas), both below the empirical estimates above. The board's home page computes this margin from the entries each time it is built, and `uv run --frozen python cli/synth.py frontier lattice-evolution.heisenberg-ring-100q-t100-eps1e-3` prints the current figures.
- **The caveat:** their empirical counts are not certified. They extrapolate the error seen in simulations of small rings, and they average over random fields, where this task pins one field. An entry here comes with a proven bound on its worst-case error, for that one instance.
- **Not the target:** their proven count for the fourth-order formula, 1,010,829,937,718 T, is already 303 times the baseline's. Most of that gap comes from the tighter bound used here, not from better compilation.

The task's row in [`TRACKS.md`](TRACKS.md) describes it in full. This is a headline, not a ranking: every task keeps its own frontier, and the ring is ranked like any other.

**[The board](https://unitaryfoundation.github.io/synthesis-challenge/)** · **[Submit a circuit](SUBMIT.md)** · **[Guide for AI agents](AGENTS.md)** · [Contributing](CONTRIBUTING.md) · [Tracks](TRACKS.md) · [FAQ](FAQ.md)

This README states the rules; the verifier in `verify/` is their binding implementation. The suite version, `version` in [`suite/suite.json`](suite/suite.json), labels those rules. Adding a task leaves it unchanged. It is bumped only when something existing changes: an existing task's caps, a verdict, the receipt format or the baselines ([`CONTRIBUTING.md`](CONTRIBUTING.md#suite-versions)). A frozen task's Hamiltonian, time and error never change; its caps and certification fields may, with a bump, only while every merged entry keeps its verdict and ranked figures. A new entry may name the current version or an earlier accepted one. The git history of `suite/suite.json` records what each version changed, and the board's [Changes](https://unitaryfoundation.github.io/synthesis-challenge/changes.html) page lists every merge that moved a frontier.

## Start here

| You want to | Read | First command |
| --- | --- | --- |
| Try the whole loop on the smoke task | [`starter/`](starter/) | `uv run --frozen python starter/example_trotter.py` |
| Submit a circuit | [`SUBMIT.md`](SUBMIT.md) | `uv run --frozen python cli/synth.py tasks` |
| Have an AI agent work on a task | [the prompt in `SUBMIT.md`](SUBMIT.md#contribute-with-an-ai-agent), then [`AGENTS.md`](AGENTS.md) | `uv run --frozen python cli/synth.py frontier <task id> --json` |
| Search for a better circuit from tested building blocks | [`research/AUTORESEARCH.md`](research/AUTORESEARCH.md) | `uv run --frozen --group dev python research/example.py <task id>` |
| Learn what has been tried | the board's entry pages, [`notes/`](notes/) and [`fieldnotes/`](fieldnotes/) | `uv run --frozen python cli/synth.py negatives` |
| Find a method nobody has tried on a task | [`research/OPEN_PROBLEMS.md`](research/OPEN_PROBLEMS.md) | `uv run --frozen python research/method_tags.py --task <task id>` |
| Change the verifier, the board or the suite | [`CONTRIBUTING.md`](CONTRIBUTING.md) | `make test` |
| Cite the challenge | [`CITATION.cff`](CITATION.cff) and [Citing](#citing) | |

The commands need [uv](https://docs.astral.sh/uv/) and, once per clone, `uv sync --frozen --group dev`. To install uv on Linux or macOS, run `curl -LsSf https://astral.sh/uv/install.sh | sh`; [its installation page](https://docs.astral.sh/uv/getting-started/installation/) lists the other ways. `make` lists shortcuts for the common commands, such as `make tasks`, `make frontier TASK=<task id>` and `make targets TASK=<task id>`.

## Tasks

Four tracks group the tasks. Tracks are never ranked or summed; each task, and each family, has its own frontier. [`TRACKS.md`](TRACKS.md) says what each one tests.

The single tasks. Those at 36, 96 and 100 qubits are [checked by a bound](#tasks-at-application-size): the Heisenberg and Hubbard chains were added in 0.2.0, the Heisenberg ring and the Ising lattice in 0.4.0, the 10 × 5 Hubbard lattice and the Schwinger model in 0.5.0, the honeycomb Hubbard lattice in 0.6.0, the 6 × 6 Heisenberg lattice in 0.7.0, the mixed-field Ising chain in 0.14.0, and the open kagome Hubbard lattice in 0.18.0. Stretched N₂ was added in 0.3.0, stretched BeH₂ in 0.7.0 and the NMR spins of difluoroheptane in 0.18.0:

| Track | Task | Target qubits | Ancilla cap | t | Role |
| --- | --- | ---: | ---: | ---: | --- |
| `molecular-evolution` | H₂ STO-3G, Jordan–Wigner | 4 | 2 | 1.5 | smoke test, not ranked |
| `molecular-evolution` | linear H₄ chain, STO-3G | 8 | 4 | 0.62 | scored |
| `molecular-evolution` | LiH (2e, 4o), controlled | 8 + 1 | 3 | 0.63 | scored |
| `molecular-evolution` | N₂ stretched to 2.0 Å (6e, 6o), spin parities tapered | 10 | 2 | 0.64 | scored |
| `molecular-evolution` | BeH₂ with both bonds stretched to 2.0 Å (4e, 5o) | 10 | 2 | 0.48 | scored |
| `molecular-evolution` | NMR spins of anti-3,5-difluoroheptane (10 spins) at 1 T | 10 | 0 | 7.3 | scored |
| `molecular-evolution` | sparse SYK model, 20 Majoranas, random-sign couplings | 10 | 0 | 0.4 | scored |
| `lattice-evolution` | Fermi–Hubbard 2×2 (a 4-site ring) | 8 | 4 | 0.26 | scored |
| `lattice-evolution` | Fermi–Hubbard 1×4 chain, controlled | 8 + 1 | 3 | 0.28 | scored |
| `lattice-evolution` | Heisenberg chain with a disordered Z field | 10 | 0 | 0.11 | scored |
| `lattice-evolution` | Heisenberg chain with a disordered Z field, 100 sites | 100 | 50 | 0.4 | scored, by a bound |
| `lattice-evolution` | Fermi–Hubbard chain, 50 sites | 100 | 50 | 0.97 | scored, by a bound |
| `lattice-evolution` | Heisenberg ring with a disordered Z field, 100 sites, as costed by Childs et al. | 100 | 50 | 100 | scored, by a bound |
| `lattice-evolution` | transverse-field Ising model, open 10×10 lattice | 100 | 50 | 0.4 | scored, by a bound |
| `lattice-evolution` | Fermi–Hubbard model, open 10×5 lattice, U = 4 | 100 | 50 | 0.97 | scored, by a bound |
| `lattice-evolution` | Schwinger model, 50 spatial sites, electric interaction truncated (Farrell et al.) | 100 | 50 | 0.38 | scored, by a bound |
| `lattice-evolution` | the same Schwinger model at Farrell et al.'s longest time | 100 | 50 | 14 | scored, by a bound |
| `lattice-evolution` | Fermi–Hubbard model, open honeycomb lattice of 50 sites, U = 4 | 100 | 50 | 0.97 | scored, by a bound |
| `lattice-evolution` | Fermi–Hubbard model, 4×4 kagome lattice of 48 sites with open edges (the MegaQuOp benchmark lattice of Erickson et al., there periodic), U = 4 | 96 | 50 | 12.8 | scored, by a bound |
| `lattice-evolution` | Heisenberg model with a disordered Z field, open 6×6 lattice | 36 | 0 | 0.4 | scored, by a bound |

The time of each v0.1 task, and of stretched N₂ and BeH₂, is t = π / (λ_max − λ_min) of its Hamiltonian, rounded to two significant figures, so its eigenphases span half the unit circle. With ε = 10⁻³, ε/t is about 1.6 mHa on H₄, LiH and N₂, which is chemical accuracy, and about 2.1 mHa on BeH₂. Every v0.1 task except LiH needs several Trotter steps; the LiH (2e, 4o) Hamiltonian is close to diagonal, so its grouped baselines pass in one step.

Three open size families, two added in 0.2.0 and one in 0.10.0. An entry holds one circuit for every member and is ranked on its figures at each scored size:

| Track | Family id | Sizes (qubits) | Scored sizes | Ancilla cap | t | Role |
| --- | --- | --- | --- | ---: | ---: | --- |
| `lattice-evolution` | `lattice-evolution.heisenberg-chain-t0.4-eps1e-3` | 4, 6, 8, 10 | 8, 10 (three fields each) | 2 | 0.4 | scored |
| `lattice-evolution` | `lattice-evolution.hubbard-chain-t0.97-eps1e-3` | 4, 6, 8, 10 | 8, 10 | 2 | 0.97 | scored |
| `lattice-evolution` | `lattice-evolution.hubbard-chain-couplings-t0.97-eps1e-3` | 4, 6, 8, 10 | 8, 10 (U = 2, 4 and 6 each) | 2 (1 at 10 qubits) | 0.97 | scored |

All members of a family share its time t, which does not follow the rule above. The Hubbard chain at three couplings uses the time of the Hubbard chain. The 100-qubit chains use the same times, the Ising lattice and the 6 × 6 Heisenberg lattice that of the Heisenberg chain, and the two Hubbard lattices that of the Hubbard chain; the Heisenberg ring uses the t = n = 100 of the paper it follows, the mixed-field Ising chain the t = n / 2 = 50 of the paper it follows, and the Schwinger model at t = 0.38 the spectral rule on its own 10-qubit member, while at t = 14 it takes the longest time of the paper it follows. The 4- and 6-qubit members are verified and shown, but never count; on the Hubbard chain at three couplings there are three at each size, as at the scored ones. [`SUBMIT.md`](SUBMIT.md#family-entries) says how to file a family entry.

The task files are under [`suite/tasks/`](suite/tasks/), pinned by SHA-256 in `suite/tasks/MANIFEST.json`.

## What counts

- **Valid:** the circuit uses only {H, S, Sdg, X, Y, Z, T, Tdg, CNOT, CZ}, stays within the task's qubit, gate and dense-op caps, and its phase-invariant clean-ancilla isometry error plus a pinned numerical margin is at most 10⁻³. A *dense op* is a maximal run of single-qubit gates on one qubit, with no two-qubit gate on that qubit in between, that contains at least one H: it is the only kind of step that costs the verifier a pass over the full state. The dense-op cap bounds verification time, not circuit quality; a Trotter circuit stays well inside it.
- **T-depth:** computed by the pinned counter rule on the raw circuit in submitted gate order (no commutation or simplification): each qubit starts at 0, `T` and `Tdg` increment that qubit's counter by 1, single-qubit Cliffords leave counters unchanged, and `CNOT`/`CZ` set both operands' counters to their maximum. T-depth is the largest final counter.
- **Scheduling is part of the challenge:** the ranked T-depth belongs to the gate order you submit. It is not a physical depth, and it need not be the smallest depth the same gates could have.
  - Swapping neighbouring gates on disjoint qubits never changes it.
  - Moving a gate past a commuting one that shares a qubit with it can. `CNOT 0 1`, `T 0`, `T 1` has T-depth 1, and `T 0`, `CNOT 0 1`, `T 1` has T-depth 2, for the same unitary.
  - The verifier does not search for a better order. A reordering of the second kind is a different circuit to the duplicate check, so you can file it, and it is ranked like any other entry.
- **Record:** the entry is on the task's Pareto frontier: no other entry is at least as good on all of T-count, T-depth and ancillas and better on one. Entries that tie are co-records, and a record loses that status when a later entry or baseline beats it.
- **Board-advancing:** the entry was a record when it merged and did not merely tie an earlier entry or baseline, so it moved the Pareto frontier. The flag stays after the entry is beaten.
- **Significant record:** the entry was board-advancing when it merged, and against some point of its significance frontier that uses no more ancillas than it does, it cuts T-count by at least 5% while T-depth rises by at most 5%, or cuts T-depth by at least 5% while T-count rises by at most 5%. Its significance frontier is the baselines and the significant records merged before it. Using fewer ancillas is never significant on its own; it shows as a record in a smaller ancilla cell. Significant records are settled on `main` in merge order, and only on scored tasks: the H₂ smoke task has valid entries and records but no significant records. A significant record keeps its level after it is beaten. Baselines join in merge order like entries, so whether an entry is a significant record, and whether it was board-advancing, is final when it merges: a baseline merged later joins the comparison only for the entries merged after it, and never re-judges an earlier one. **Versioned rule (`suite/suite.json`, `significance_rule`):** entries merged before suite `0.19.0` took effect on `main` keep their historical levels and witnesses under the rule above (arithmetic uses eps-dominance). Entries merged after it are judged under `eps_dominance_5`, on every track: no existing significance-frontier point may be within 5% on all three axes, and the entry must weakly dominate some point on all three axes while cutting at least one by 5%. This eliminates the leave-one-out false positives seen on multi-ancilla and dense frontiers (`fieldnotes/2026-12-29-significance-rule-audit.md`); count-for-depth or higher-ancilla trade-offs still advance the Pareto frontier and earn `record` / `board_advancing` status even when not marked significant. The rule is chosen by the entry's place in `main`'s first-parent merge order, never by anything in its own files, the suite version in its `task_ids` included.
- **Verified badges:** chips computed strictly from the verifier's receipt (never from self-reported fields): `error-headroom` (the receipt's `numerical_upper_bound`, the error plus numerical margin that pass/fail compares with ε, is at most 0.98 ε), `zero-ancilla` (0 ancillas), and `clean-ancilla` (ancillas uncomputed with verified leakage at most 10⁻¹²). A family entry earns a badge only when all its circuits do, scored or not; it earns `clean-ancilla` when at least one circuit uses ancillas and every one that does is clean.

## Tasks at application size

The 100-qubit tasks are too large for any simulation, and the one at 36 qubits is too large for the exact check, which needs the whole unitary. So they are checked by a provable error bound instead. An entry is not a circuit but a product formula: the factors of one step, each a set of commuting Pauli rotations, the number of steps, and one Clifford+T word per rotation or a local block (below). [`verify/certified.py`](verify/certified.py) computes a commutator bound on the formula's error (Childs et al., [arXiv:1912.08854](https://arxiv.org/abs/1912.08854)) and the exact error of every word, and the entry passes when their sum is at most ε. The T-count is that of the words. The T-depth follows a fixed layout of the rotations, stated in that file.

- **What the figure means:** a certificate that this many T gates suffice, at a size where the exact error cannot be computed. The error shown for an entry is an upper bound, and the circuit may be much better than it says.
- **What is ranked:** the formula and the synthesis. Tuning against the exact error is impossible here, so a lead cannot come from fitting one small instance.
- **Local blocks:** a factor may also hold small Clifford+T circuits, of at most 10 qubits each with their ancillas, each standing for the exponential of the Pauli terms it declares, which need not commute: for example the three exchange terms of a Heisenberg bond as one rotation on the AND of its two qubits, held in an ancilla. [`verify/local_blocks.py`](verify/local_blocks.py) simulates each distinct block densely and adds its distance from that exponential, ancillas starting and ending in |0⟩, to the certified error; the distance comes from a floating-point computation with a proven allowance for its rounding. The bound's theorem needs only that a factor is the exponential of its terms, never that they commute, and the errors of the blocks add up along the circuit, so the sum still bounds the error of the whole circuit with its ancillas. The 100-qubit tasks allow up to 50 ancillas for blocks, from suite `0.16.0`, and so does the 96-qubit kagome lattice; the 36-qubit lattice allows blocks without ancillas. A block entry with ancillas lands in its own ancilla cell of the frontier. With bond and on-site blocks the pilot cut the T-count of the two chains by 45% to 49% and their T-depth by half or more, with 50 ancillas ([`fieldnotes/2026-12-25-certified-blocks-pilot.md`](fieldnotes/2026-12-25-certified-blocks-pilot.md)); [`SUBMIT.md`](SUBMIT.md#local-blocks) has the format.
- **What does not fit:** anything that is not an explicit product formula, such as a circuit rewritten as a whole by an optimiser, and blocks wider than 10 qubits. Molecular Hamiltonians do not fit either: this bound is far too loose for them, and at their sizes qubitization is the method of choice.
- **The patch norm:** the bound sums norms of operators on 100 qubits, and by default takes each as the sum of its absolute Pauli coefficients, which needs no matrix. On the two 100-qubit chains, the ring, their mixed variants and the mixed-field Ising chain, whose task files give `patch_windows` (runs of 8 consecutive qubits, closed into a ring on the ring), each row of the expansion takes the patch norm instead. Every Pauli string of the row is shared equally among the windows that contain it, and the norm is the sum of the spectral norms of the 256 × 256 window operators, plus the coefficients of any string no window holds. By the triangle inequality it bounds the spectral norm, and it is never above the Pauli norm. Each window's norm comes from a floating-point eigendecomposition, made a proven upper bound by a residual and orthogonality check, and the remainder pieces of the expansion keep the Pauli norm. On the committed entries the formula bound falls 2.9 to 4.6 times ([`fieldnotes/2026-12-24-patch-norm-bound-pilot.md`](fieldnotes/2026-12-24-patch-norm-bound-pilot.md)). The 2D lattices and the Schwinger model keep the Pauli norm: there windows add work and gain little, and at expansion order 4 the whole bound is in the remainder pieces.
- **Caps:** an entry has a cap on the terms of a step and on the work its bound may take, measured on the pinned runner. On a task with windows, the work counts each window too, and in an entry with blocks it counts the dense check of each block, before any is computed.
- **Published figures:** the Heisenberg ring is the instance that Childs et al. ([arXiv:1711.10980](https://arxiv.org/abs/1711.10980)) costed at n = 100 and t = n, with a provable fourth-order count of 1,010,829,937,718 T. Its baseline is far below that mainly because the bound here is tighter, and their empirical counts are below the baseline; the task's description in `suite/suite.json` says so. The Ising lattice is the problem class of Beverland et al. ([arXiv:2211.07629](https://arxiv.org/abs/2211.07629)), not their instance, so no figure of theirs compares. The Schwinger model is the Hamiltonian that Farrell et al. ([arXiv:2401.08044](https://arxiv.org/abs/2401.08044)) ran on 112 qubits, at 100; they give no fault-tolerant count. The honeycomb lattice is the kind of model that Bay-Smidt et al. ([arXiv:2501.10314](https://arxiv.org/abs/2501.10314)) cost, at the U = 4 of their resource plots but with open boundaries where theirs are periodic; their counts are for estimating an energy, so they do not compare. The mixed-field Ising chain is the instance of Sun et al. ([arXiv:2607.16116](https://arxiv.org/abs/2607.16116)) at n = 100 and t = n / 2, for which they estimate a quantum-classical crossover; their error target is on one observable and they give no T-count, so no figure compares. The 6 × 6 Heisenberg lattice is the class of model that Decker et al. ([arXiv:2106.12861](https://arxiv.org/abs/2106.12861)) study at stronger disorder, without costing circuits; Yoshioka et al. ([arXiv:2210.14109](https://arxiv.org/abs/2210.14109)) cost a relative of it for a ground-state energy, so neither gives a figure to compare with. The open kagome Hubbard lattice is the 48-site lattice of the MegaQuOp benchmark of Erickson et al. ([arXiv:2611.41716](https://arxiv.org/abs/2611.41716)), with open edges where theirs are periodic, so that the bound fits the work cap; their 30,720 rotations are for the periodic lattice with a heuristic Trotter error, so they do not compare directly.
- **Expansion order:** the bound may be expanded to any order up to 8, and an expansion to a higher order is usually tighter but takes more work. On the two Hubbard lattices, the open kagome lattice, the 6 × 6 Heisenberg lattice and the Schwinger model at t = 0.38 only the formula's own order, 4, fits the work cap for a fourth-order formula, and their baselines use it; the Schwinger model at t = 14, with twice the cap, uses order 5, and the other baselines use 6.

## Mixed-unitary tasks

Seven tasks, added in 0.9.0, are mixed-unitary variants of others: H₄ and the six 100-qubit tasks of 0.2.0 to 0.5.0, the ones the pilot measured. The honeycomb Hubbard lattice of 0.6.0, the tasks of 0.7.0 and the mixed-field Ising chain of 0.14.0 have no variant yet. Each has the id of the task it varies with `-mixed` added, and `"mixtures": true` in its task file. The Hamiltonian, time, ε and the caps on ancillas, gates, terms and work are the same. The dense-op cap is calibrated for circuits with mixtures: H₄'s is 5,480 against its parent's 6,000 with up to 3 ancillas, and 3,490 against 4,740 with 4. There, a run of single-qubit gates, or a term of a formula, may hold a *mixture*: a list of Clifford+T words with exact probabilities. Each time the circuit runs, one word of each mixture is drawn afresh, independently of every other draw. [`SUBMIT.md`](SUBMIT.md#entries-with-mixtures) has the format.

- **The guarantee:** the averaged channel over those draws is within ε of the target in half the diamond norm, on inputs with clean ancillas. Half the diamond distance bounds how far any measurement, on any input entangled with any reference, can tell the two apart. It holds only when every use draws afresh. One fixed draw, or a draw reused, has no guarantee: on H₄, one draw of a mixture that passes was 43 ε away ([`fieldnotes/2026-12-26-mixed-words-pilot.md`](fieldnotes/2026-12-26-mixed-words-pilot.md)).
- **The check:** for a circuit, the certificate is d(Ŵ) + Σ δₖ. Ŵ is the circuit with each mixture replaced by the polar factor Wₖ of its mean, d is the error of the unitary check, and δₖ = ‖Σⱼ pⱼ Eⱼ‖ + ½ Σⱼ pⱼ ‖Eⱼ‖², with Eⱼ = Uⱼ − Wₖ, bounds half the diamond distance from the mixture's channel to Wₖ (the mixing lemma of Hastings, [arXiv:1612.01011](https://arxiv.org/abs/1612.01011), and Campbell, [arXiv:1612.02689](https://arxiv.org/abs/1612.02689)). For a formula, a term with a mixture adds its δ against its rotation in place of a word's error. [`verify/mixtures.py`](verify/mixtures.py) states the proof and the rounding allowance.
- **Ranked figures:** the most any draw can have. The T-count is the sum over mixtures of each one's largest T-count, and the rest of the circuit's. The T-depth is that of the draw in which every mixture holds its element with the most T gates. The counter rule only adds and takes maxima, so no draw has a larger T-depth. Ancillas are counted as for any circuit. Receipts also report the expected T-count of a draw, which is not ranked.
- **Separate frontiers:** in the pilots, mixtures cut every unitary entry tried by 18% to 50% through the rules alone. On the unitary tasks they would rank the rules rather than the methods, so they have tasks of their own. A unitary circuit is valid on a mixed task too, with its error checked in the same metric.
- **Caps:** every letter of every element counts towards the gate cap, and a run holding a mixture counts as a dense op.
- **No unchanged copies:** an entry on a `-mixed` task may not repeat an entry on its parent task unless every author of it is an author of that entry, so nobody can take a mixed frontier with someone else's unitary circuit. [`SUBMIT.md`](SUBMIT.md#entries-with-mixtures) states the rule.

## Scope

On every task but those checked by a bound, the error is the exact one, computed from the full 2ⁿ-dimensional matrix, and entries are tuned against it. That is possible only because the instances are small. At 50 or 100 qubits nobody can compute that number, and a compiler has to work from a provable bound, which costs more T gates. So a T-count on this board is what a circuit for this instance can cost, not what the same method would cost at a useful size, and part of the saving over another method may come from the tuning. [`spikes/error_bounds.py`](spikes/error_bounds.py) measures the difference, and [`fieldnotes/`](fieldnotes/) reports it.

v0.1 ranks circuits for six specific small instances. It does not show how a method scales: a circuit can win by using a property of one small instance that larger members of its family lack. [`fieldnotes/`](fieldnotes/) has a dated note on where this happens.

The board measures unitary, ancilla-light compilation of product-formula-sized circuits on the evolution tracks. On evolution and block-encoding tracks, measurement, feed-forward and catalysis are outside the ranked unitary gate set. The `arithmetic` track admits measurement-assisted uncomputation (`AND_UNC`) and excludes measurement elsewhere (its `AND` targets must be clean on every input); see [the FAQ](FAQ.md#counting) for how the three Toffoli-related figures compare across tracks. Mixed-unitary (probabilistic) synthesis is admitted only on the tasks marked for it, [the mixed-unitary variants](#mixed-unitary-tasks), and never on any other task. Qubitization or LCU methods do not fit under the 12-qubit cap; their block encodings have [a track of their own](#the-block-encoding-track). Error is measured on the full qubit space, a deliberate worst case: a method that is exact only in the physical particle-number sector gets no credit for that. That rule holds on both evolution tracks, and the block-encoding track keeps it too, with one exception stated there: a declared shift that vanishes on the task's electron number. Receipts also report Toffoli-equivalents, T-count / 4 (the measurement-assisted Toffoli cost; a unitary Toffoli costs 7 T), and a logical space-time volume, total qubits × T-count / 4 (not qubits × depth). They also report the two-qubit gate count and depth, and Pauli layers: the layers of commuting π/8 rotations left when every Clifford is pulled to the end ([arXiv:1808.02892](https://arxiv.org/abs/1808.02892)), which assumes measurement and feed-forward. None of these is ranked. [The FAQ](FAQ.md#counting) says what the ranked axes stand for on a fault-tolerant machine, and why no physical figure is ranked.

### The block-encoding track

A third track, `block-encoding`, sits beside `molecular-evolution` and `lattice-evolution`. It ranks block encodings: the object that qubitization and quantum phase estimation (QPE) are built on, and that the large molecular cost estimates, FeMoco and beyond, report. Its tasks are the hydrogen chains H₄ and H₈ (8 and 16 system qubits), the small members where the check takes seconds, and FeMoco (108 system qubits) at two values of δ, whose staged check takes ~5–6 minutes median (max ~6.1 min, ~6.3 GB RAM; cold non-staged checks can be slower). Its verifier is [`verify/block_encoding.py`](verify/block_encoding.py), with [`verify/be_staged.py`](verify/be_staged.py) for recipes, and what an entry declares is fixed by [`schemas/block_encoding_declaration.schema.json`](schemas/block_encoding_declaration.schema.json). [Issue 381](https://github.com/unitaryfoundation/synthesis-challenge/issues/381) is its proposal.

- **An entry** is a Clifford+T circuit U and a declared normalisation α. The block B = ⟨0|U|0⟩ is U with every qubit outside the system in 0, in and out. The verifier proves that ‖α B − A‖ ≤ δ in the spectral norm on the full system space, and that the leakage out of the block is at most δ too. A is the task's Hamiltonian plus the entry's declared shift, below. δ is the task's pinned encoding error, in Hartree.
- **Ranked figures:** α × T per use of U, T-depth and logical qubits, on a frontier of the task's own. Logical qubits play the part ancillas play on the other tracks: an entry is compared under the significance bar only with entries that use no more qubits. T per use leaves out the phase gradient state, which one copy serves for every use. Receipts report its T gates apart. Nothing here is compared with the evolution tracks.
- **A task** pins its target as integrals (h_pq and (pq|rs) over spatial orbitals, spins interleaved under Jordan–Wigner, the identity part left to the shift), its electron number N₀, δ, the target accuracy of QPE it was chosen for, which shifts it allows, and caps on qubits, on the operations of the built gate list and on the label bits the check enumerates.
- **No measurement or feed-forward,** as on the rest of the board. So every uncomputation is unitary: a logical AND costs 4 T gates, and undoing it 4 more. A Toffoli that is computed and uncomputed costs 8 T, and so does a controlled swap. The published estimates for FeMoco (von Burg et al., [arXiv:2007.14460](https://arxiv.org/abs/2007.14460); Lee et al., [arXiv:2011.03494](https://arxiv.org/abs/2011.03494); Rocca et al., [arXiv:2403.03502](https://arxiv.org/abs/2403.03502)) count Toffolis and uncompute by measurement, which costs no T at all. Wherever the board shows one of their figures next to an entry, it says so. On FeMoco the same encoding costs about 3 times more T without measurement ([`fieldnotes/2026-12-26-block-encoding-estimates-pilot.md`](fieldnotes/2026-12-26-block-encoding-estimates-pilot.md)).
- **Electron-number shift.** A task pins its electron number N₀. An entry may encode H + f(N) + O·(N − N₀), with N the electron-number operator.
  - f(N) = f₀ + f₁N + f₂N² is declared with its value f(N₀), the constant the block adds on the sector of N₀ electrons.
  - O = Σ ξ_pq E_pq + κ is a declared one-body operator, with E_pq summed over spin and ξ real and symmetric. It conserves the electron number, so O·(N − N₀) vanishes on that sector. This is the form of BLISS ([arXiv:2412.01338](https://arxiv.org/abs/2412.01338)).
  - The verifier builds these terms itself from the declaration, adds them to H, and compares the sum coefficient by coefficient with the operator it derives from the gates. No error is measured on a sector.
  - The evolution tracks keep their full-space rule ([issue 303](https://github.com/unitaryfoundation/synthesis-challenge/issues/303)). In this track QPE at a fixed electron number is the use, so the shift needs no exception to it.
- **Why a track of its own,** and not entries on `molecular-evolution` (the maintainer's decision of 2026-12-26):
  - On that track an entry would be a qubitization of the evolution, e^{−iHt} within ε on the full space. The shift O·(N − N₀) is not allowed there ([issue 303](https://github.com/unitaryfoundation/synthesis-challenge/issues/303)), so BLISS would be lost. For FeMoco, α is 57.9 with BLISS ([arXiv:2412.01338](https://arxiv.org/abs/2412.01338), Table I) and 185.0 with the best polynomial shift (Rocca et al., Table 2). Neither shift holds on the full space, so on that track the same encoding would have α = 296.0, the figure without a shift.
  - The literature reports α × T per use of the block, which sets the cost of QPE. Ranking T at a chosen t would mix that cost with the choice of t.
- **What the verifier judges** is the circuit it counts, never a structure it trusts. An entry gives it in one of two forms ([`SUBMIT.md`](SUBMIT.md#entries-for-a-block-encoding-task)):
  - **A gate list** over Clifford+T, the logical AND and its inverse, and marks, for entries that fit the file cap: chains up to about H₁₂.
  - **A recipe:** a construction the verifier knows, its integer layout and its declared data, in up to 16 MiB (a gate list keeps the 8 MiB cap; over 2 MB either file is given by hash, as [`SUBMIT.md`](SUBMIT.md) says). [`verify/be_recipe.py`](verify/be_recipe.py) builds the gate list from it, deterministically, and that gate list is the circuit. This is the model of the tasks checked by a bound, where the entrant declares a formula and [`verify/certified.py`](verify/certified.py) expands, counts and checks it.
  - The one construction so far is double factorization with the reflection, one orbital rotated at a time, in the lean layout with select-swap lookups: the baseline of [`fieldnotes/2026-12-26-block-encoding-model-against-built-circuits.md`](fieldnotes/2026-12-26-block-encoding-model-against-built-circuits.md). The recipe declares each factor's basis as its Givens angles, the alias tables, the signs, the bit widths, the lookup layout and the gradient words. The verifier derives every label's angles from the bases, with mpmath for the trigonometry, so every machine builds the same circuit.
  - It can express any factorization, truncation or shift of that construction, BLISS included. It cannot express any other construction, such as Pauli strings with select-swap, tensor hypercontraction or a spin swap; those are gate lists, or need a builder of their own, which is a trusted change with tests against an independent builder.
  - **Every figure is counted on the Clifford+T circuit the gate list expands to.** Each AND becomes a fixed 4-T Clifford+T circuit (Gidney, [arXiv:1709.06648](https://arxiv.org/abs/1709.06648)), and each inverse becomes that circuit reversed. The verifier proves both by simulation. That circuit is exact on every state whose target is clean, and the inverse on every state whose target holds the AND. The check proves this for every label and every register value an AND sees.
  - The marks say where a rotation, a comparison, a scope or a reflection is. What a marked part does is recomputed from its gates, so a wrong mark can only cause a refusal or a looser bound.
  - The operator is derived from the gates and compared with A. No angle, factorization or ideal circuit is trusted: a recipe's data only make the circuit, and a wrong table, sign, basis or α fails the check. The family and its parameters are labels only, and the declaration sits in the hashed file.
  - **A recipe is checked in stages** ([`verify/be_staged.py`](verify/be_staged.py)), with the same theorem. Its gate list is still expanded once, in order, and every figure and its SHA-256 are taken on it as it streams. Each lookup is proven on its own gates: the unary iteration on conjunctions of index bits, so that each leaf fires for one index value; each leaf's CNOTs against the declared table; and each select-swap network symbolically, for every value of its low index bits. The walk then applies each proven lookup to all labels at once, and composes the block's operator in batches. On H₂ to H₈ the tests run both checks and require the same verdicts, figures and operators.
  - The proof, and its theorem, are in the docstring of [`verify/block_encoding.py`](verify/block_encoding.py). It grew out of [`fieldnotes/2026-12-23-v03-select-basis-rotations.md`](fieldnotes/2026-12-23-v03-select-basis-rotations.md) and [`fieldnotes/2026-12-26-block-encoding-check-at-femoco-size.md`](fieldnotes/2026-12-26-block-encoding-check-at-femoco-size.md).
- **Rounding is proven, and checked twice.**
  - The bound holds for the doubles the check computes in, given IEEE arithmetic with round to nearest, a correctly rounded square root, and cos and sin within one ulp. No other function's accuracy is assumed, the SVD's included: every norm is bounded from the stored factors and their residual, whatever their accuracy.
  - When the bound in doubles passes, every reduction of the final comparison is done again in mpmath at 128 bits, from the same numbers, and the entry passes only if that bound is within δ too.
- **The error is shown as certified and never ranked,** as on the tasks checked by a bound: it is an upper bound, and the circuit may be better than it says.
- **δ and phase estimation.** δ is a separate budget from QPE. By Weyl's inequality, every eigenvalue of the Hermitian part of α B is within δ of one of A. QPE of the walk operator built from U to an accuracy ε_QPE takes about π α / (2 ε_QPE) uses of U (Babbush et al., [arXiv:1805.03662](https://arxiv.org/abs/1805.03662)), and its energies are then within δ + ε_QPE. A task states its δ in Hartree and the target accuracy it was chosen for. The board may show that number of uses next to α × T, but never ranks it.
- **FeMoco is two tasks,** with the same Hamiltonian and two values of δ:
  - δ = 0.01 Ha, the operator-error budget of the pilots, reached at about 25 angle bits;
  - δ = 0.8 mHa, half of chemical accuracy, with the other half left to QPE.
  - On FeMoco only the fermion bound applies, and it runs 2 to 4 times above the true error, so the tighter task mostly ranks how much an entry pays for that looseness. That is the reason given against it; the two frontiers keep it visible rather than hide it.

## A submission

One directory per entry, `submissions/<id>/`, with `<id>` in lowercase `[a-z0-9-]`:

- `circuit.txt`: the circuit, one line per run of single-qubit gates and one line per two-qubit gate.

  ```text
  synthesis-circuit 2
  task molecular-evolution.h2-4q-uncontrolled-t1.5-eps1e-3
  qubits 4
  0 HT
  CNOT 0 1
  1 Ts
  ```

  A run line is a qubit and its single-qubit gates in order, one letter each: `H S s X Y Z T t`, where `s` and `t` are S† and T†. A two-qubit line is `CNOT control target` or `CZ a b`. The grammar is strict (ASCII, LF line endings, one space between fields, no blank lines or comments), and the text fixes where every single-qubit gate goes. Each run is maximal and sits directly before the next two-qubit gate on its qubit, in that gate's operand order. Runs with no later two-qubit gate come last, by qubit, and CZ lists the smaller qubit first. Single-qubit gates on different qubits commute, so this placement changes neither the circuit nor any figure it is ranked on, and circuits that differ only in how those gates interleave share one text. Two-qubit gates keep the order you list them in. Swapping two on disjoint qubits gives another text but the same circuit, and the duplicate check treats it as such. The SHA-256 of the file is what `submission.json` and the receipt record. `verify.dumps_circuit` writes the canonical text from a gate list.
  A family entry has one such file per member instead, `circuit.<member>.txt`.
- `submission.json`: the common envelope, with your GitHub handle in `authors` (written with its `@`), the task, the method and the SHA-256 of `circuit.txt`. Only the ids listed under `baselines` in `suite/suite.json` are baselines, and only they may set `"baseline": true`.

The baselines under `submissions/baseline-*` are examples of both files, tuned against the verifier. `baselines` in `suite/suite.json` lists them all.

- **The v0.1 single tasks:** second-order Trotter with gridsynth rotations.
- **Stretched N₂,** `submissions/baseline-n2-stretched-10q-layered*`: a two-rate second-order Trotter formula with diagonalised groups in parallel layers. The ones named `-pairs` pair equal rotations by parity, and the ones named `-1-ancilla` copy parities to an ancilla.
- **Stretched BeH₂,** `submissions/baseline-beh2-stretched-10q-layered*`: the same formula and layouts, with up to two ancillas. The constants of the two-rate rule were chosen on molecules that included this one, so these baselines declare `instance_specific`.
- **NMR spins of difluoroheptane,** `submissions/baseline-nmr-difluoroheptane-1t-10q-*`: a plain second-order Suzuki formula with the groups by size, diagonalised in parallel layers (`-layered-one-rate`) or with equal rotations paired by parity (`-layered-pairs-one-rate`), next to the second-order Trotter baselines of the v0.1 tasks. No ancillas are allowed.
- **Sparse SYK with random signs,** `submissions/baseline-sparse-syk-pm-j-10q-bm4-*`: one step of Blanes and Moan's fourth-order formula over the groups by size, diagonalised in parallel layers (`-layered-one-rate`) or with equal rotations paired by parity (`-layered-pairs-one-rate`). No ancillas are allowed.
- **The tasks checked by a bound,** `submissions/baseline-*-certified`: fourth-order product formulas, Suzuki's and, on the two chains, the mixed-field Ising chain, the Schwinger model, the honeycomb lattice, the open kagome lattice and the 6 × 6 Heisenberg lattice, Blanes and Moan's, with gridsynth words, certified by the commutator bound. On the 10 × 5 Hubbard lattice Blanes and Moan's formula takes more work than the cap allows, at expansion order 4, in the orders of the groups that the baseline tuner tries; [`fieldnotes/2026-12-25-honeycomb-hubbard-100q-pilot.md`](fieldnotes/2026-12-25-honeycomb-hubbard-100q-pilot.md) measured another order that fits.
- **The families:** `submissions/baseline-*-chain-suzuki4-*` are fourth-order Suzuki formulas with one circuit per member. The ones named `-parallel`, `-1-ancilla` and `-2-ancillas` run rotations in parallel, and share them through ancillas. The ones named `-bond-blocks` put the exchange and the field of each Heisenberg bond into one parity-controlled gate, whose words are searched for rather than built from rotations. Those named `-bm4-` or `-o4-` instead of `-suzuki4-` use an optimised fourth-order formula, of Blanes and Moan or of Ostmeyer, which has a smaller error for the same number of rotations. The Hubbard chain at three couplings has baselines of the same kinds, `submissions/baseline-hubbard-chain-couplings-*`.

### Clifford+Rz circuits

No open task uses this gate set yet. The verifier supports it for tasks that rank rotations instead of T gates:

- **Header:** the first line is `synthesis-circuit-rz 1`.
- **Rotations:** a run may hold `R(<angle>)`, which is diag(e^(-iθ/2), e^(iθ/2)). There are no T gates.
- **Angles:** in radians, each written in the one spelling the parser accepts. NaN, infinity, angles out of range and angles so close to a multiple of π/2 that the gate is a Clifford are refused.
- **Order:** two-qubit gates come in one fixed order, by layer and then by smallest qubit. Circuits that differ only in the order of two-qubit gates on disjoint qubits therefore share one text.
- **Ranking:** rotation count, rotation depth and ancillas. They are never compared with T-counts.

## Check a circuit locally

```sh
uv sync --frozen --group dev
uv run --frozen python cli/synth.py tasks
uv run --frozen python cli/synth.py hooks
uv run --frozen python verify/verify.py submissions/baseline-h2-4q-commuting-groups/
uv run --frozen pytest -q
```

`cli/synth.py hooks` configures `.githooks/pre-commit` (a fast offline check on staged submission layout, canonical `submission.json` formatting, and `circuit.txt` grammar) and `.githooks/pre-push` (offline preflight). See [`starter/`](starter/) for an end-to-end synthesize → verify → compare → submit example.

## Pull requests

A submission pull request adds exactly one new `submissions/<id>/` directory (plus an optional matching `notes/<id>.md` write-up) and touches nothing else; an entry is never edited or deleted after merge, and a correction is a new submission. Its author must be listed in `authors`. Dated research notes on attempts, including abandoned approaches, go in `fieldnotes/` in their own pull request. CI checks out the base branch as a trusted tree and runs every check from there against the pull request:

- scope: one new submission (plus optional `notes/<id>.md`), and never submission data together with trusted code, except a maintainer changing the suite together with its baselines;
- authorship: GitHub handles only, the PR author listed, no model or tool named as an author (declare AI help in `provenance.agent_model`), follow-up `notes/<id>.md` PRs restricted to `<id>`'s authors, and baselines only from maintainers;
- duplicates: no circuit that is already on `main` or in another open pull request, where the order of two-qubit gates on disjoint qubits does not count, and on a `-mixed` task no copy of another author's entry on its parent task. Only the same gates are caught: a rewritten circuit that improves nothing gets a warning from the verifier instead;
- size and content: plain text only, under the per-file caps (32 KiB for notes);
- format: `submission.json` in its canonical formatting;
- prose: the PR body and notes cite only paths a reader can open, and no line the PR adds, and no commit message, names an organisation repository that isn't listed as public (by `unitaryfoundation/<name>`, a `<name>#<number>` reference, or a few known private names checked by hash). A bare name outside those forms is the contributor's responsibility;
- validator integrity: every trusted file matches `verify/validator_manifest.json`.

It then verifies each added submission with the base branch's verifier and suite. A maintainer reviews every change outside `submissions/` before merging it, by convention; GitHub requires only the `checks` and `tests` jobs (see [Merge policy](CONTRIBUTING.md#merge-policy)). A change to a trusted path (`verify/`, `site/`, `suite/`, `schemas/`, `calibration/`, `.github/`, `.githooks/`, `.python-version`, `pyproject.toml`, `uv.lock`, `conftest.py`) also re-pins the manifest (`uv run --frozen python verify/check_validator_integrity.py --update`) in the same pull request: the manifest check is a review signal that shows exactly which trusted files changed, and the maintainer's review of that diff is what accepts it. A planned check that goes missing from `main` fails every pull request rather than being skipped.

## Layout

| Path | Holds |
| --- | --- |
| `suite/` | `suite.json`, the committed Hamiltonians, the task files and their generators |
| `verify/` | the trusted verifier, the frontier and result levels, and the pull-request checks |
| `site/` | the trusted board builder, deployed to GitHub Pages by `.github/workflows/site.yml` |
| `cli/` | contributor CLI (`synth.py`) and OpenQASM 2.0 Clifford+T importer (`qasm_import.py`) |
| `starter/` | minimal end-to-end starter script and quickstart guide |
| `research/` | a search playbook and an untrusted toolkit of circuit building blocks |
| `baselines/` | the script that tunes and rebuilds the baselines |
| `submissions/` | every entry, baselines included |
| `recipes/` | scripts that rebuild some entries byte for byte, checked by the tests |
| `calibration/` | the cap calibration script |
| `tests/` | verifier, hostile-input, frontier, check, baseline and site tests |

## Citing

Cite the challenge as [`CITATION.cff`](CITATION.cff) gives, and name the commit or date you read the board at, since the board changes with every merged pull request. Cite an entry by its `submissions/<id>/` path.

Using the board in your own research, software or teaching? [Tell us](https://github.com/unitaryfoundation/synthesis-challenge/issues/new?template=use-report.yml), so the project can record who uses it. Naming your team is voluntary. Filed reports carry the [`use-report` label](https://github.com/unitaryfoundation/synthesis-challenge/issues?q=is%3Aissue+label%3Ause-report).

Licensed under the [Apache License 2.0](LICENSE).
