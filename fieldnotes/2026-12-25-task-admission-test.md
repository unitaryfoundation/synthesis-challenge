---
title: "Which Hamiltonians to add next: an admission test, and the open candidates scored against it"
date: 2026-12-25
author: "@MathysRennela"
agent_model: "Claude Fable 5.2"
agent_harness: "Claude Code"
---

## Question and sources

Should the suite take more Hamiltonians, and which ones, so that the tasks are not repetitive, each can collect entries, and application-oriented readers find them relevant? This note proposes a test for a new task and applies it to the candidates already in the issue tracker. It runs no pilot and changes nothing under `suite/`.

Sources, all read at commit 39de4bc on `main` on 2026-12-25:

- **Entries:** every `submissions/*/submission.json`, grouped by board, with the date each directory was first committed (`git log --diff-filter=A`). A board is a single task or a family. The totals agree with `cli/synth.py tasks --json`.
- **Tasks:** `suite/suite.json`, `TRACKS.md` and the README's section "Tasks at application size".
- **Candidates:** the open issues 281, 303, 308, 309, 332, 339, 340 and 341 of this repository, with their comments, and the fieldnotes cited below.
- **Papers:** arXiv ids are quoted from those issues and notes. None was rechecked for this note.

## Outcome

- **Yes, add tasks, but few and chosen by what they rank.** A new name on a familiar structure does not diversify: 8 of the 13 boards are already a Heisenberg or Hubbard model in one dimension.
- **A new Hamiltonian does not bring entries by itself.** The seven boards opened between 22 and 25 December hold 7 of the 46 entries that are not baselines. The five scored tasks of v0.1 hold the other 39.
- **Entries and relevance sit on different boards.** The small simulated tasks collect the entries, and the 100-qubit tasks carry the relevance. So a new model should come as a pair: a small simulated board and a 100-qubit sibling.
- **A test of four questions** is proposed below: a new lever, a published reference, room with a way in, and cost.
- **Against that test,** one two-dimensional fermionic task comes first, chosen between the square lattice of issue 339 and the honeycomb of issue 332 after the honeycomb's pilot. The small bosonic task of issue 308 is second. The truncated Schwinger task of issue 341 passes on audience only.
- **Certified local blocks (issue 340) should land before any further 100-qubit board,** since they change what every such board ranks.

## What the board holds today

82 entries on 13 boards: 36 baselines and 46 others. @MathysRennela is an author of 79 and @FarLab of 3.

| Board | Model | Check | Opened | Entries | Not baselines | Authors |
|---|---|---|---|---:|---:|---:|
| H₂ (smoke) | molecule | simulated | 19 Dec | 2 | 0 | 1 |
| H₄ chain | molecule | simulated | 19 Dec | 7 | 6 | 1 |
| LiH, controlled | molecule | simulated | 19 Dec | 10 | 8 | 2 |
| Stretched N₂ | molecule | simulated | 24 Dec | 5 | 1 | 1 |
| Hubbard 2×2 | Hubbard, a 4-site ring | simulated | 19 Dec | 12 | 10 | 2 |
| Hubbard 1×4, controlled | Hubbard, 1D | simulated | 19 Dec | 12 | 9 | 2 |
| Heisenberg 10q | Heisenberg, 1D | simulated | 19 Dec | 7 | 6 | 1 |
| Heisenberg family | Heisenberg, 1D | simulated | 22 Dec | 12 | 3 | 1 |
| Hubbard family | Hubbard, 1D | simulated | 23 Dec | 8 | 2 | 1 |
| Heisenberg chain, 100q | Heisenberg, 1D | bound | 23 Dec | 3 | 1 | 1 |
| Hubbard chain, 100q | Hubbard, 1D | bound | 23 Dec | 2 | 0 | 1 |
| Heisenberg ring, 100q | Heisenberg, 1D | bound | 25 Dec | 1 | 0 | 1 |
| Ising 10×10, 100q | Ising, 2D | bound | 25 Dec | 1 | 0 | 1 |

"Opened" is the date of the board's first committed entry.

- **By model:** four Heisenberg boards, four Hubbard boards, four molecules and one Ising lattice. All eight Heisenberg and Hubbard boards are one-dimensional: `TRACKS.md` says of Hubbard 2×2 that "nothing genuinely two-dimensional is tested".
- **Where the entries are:** the five scored tasks of v0.1 hold 39 of the 46 entries that are not baselines. The four 100-qubit boards hold 1.
- **Where the second author is:** Hubbard 2×2, Hubbard 1×4 and LiH. Each has a structural shortcut that a product formula over Pauli strings misses: a fermionic Fourier transform, a sine transform, an orbital rotation (`fieldnotes/2026-12-24-entry-diversity.md`).
- **Filing has moved on, not grown.** No entry has been added to a v0.1 task since 23 December. `fieldnotes/2026-12-24-baseline-headroom.md` calls three of them saturated at their structure.
- **Boards grow faster than entries.** Seven boards opened in four days. The open issues read here would add up to seven more: issues 339, 332, 341, 308, 309, 281 and 303.

