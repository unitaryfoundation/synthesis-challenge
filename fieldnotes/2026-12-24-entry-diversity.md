---
title: "Who files and with what methods: the board's entries are one account's product formulas"
date: 2026-12-24
author: "@MathysRennela"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
---

## Question and setup

How can the board get more varied entries, in methods and in contributors, without changing what it measures? The mission is fixed: cheaper fault-tolerant Clifford+T circuits for Hamiltonian evolution, verified statically and ranked per task on T-count, T-depth and ancillas (`README.md`, first paragraph). Nothing below proposes to change it.

Sources, all read at commit 9db3f96 on `main` on 2026-12-24:

- **Entries:** every `submissions/*/submission.json`, and `cli/synth.py recent --limit 200 --json`, which lists the figures of all 79 entries.
- **Contributors:** `git log` on `main`, and the repository's pull requests and issues as `gh` lists them.
- **Rules and docs:** `README.md`, `SUBMIT.md`, `AGENTS.md`, `TRACKS.md`, `FAQ.md`, `research/AUTORESEARCH.md`, `starter/README.md`, the task files under `suite/tasks/`, and the fieldnotes cited below.
- **Papers:** every arXiv id below was checked against its abstract page on 2026-12-24.

The frontier here is the plain Pareto set on the three axes, computed from those figures, and for a family at its scored sizes, 8 and 10 qubits. It should match the board's nested ancilla cells, but it was not compared with `leaderboard.json`.

`fieldnotes/2026-12-24-lessons-from-ecdsa-fail.md` already covers prizes, a starting point from the best code, a `submit` command and an outside review. This note does not repeat those. Separate reviews in progress cover the room left over the baselines, larger tasks up to 100 qubits, and testing code and noise models; where a point here touches them, it says so.

## Outcome: what the board holds today

### Entries and authors