## What each board ranks

From the section "What each task tests" of `TRACKS.md`:

- **Many terms of spread sizes:** H₄ and N₂. Multirate formulas, grouping, paired rotations.
- **A controlled block:** LiH and Hubbard 1×4. Scheduling on the control qubit.
- **A free-fermion basis change:** Hubbard 2×2 and 1×4.
- **Formula, term order and words without ancillas:** Heisenberg 10q.
- **One method at several sizes, ancillas against depth:** the two families.
- **Formula, splitting and word precision under a proven bound:** the four 100-qubit boards. On the ring the words weigh as much as the steps. On the Ising lattice word reuse is trivial.

What no board ranks:

- **Jordan-Wigner strings across a two-dimensional lattice:** fermionic swap networks, term ordering, tile and plaquette splittings.
- **Bosonic degrees of freedom:** a split-operator step with a quantum Fourier transform, and the synthesis of a dense diagonal phase.
- **A time-dependent Hamiltonian.**
- **An error target per site,** the regime where low-order formulas do well (issue 281).
- **Qubitization and block encodings,** which the gate set and the 12-qubit limit exclude today.

## The admission test

A candidate task answers four questions in its pilot note, before any suite change.

- **T1, a new lever.** Name one technique or method family that the rules admit and that no present board ranks. The pilot shows it with a measurement. The Schwinger pilot's rule is a usable form: a figure that compares two formulas, groupings or word choices differs by more than 20% from the same figure on the nearest existing board (`fieldnotes/2026-12-25-schwinger-truncated-100q-pilot.md`, M1 to M3).
- **T2, a reference.** Name the paper whose instance this is: Hamiltonian, parameters, time and error. Say whether a fault-tolerant count is published for it. "The problem class of a paper, not its instance", as for the Ising lattice, counts as a weaker pass and is stated as such in the task's description.
- **T3, room and a way in.** The baselines leave a measured gap, and a newcomer can start:
  - on a simulated task, a `general` recipe from `research/kit/` runs on it and the note gives its figure next to the baseline's, as `fieldnotes/2026-12-24-baseline-headroom.md` does;
  - on a 100-qubit task, at least two formula families fit under the work cap, so that the task does not rank one family against itself.
- **T4, cost.** The count of baselines to seed, the minutes added to the board job, and the trusted paths touched. `fieldnotes/2026-12-24-relevance-and-scale.md` put a full re-verify at about 13 of the job's 30 minutes on 24 December.

A candidate that fails T1 can still be admitted for T2 alone, as a task for a new audience. The note then says so, and the task counts against the limit on new boards below.

## The candidates against the test

Figures are those of the issues and of the pilots they cite.

| Candidate | T1, new lever | T2, reference | T3, room | Status |
|---|---|---|---|---|
| 2D Hubbard, 10 × 5 sites (issue 339) | yes: Jordan-Wigner strings in 2D | the model of Campbell (arXiv:2012.09238), not an instance | weak: Suzuki 4 takes 82% of the work cap | pilot go, maintainer's first choice |
| Honeycomb Hubbard, 50 sites (issue 332) | the same lever | Bay-Smidt et al. (arXiv:2501.10314), with published T-counts at U = 4, on periodic lattices | expected better: a subset of the terms above, three colours instead of four | pilot not run |
| Truncated Schwinger, 100q (issue 341) | no, by its own pilot | Farrell et al. (arXiv:2401.08044) at 112 qubits, no fault-tolerant count | 22% to 41% of the cap, two formulas fit | pilot go |
| Small bosonic task (issue 308) | yes: split-operator and diagonal-phase methods | papers for the model, the digitization is the search's own | not measured. The time may be too short | pilot not run |
| Driven Heisenberg chain (issue 309) | yes, if it does not collapse to piecewise formulas | Casares et al. (arXiv:2403.13889), without pinned phases and frequencies | not measured | needs a trusted integrator |
| Error per site on a 100q task (issue 281) | yes: the low-order regime | Campbell's target of 0.0051 L² | one task file and baselines | a decision, tied to issue 241 |
| Physical sector only (issue 303) | yes: sector-aware compilation | the usual phase-estimation setting | not measured | a decision |

Readings:

- **Issues 339 and 332 compete for one place.** Both are the board's first two-dimensional fermionic task. Two of them would repeat each other as the chains do.
  - The square lattice has a go, but at 82% of the cap its own issue warns that the present cap "would rank Suzuki-like formulas only". That fails T3 as written.
  - The honeycomb has the better reference and probably more room, but it has no measurement, and the paper's lattices are periodic where the brick-wall layout of the issue is open.
- **The Schwinger task fails T1.** Its pilot concludes that it "ranks formula choice much as the chains do". Its case is the audience: the first lattice gauge theory at 100 qubits. It is the cheapest candidate, with every field already written down.
- **The bosonic task is the largest gain in methods** and the least certain. It is a small simulated task, the kind that has collected entries.
- **Issues 281 and 303 each copy an existing task under a new error rule.** Issue 303 says itself that a near-duplicate frontier "splits an already thin field".

## Recommendations, in order

- **First: land certified local blocks (issue 340) before any further 100-qubit board.** The pilot measured 49% and 45% fewer T gates on the two chains, and the maintainer has decided to allow up to 50 ancillas. A 100-qubit board opened before that change is opened under a format about to be replaced, and its baselines are seeded twice.
- **Second: one two-dimensional fermionic task, chosen after the honeycomb pilot.** Run the pilot of issue 332 before freezing issue 339. Choose the lattice on two measured points: BM4 as well as Suzuki 4 fits under the calibrated cap, and the coupling is in the range 4 to 12 that `fieldnotes/2026-12-24-relevance-and-scale.md` names as the hard one. If neither lattice lets a second formula fit, calibrate the cap first, as the comment on issue 339 already plans.
- **Third: give the new model a small simulated sibling.** `fieldnotes/2026-12-23-v03-hamiltonian-candidates.md` found that spinless fermions on a 3 × 3 grid fit the caps at 9 qubits and test "Jordan-Wigner strings across a two-dimensional lattice". It is the natural pair of the 100-qubit task, and the kind of board that drew the second author.
- **Fourth: the bosonic pilot of issue 308,** with go/no-go criteria fixed first, and a family time if the spectral rule gives one or two steps.
- **Fifth: the Schwinger task, as an audience task and with its small family.** The builder already gives 6, 8 and 10 qubits. Admit it when a contributor from that field asks for it or files on it, not before.
- **Hold:** a separate task for issue 281, issue 303, and any further chain. If the error per site is wanted, settle it inside the new two-dimensional Hubbard task, whose literature target it is, not in a copy of a chain.

## Improvements suggested

These follow from the counts above. None changes what the board measures.

- **A limit on new boards.** At most two per suite version, and none while a board of the previous version has no settled baseline set and no listed open problem. Seven boards in four days is faster than baselines can be settled or outside entries can arrive.
- **Models come in pairs.** A small simulated board for entries and a 100-qubit sibling for relevance, as the two chains have. The Ising lattice and the ring have no small sibling today. Whether a small Ising grid would rank anything was not measured.
- **Record the test where tasks are proposed.** The section "Adding a task" of `CONTRIBUTING.md` could ask for T1 to T4 in the pilot note. It is prose, in a pull request of its own.
- **Group the board by application area, with one headline task each.** For example spin dynamics (the ring), correlated electrons (the two-dimensional Hubbard task), chemistry (N₂) and, later, gauge theory. The other boards stay as they are, shown as method benchmarks. Tasks are frozen, so this is the way to make thirteen boards read as four questions. It touches `site/`, a trusted path.
- **Ask the people invited which instance they would cost.** `fieldnotes/2026-12-25-tool-author-invitations.md` plans invitations to tool and method authors. All eight issues read here were opened by the maintainer, so relevance has so far been judged from papers. One question in each invitation, "which Hamiltonian, parameters and time would you want on the board", is a cheap check on T2.
- **Count outside accounts per board, apart from the maintainer's entries.** With one account filing 79 of 82 entries, entries per board mostly shows where that account worked. The engagement figure that matters is the number of distinct outside accounts per board, counted again some weeks after the invitations.
- **Write "class, not instance" consistently.** The Ising task's description already does. The same sentence should be in every new task that passes T2 in the weaker form, so that an application reader is not led to compare figures that do not compare.

## What this does not show

- No pilot was run and no cap was calibrated. Every figure for a candidate is quoted from its issue or its pilot note.
- The board is six days old and two accounts have filed. Nothing here measures what draws contributors. The reading that small simulated tasks collect entries rests on where one account filed and on three entries by a second.
- "Opened" is the date of a board's first entry, so the older boards have had more time. The comparison of 39 entries against 7 is not corrected for that.
- The levers are those `TRACKS.md` describes. No entry was re-read to check what it used.
- The threshold of 20% in T1 and the limit of two boards per version are judgements, not measurements.
- Whether the honeycomb lattice fits the cap, with either boundary, is an expectation of issue 332, not a result.

## What would make a retry worthwhile

- **The honeycomb pilot of issue 332,** with the work of Suzuki 4 and BM4 at the chosen coupling, next to the same figures for the square lattice.
- **A calibrated work cap** after the block format of issue 340 lands.
- **A second count** of entries and outside accounts per board, some weeks after the invitations go out.
- **An answer from an application group** naming an instance they would cost. It would replace the paper-based reading of T2 for that model.