- **79 entries:** 34 baselines and 45 others. All were added between 2026-12-19 and 2026-12-24.
- **One account files almost all of them.** @MathysRennela is the author of all 34 baselines and of 42 of the 45 other entries, so 76 of 79 entries (96%). The other 3 are by @FarLab, merged on 2026-12-22 (https://github.com/unitaryfoundation/synthesis-challenge/pull/116, https://github.com/unitaryfoundation/synthesis-challenge/pull/120, https://github.com/unitaryfoundation/synthesis-challenge/pull/128). No entry has two authors.
- **Outside code:** two merged fixes from two other accounts (https://github.com/unitaryfoundation/synthesis-challenge/pull/100, https://github.com/unitaryfoundation/synthesis-challenge/pull/145), plus one Dependabot update. No other account has opened an issue. So the figure given in the brief, three outside entries and two outside code fixes, is right.
- **"Outside" may overstate it.** FarLab's commits carry an address at the organisation's own domain. We did not ask whether the account is part of the team.
- **Every one of the 45 entries names an AI model and harness.** 41 name Claude models in Claude Code (Opus 5.6: 19, Opus 5.5: 17, Sonnet 5.6: 5), 3 name Gemini 4 Neon in Google Antigravity (FarLab's), and 1 names DeepSeek V4.1 Flash in OpenCode.
- **Code:** all 45 have a `notes/<id>.md`. 23 give their source as "unpublished", FarLab's three among them. 2 have a rebuild script under `recipes/`.

### Per task

Entries in all, then entries that are not baselines, then distinct authors:

- **H₂ (smoke):** 2, 0, 1.
- **H₄:** 7, 6, 1.
- **LiH, controlled:** 10, 8, 2.
- **Stretched N₂:** 4, 0, 1. It opened on 2026-12-24 and has only its baselines.
- **Hubbard 2×2:** 12, 10, 2.
- **Hubbard 1×4, controlled:** 12, 9, 2.
- **Heisenberg 10q:** 7, 6, 1.
- **Heisenberg chain, 100 qubits:** 3, 1, 1.
- **Hubbard chain, 100 qubits:** 2, 0, 1.
- **Heisenberg family:** 12, 3, 1.
- **Hubbard family:** 8, 2, 1.

The three tasks with a second author are the three FarLab chose.

### Methods

- **Tags.** 16 of the 18 tags in `method_tags` are used. `randomized-product` and `other` never are. Among the 45 entries the common ones are `peephole-optimization` (23), `commuting-groups` (22), `trotter-product` (18), `phase-gadget-optimization` (17) and `error-budget-allocation` (16). The rare ones are `hamming-weight-phasing` (2), `parity-ancillas` (1) and `t-optimization` (1).
- **One rotation synthesiser.** 41 of the 45 notes name gridsynth. The exception is FarLab's meet-in-the-middle synthesis of controlled rotations.
- **`training_regime`.** 26 entries declare `instance_specific` and 19 `general`. 17 of the 19 are Qiskit, TKET or PyZX run as they are, all filed by the maintainer. The other two are the O4 paired-rotation family entries. So 26 of the 28 entries that are not a public compiler run are `instance_specific`.
- **Every entry is a deterministic product formula** with each rotation compiled to a Clifford+T word. No entry is randomised, uses a linear combination of formulas, or comes from a learned or a commercial compiler.

### The frontier

24 frontier points: 15 on the single tasks (2 of them on the H₂ smoke task) and 9 on the families' scored sizes.

- **One account holds 21 of 24 (88%),** or 20 of 22 without H₂. FarLab holds the other 3.
- **12 of the 24 are baselines:** all points on H₂, N₂ and the 100-qubit Hubbard chain, and 5 of the 9 family points.
- **The 12 that are not baselines:** 9 by the maintainer, 3 by FarLab. Two of the maintainer's 9 add Hamming-weight phasing to FarLab circuits (`submissions/hubbard-1x4-8q-dst-hamming-weight/`, `submissions/hubbard-2x2-8q-ffft-hamming-weight/`).
- **The regime:** all 8 non-baseline points on single tasks are `instance_specific`. On the families, 3 points are `general` and 1 is `instance_specific`.

Four method families make up the frontier:

- **Grouped product formulas with gridsynth,** diagonalised and sometimes sharing rotations through ancillas: the baselines.
- **Fitted angles or splitting weights with searched gridsynth words:** H₄, Heisenberg 10q and the 100-qubit Heisenberg chain.
- **A free-fermion basis change** (fermionic Fourier transform, discrete sine transform, orbital rotation) **with meet-in-the-middle synthesis:** FarLab's three, on Hubbard 2×2, Hubbard 1×4 and LiH, plus Hamming-weight phasing on two of them.
- **Equal rotations paired by parity:** the family entries.

## Why so little variety

### The newcomer path works and is quick

In a fresh shallow clone of `main`, on a loaded machine with two threads:

- **Clone:** 2 s. **`uv sync --frozen --group dev`:** 1 s, with a warm uv cache. A cold install of the 728 MB environment was not timed.
- **`cli/synth.py tasks`:** 87 s. It checks every entry. `recent --json` took 126 s.
- **`starter/example_trotter.py` on H₂:** 20 s, and it passes.
- **`research/example.py` on Hubbard 1×4** with the command in `research/AUTORESEARCH.md`: 126 s, and it passes.
- **`synth.py new --dry-run`** on that circuit: 40 s. It reports the frontier entry that dominates it.

About 5 minutes from clone to a verified dry run. `make preflight` was not run, since it needs a commit and a signed-in `gh`. The tools are not the barrier. The gap is: the kit's output has 7,526 T gates against 2,520 on the frontier, three times as many, and the code behind that frontier point is unpublished.

### Rules that keep methods out

- **"Don't file a dominated circuit."** `SUBMIT.md` and `AGENTS.md` say a circuit that an existing entry matches or beats on all three axes adds nothing. That is right for ranking, but it means a new method family appears only when it beats searched, instance-tuned circuits at once. A first qDRIFT or RL-compiled circuit would almost surely lose, and the rules tell its author not to file it. A fieldnote can report it, but without a verified receipt on the board.
- **The public-compiler exception is used up.** It allows one entry per compiler and task. The maintainer has already filed Qiskit, TKET and PyZX on all five v0.1 scored tasks, and TKET and PyZX on the Heisenberg family. Those tools' own developers have nothing left to file under it, and a tuned configuration of theirs must beat the frontier like any other entry.
- **The exact error rewards tuning to the instance.** Word searches whose synthesis errors cancel, and fitted angles, are on most single-task frontier points. `fieldnotes/2026-12-22-provable-error-bounds.md` finds that the rotation errors of an entry add up to 0.9 to 5 ε and pass only because they cancel. The board already shows the best `general` figure below each frontier, unranked. But the frontier is what a newcomer is told to beat, and on the single tasks it holds no `general` point. This is the mission, so it should stay; the answer is to show general methods better, not to change the error.
- **The gate set leaves out measurement, feed-forward, catalysis and mixed-unitary synthesis** (`README.md`, "Scope"). That rules out repeat-until-success, measured uncomputation and probabilistic synthesis by design.
- **The 12-qubit limit** leaves 0 to 4 ancillas, so linear combinations of unitaries do not fit, and Hamming-weight phasing has little room.
- **The caps.** The 400,000-gate cap stopped Qiskit, TKET and PyZX on the Hubbard family at 10 qubits, at 459,497 to 477,200 gates (`fieldnotes/2026-12-24-first-wave-size-families.md`). The dense-op caps are tight where Cliffords are many: 1,500 on LiH, 2,500 on Hubbard 1×4, 730 on N₂ with two ancillas. The diagonalising Cliffords on H₄ used 4,738 of 6,000 (`fieldnotes/2026-12-21-first-wave-summary.md`).
- **The 100-qubit tasks take only an explicit product formula without ancillas,** one word per rotation. Optimisers that rewrite the whole circuit, ancilla-based sharing and parity pairing cannot enter there. The review of larger tasks covers this.

### Rules that are not the barrier

- **Immutability and the 5% bar.** Any frontier move is a record, and the 5% bar only labels it significant. A correction is a new id, which is cheap.
- **The duplicate check** refuses only the same circuit.

### Docs and recognition

- **The docs are complete but long.** `README.md`, `SUBMIT.md` and `AGENTS.md` hold about 450 lines of rules, dense with terms of art, before a first entry. The agent prompt in `SUBMIT.md` shortens that for people who run a coding agent. Every entry so far names one, which suggests the path suits that audience best. That is an inference from 45 entries by two accounts.
- **Nothing recognises a contributor beyond the entry.** Authors are shown on entry pages and fieldnotes credit their author. There is no list of contributors, no link from an entry to the one it builds on, and no mark for being the first of a method family on a task. The ECDSA.fail note finds that cash prizes did not set that challenge's pace.
- **No outreach is on record.** We found no announcement in the repository, and no issue from anyone outside. The board is six days old.

## Methods that could compete and are absent

For each: whether the rules admit it, and if not, what blocks it.

- **qDRIFT** (Campbell, arXiv:1811.08017) **and randomised orderings** (Childs, Ostrander and Su, arXiv:1805.08385). **Admitted** as one fixed sample, tag `randomized-product` (`FAQ.md`, "Submitting"). Their guarantees hold for the average channel, while the board checks one unitary in the worst-case norm, and mixed-unitary synthesis is excluded. One sample can still be filed, but it is unlikely to win at these short times. Blocked in practice by the "don't file a dominated circuit" rule, not by the verifier.
- **Partially randomised and composite formulas** (Ouyang, White and Campbell, arXiv:1910.06255; Hagan and Wiebe, arXiv:2206.06409). **Admitted** as a fixed sample. They fit the many small terms of H₄ and N₂, where the multirate entries are their deterministic cousins. Absent.
- **Multi-product formulas** (Low, Kliuchnikov and Wiebe, arXiv:1907.11679). **Blocked.** A linear combination of formulas needs ancillas and either measurement or amplitude amplification. The gate set has no measurement, and the 12-qubit limit leaves too few ancillas. Allowing it would change the tasks, so it is out of scope.
- **Whole-block ZX and phase-polynomial optimisers** (Duncan et al., arXiv:1902.03178; Kissinger and van de Wetering, arXiv:1903.10477; Heyfron and Campbell's TODD, arXiv:1712.01557; Amy and Mosca, arXiv:1601.07363; Amy, Maslov and Mosca's Tpar, arXiv:1303.2042). **Admitted** on the simulated tasks, **blocked** on the 100-qubit tasks. Present only as PyZX's defaults and one phase-teleportation pass, which saved 0 to 26 T gates on circuits made of gridsynth words (`fieldnotes/2026-12-21-first-wave-summary.md`). These tools act on phases that are multiples of π/4, so they likely pay before synthesis, or on the exact parts of a circuit such as basis changes. That is a guess; nobody has tried it here. Tpar was an open seed in https://github.com/unitaryfoundation/synthesis-challenge/issues/63.
- **Catalysed rotations** (Gidney and Fowler, arXiv:1812.01238). **Blocked:** catalysis and the measurement it relies on are outside the gate set.
- **Hamming-weight phasing** (Gidney, arXiv:1709.06648; Kivlichan et al., arXiv:1902.10673). **Admitted** and present in 2 entries and several baselines. It is limited by 0 to 4 ancillas and by unitary uncomputation: a computed AND costs 8 T gates to compute and uncompute unitarily, against 4 with a measurement (`fieldnotes/2026-12-22-v02-measured-uncomputation-spike.md`).
- **Other Trotter orderings and fermionic swap networks** (Childs and Su, arXiv:1901.00564; Kivlichan et al., arXiv:1711.04789). **Admitted:** a fermionic swap is a Clifford. Absent. Swap networks on Hubbard 1×4 and Tranter ordering on H₄ were open seeds in https://github.com/unitaryfoundation/synthesis-challenge/issues/63.
- **Low-rank factorisation as a product formula** (Motta et al., arXiv:1808.02625). **Admitted.** Among the molecular entries, only the LiH frontier entry changes the orbital basis, with a single Givens rotation. `fieldnotes/2026-12-23-v03-select-basis-rotations.md` studied factorisation as a block encoding, not as an entry.
- **Learned and RL compilers** (Fösel et al., arXiv:2103.07585; Li et al.'s Quarl, arXiv:2307.10120; Ruiz et al.'s AlphaTensor-Quantum, arXiv:2402.14396). **Admitted** on the simulated tasks, as circuits; blocked on the 100-qubit tasks. Absent. The agents behind every entry wrote searches, not learned compilers.
- **Superoptimisers and verified optimisers** (Xu et al.'s Quartz, arXiv:2204.09033; Hietala et al.'s VOQC, arXiv:1912.02250). **Admitted.** Absent.
- **Mixed-unitary synthesis and repeat-until-success** (Campbell, arXiv:1612.02689; Hastings, arXiv:1612.01011; Bocharov, Roetteler and Svore, arXiv:1404.5320). **Blocked:** mixing and measurement are outside the gate set.
- **Other compilers.** TKET's `GreedyPauliSimp` and the Rustiq plugin for Qiskit are retries named in `fieldnotes/2026-12-22-public-compilers.md`. BQSKit, staq and Feynman are open source too, and commercial compilers could enter if they emit Clifford+T. All are **admitted** under the one-per-compiler-and-task rule, except where a default run exceeds a cap or the task needs a formula. We did not check commercial licences for terms on publishing output.

## Recommendations, ranked by expected effect per unit of cost

Each item says what it changes, whether it touches trusted paths or frozen tasks, how it keeps the mission, and how it could be gamed.

### 1. A curated list of open problems per task

- **What:** one page under `research/`, linked from `README.md` and `SUBMIT.md`. Per task: the method families above that the rules admit and nobody has tried, the figure to beat from `cli/synth.py targets`, the best `general` figure, and the open seeds of https://github.com/unitaryfoundation/synthesis-challenge/issues/63. The section above is a first draft.
- **Trusted paths:** none; `research/` and the top-level docs need only a code owner's review. No task changes.
- **Mission:** it only points at ways to cheaper circuits; nothing measured changes.
- **Gaming:** none on the board. The risk is herding everyone onto the same few ideas. Listing each item with the reason it may fail limits that.
- **Cost:** a few hours, then upkeep with each merged method family.

### 2. Invite the authors of tools and methods, and let them file their own general configuration

- **What:** write to the developers of TKET, Qiskit, PyZX, BQSKit, Quartz and Quarl, AlphaTensor-Quantum, TODD and Feynman, and to the authors of the randomised and partially randomised formulas. Each gets the task list, the open-problems page and the agent prompt. Change the exception in `SUBMIT.md`: besides one default run per compiler and task, a tool's own developers may file one `general` configuration per task, if it is published, pinned and the same on every task they file for.
- **Trusted paths:** none; `SUBMIT.md` and `AGENTS.md` need a code owner's review. No task changes.
- **Mission:** entries are still circuits checked by the same verifier, and `general` is still unranked.
- **Gaming:** a configuration tuned on one task and declared `general`. The "same configuration on every task" condition is checkable by a reviewer, and a configuration that wins only on one task shows up as such. A second risk is spam from one tool under many names; the configuration must name the tool and its version.
- **Cost:** a day for the messages and the rule text. The effect depends on replies, which is unknown.

### 3. A reference lane for verified entries of an absent method family

- **What:** an entry may set a reference flag in `submission.json`. It must pass the verifier, carry a note and a recipe or public source, and use a method tag that no entry on that task uses yet. It is shown below the frontier, never ranked, never a record and never a significant record. At most one per tag and task.
- **Trusted paths:** yes. `schemas/` for the field, `verify/` for the checks, `site/` for the section, and a re-pinned `verify/validator_manifest.json`. No frozen task changes, since the frontier ignores the flag.
- **Mission:** every reference entry is a verified Clifford+T circuit for the task, and the frontier is computed exactly as now.
- **Gaming:** tag-shopping, where a well-known method is filed under an unused tag to get a slot. A maintainer confirms the tag at review, and the `other` tag needs the method named. A second risk is a stream of losing circuits; the one-per-tag-and-task limit bounds it to 18 per task.
- **Cost:** one to two days of trusted code and review. It is the only item here that removes a rule-level barrier for new methods.

### 4. Starter kits per method family, and recipes for frontier entries

- **What:** builders in `research/kit/` for a fixed sample of a randomised or partially randomised formula, a fermionic swap network on the Hubbard chain, a phase-polynomial merge before synthesis, and meet-in-the-middle synthesis of controlled rotations. The last is behind FarLab's three frontier entries, whose code is unpublished; ask them first. Ask for a recipe with every frontier entry, as `fieldnotes/2026-12-24-lessons-from-ecdsa-fail.md` recommends.
- **Trusted paths:** none; `research/` and `recipes/` are untrusted, and nothing in `verify/` or `site/` imports them.
- **Mission:** the kits make circuits; the verifier judges them as before.
- **Gaming:** floods of kit outputs with default settings. These are dominated and refused by the existing rules and the duplicate check.
- **Cost:** a day or two per builder. Each one lowers the cost of trying a family more than the open-problems page does, but costs more to write.

### 5. Recognition that is shown, not ranked

- **What:** a contributors page listing every handle credited by an entry, a note or a fieldnote; a "builds on" link between entries, filled from a field the author declares; and a mark on the first entry of a method family on a task.
- **Trusted paths:** `site/`, with a re-pinned manifest. A declared "builds on" field touches `schemas/`.
- **Mission:** nothing ranked changes.
- **Gaming:** fieldnotes written for a place on the page, and tag-shopping for the first-of-family mark. Fieldnotes are already reviewed at merge, and the mark can wait for a maintainer to confirm the tag.
- **Cost:** about a day. The effect on newcomers is likely small on its own, so it comes after the items that make entering easier.

### 6. Challenge rounds with deadlines

- **What:** a few weeks on one question with no rule change, such as "the best `general` entry on a family" or "the first entry of a family listed as absent above". It closes with a fieldnote that summarises what was filed.
- **Trusted paths:** none, unless the board shows a banner, which touches `site/`.
- **Mission:** a round is an announcement; tasks and ranking stay as they are.
- **Gaming:** many near-identical pull requests just before the deadline, and pressure on the merge queue, since entries are judged in merge order. `AGENTS.md` already forbids variant series.
- **Cost:** the maintainer's time for each round. The effect is uncertain: the ECDSA.fail note finds that challenge's peak was its launch week, so a round may work as a second launch, or not at all.

### Not recommended

- **Cash prizes:** see `fieldnotes/2026-12-24-lessons-from-ecdsa-fail.md`.
- **Relaxing the exact error, or admitting measurement or mixed-unitary synthesis on existing tasks.** These would change what is measured, and the tasks are frozen.
- **Raising caps on frozen tasks.** A change needs a new id. For a new task or family, calibrate the gate cap so that a default public-compiler run fits. On the Hubbard family at 10 qubits that needed up to 477,200 gates against 400,000. The review of new tasks covers this.

## What would make a retry worthwhile

- **Count again** when the open-problems page and the invitations have been out for a few weeks, with the same script: entries, authors and frontier points per account.
- **Check the effect of each item on its own.** A rise in authors after outreach says little about the reference lane.
- **Compare the frontier computed here with the board's `leaderboard.json`,** which this note did not read.

## Limits

- The counts are of handles and commits, not people. Whether FarLab is outside the team is not known.
- The frontier was recomputed from the CLI's figures, not read from the board.
- Install time was measured with a warm uv cache, on a machine shared with other jobs.
- The effect of each recommendation is a judgement, not a measurement. Six days of history from two accounts cannot show what draws contributors.
