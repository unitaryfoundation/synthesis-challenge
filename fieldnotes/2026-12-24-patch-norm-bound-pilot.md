---
title: "Patch spectral norms cut the certified bound 2.9 to 4.6 times on the 100-qubit chains, a go for #276; at expansion order 4, 2D Hubbard at 100 qubits fits the present cap and 2D Heisenberg does not"
date: 2026-12-24
author: "@MathysRennela"
task: "lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3, lattice-evolution.hubbard-chain-100q-t0.97-eps1e-3"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
---

## Questions

- https://github.com/unitaryfoundation/synthesis-challenge/issues/276: is a bound that sums exact spectral norms of patches of at most about 10 qubits much tighter than the Pauli-coefficient sum of `verify/certified.py` on the two 100-qubit tasks, at what cost, and can a trusted verifier check it exactly or with certified arithmetic?
- https://github.com/unitaryfoundation/synthesis-challenge/issues/277: can the bound be computed for 2D Heisenberg (10 x 10) and 2D Hubbard (10 x 5 sites) at 100 qubits within the board's caps, for fourth-order formulas, with either norm?

## Criteria, committed before any measurement

Known by then: `fieldnotes/2026-12-22-provable-error-bounds.md`, `fieldnotes/2026-12-24-relevance-and-scale.md` (including its work units for 2D lattices at expansion orders 5 and 6) and the five committed entries of the two 100-qubit tasks. Nothing about the patch norm had been computed.

**The patch norm.** Each operator the bound takes a norm of (each row X_m and each remainder piece of `formula_rows`) is split as a sum of patch operators: every Pauli string is shared equally among the windows of a fixed family (contiguous runs of w qubits on a chain, rectangles of sites on a grid) that contain its support, and a string no window contains keeps its absolute coefficient. The norm is the sum of the spectral norms of the patch operators plus those coefficients. By the triangle inequality it is at least the spectral norm, and it is never more than the Pauli norm. Window widths w from 4 to 10 qubits are tried.

**#276 is a go only if all of these hold.**

- **G1, soundness.** On every small system checked by dense simulation (chains and 2D lattices of at most 12 qubits, several step counts), the new bound is at least the exact formula error, and each patch norm is at least the exact spectral norm of the operator it replaces. A single violation is a no-go.
- **G2, tightening.** On at least one of the two 100-qubit tasks, the steps a committed fourth-order entry needs for its formula bound to reach epsilon / 2 fall by at least 10%, or a committed entry would pass with at least one step fewer at its own word error per step.
- **G3, cost.** On every committed entry of the two tasks, the new bound, its rigorous rounding allowance included, takes at most three times the current bound's time on this machine and at most 2 GB of peak memory, single process.
- **G4, rigour.** The floating-point spectral norms can be replaced by proven upper bounds using only what the verifier already depends on (the standard library, numpy and scipy), with the overhead counted in G3.

**#277 is a go only if this holds**, for a fourth-order Suzuki formula over commuting groups on Heisenberg 10 x 10 (t = 0.4) or Hubbard 10 x 5 sites (t = 0.97): at some expansion order of at least 4, the bound takes at most 60,000,000 units of work (the present cap), or at most 120,000,000 if its peak memory stays below 4 GB and its time on this machine below five minutes; and the steps it implies at epsilon / 2 are at most a third of the second-order steps already measured (1,229 on Heisenberg, 740 on Hubbard).

These criteria were committed on their own, in the first commit of this note, before any run. They are unchanged.

## Setup

The script is `spikes/patch_norm.py`, tested in `tests/test_patch_norm.py`. It runs the expansion of `verify/certified.py` line for line, calling its `_commutator` and `_add`, with the norm as a parameter; a test checks that with the Pauli norm it returns exactly the verifier's rows.

- **Windows.** On the chains, every run of w consecutive qubits (Jordan-Wigner order for Hubbard, spins of a site adjacent). On spin grids, every translate of rectangles of sites of at most 9 qubits: 2 x 3, 3 x 2, 2 x 4, 4 x 2 and 3 x 3 where they fit (2 x 2, 2 x 3 and 3 x 2 on the 3 x 3 grid). On the Hubbard grid, runs of qubits in Jordan-Wigner order as on the chain. A string shared by k windows puts c / k in each.
- **Rigour.** Each window's spectral norm comes from numpy's `eigh`, then a proven upper bound replaces it (`rigorous_norm`): with R = M Q - Q Lambda and G = Q*Q - I computed in floating point, ||M|| <= (sqrt(1 + ||G||) max|lambda| + ||R||) / sqrt(1 - ||G||), where ||R|| and ||G|| are bounded by Frobenius norms of the computed matrices plus the standard bound on the rounding of each product (2 gamma_{N+4} times the product of absolute values). The rounding of building M is bounded by its row sums. On every window this added at most about 1e-12 of the norm. The proof is written in the function's docstring; nobody else has checked it.
- **Steps.** The rows of the committed entry, at its own step count r0, are rescaled to r steps (row m goes as (r0 / r)^(m+1)). Two step counts are reported: the fewest with the formula bound at most epsilon / 2, as in `spikes/relevance_scale.py`, and the fewest with formula bound plus the entry's own word error per step at most epsilon, the word error per step held fixed.
- **Exact error.** Up to 10 qubits, ||S^r - e^{-iHt}|| from dense matrices, and every patch norm compared with the dense spectral norm of the operator it replaces. At 12 qubits, the matrix-free Lanczos estimate of `spikes/relevance_scale.py`, with a 1% margin required because a Ritz value can sit below the true norm.
- **Machine.** One process, one BLAS thread, on a shared 8-core machine with a load average of 20 to 35. Times are only relative; work units are exact.

## 276: results

### Soundness (G1)

No violation. At every step count checked (from 1 to the fewest the exact error needs, except where listed), the new bound was above the exact error, and every patch norm was above the dense spectral norm of its operator (about 120 to 200 operators per model up to 10 qubits).

- **Heisenberg chain, 8 qubits, w = 6:** the new bound is 11 to 29 times the exact error at r = 1 to 3, the old one 42 to 98 times. Steps to epsilon / 2: exact 3, new 5, old 7. The leading row has Pauli norm 260.3, patch norm 58.1 and full spectral norm 45.0.
- **Heisenberg chain, 10 qubits, w = 8:** 4.5 to 20 times at r = 1, 2 and 5, against 28 to 114.
- **Heisenberg chain, 12 qubits, w = 8 (Lanczos):** 5.7 to 20 times at r = 1 to 4, against 35 to 116. Steps: exact 4, new 5, old 8.
- **Hubbard chain, 8 qubits (4 sites), w = 6:** 13 to 30 times at r = 1 to 4, against 29 to 60. Steps: exact 4, new 7, old 8. Leading row: Pauli 7.83, patch 3.12, full 2.03.
- **Hubbard chain, 10 qubits, w = 8:** 13 to 26 times at r = 1 to 4, against 48 to 94. Steps: exact 4, new 7, old 9. Leading row: Pauli 13.15, patch 3.39, full 2.79.
- **Hubbard chain, 12 qubits, w = 8 (Lanczos):** 10 to 29 times at r = 1 to 5, against 38 to 99. Steps: exact 5, new 8, old 10.
- **Heisenberg 3 x 3, expansion order 5, windows of at most 6 qubits:** 101 to 252 times at r = 1 to 5, against 181 to 441. Steps: exact 5, new 13, old 15. Leading row: Pauli 4,478, patch 2,182, full 412.
- **Transverse-field Ising 3 x 4, 12 qubits, windows of up to 9 qubits (Lanczos):** 11 to 50 times at r = 1 to 5, against 33 to 131. Steps: exact 5, new 9, old 11. Leading row: Pauli 2,119, patch 716.
- **Heisenberg 3 x 4, 12 qubits, expansion order 5, windows of up to 9 qubits (Lanczos):** 43 to 149 times at r = 1 to 6, against 221 to 733. Steps: exact 6, new 12, old 17. Leading row: Pauli 9,213, patch 1,482.
- **Hubbard 2 x 3 sites, 12 qubits, expansion order 5, runs of 8 qubits in Jordan-Wigner order (Lanczos):** 68 to 128 times at r = 1 to 5, against 114 to 214. Steps: exact 5, new 12, old 14. Leading row: Pauli 55.6, patch 29.4. The hops between rows have Jordan-Wigner strings that few windows contain.

On chains, windows of 8 qubits recover most of what the full spectral norm would give. In 2D the window size matters more: on the 3 x 3 grid, windows of 6 qubits recover a factor of 2 out of 11 in the leading row, while on the 3 x 4 grid windows of 9 qubits recover a factor of 6 and save 5 of 17 steps.

### The committed 100-qubit entries (G2)

Rows patched with windows of 8 qubits, remainder pieces by the Pauli norm. Formula bound at the entry's own steps, old then new; then the steps at epsilon / 2 and at the entry's own word error, old then new:

- **`submissions/baseline-heisenberg-chain-100q-suzuki4-certified/`, 12 steps:** 7.67e-4 to 1.68e-4 (4.58 times). Steps 14 to 10, and 12 to 9.
- **`submissions/baseline-heisenberg-chain-100q-bm4-certified/`, 7 steps:** 5.81e-4 to 1.53e-4 (3.79 times). Steps 8 to 6, and 7 to 6.
- **`submissions/heisenberg-chain-100q-fitted-splitting/`, 6 steps:** 9.27e-4 to 2.54e-4 (3.65 times). Steps 7 to 6, and 6 to 5.
- **`submissions/baseline-hubbard-chain-100q-suzuki4-certified/`, 16 steps:** 7.28e-4 to 1.99e-4 (3.65 times). Steps 18 to 14, and 16 to 12.
- **`submissions/baseline-hubbard-chain-100q-bm4-certified/`, 9 steps:** 8.52e-4 to 2.94e-4 (2.90 times). Steps 11 to 9, and 9 to 8.

So the Suzuki entries would pass with a quarter fewer steps, and so about a quarter fewer T gates, and the others with one step fewer (11% to 17%). The leading row (m = 4) falls 3.7 to 6.7 times; the remainder pieces, still taken by the Pauli norm, then make up 13% to 56% of the new bound.

- **Window width,** on the Heisenberg Suzuki entry, rows only: windows of 4 qubits give 1.44 times (steps 13 and 11), 6 give 3.59 times (11 and 9), 8 give 4.58 times (10 and 9), and 10 (every second start) give 4.82 times (10 and 9). The norms took 1 s, 3 s, 22 s and 487 s. Width 8 is where the gain stops paying.

- **Remainder pieces patched too** (windows of 8 every 4 qubits), on the Hubbard BM4 entry: the bound falls to 2.58e-4 (3.31 times), steps 11 to 8 and 9 to 7. It cost 292 s of norms on top of a 118 s expansion, against 16 s for the rows alone.

### Cost (G3)

Peak memory was 139 to 161 MB on every entry. With the rows patched, the norms took 15 to 51 s on top of an expansion of 74 to 154 s on this machine: at most 1.44 times the current bound. Patching the remainder pieces as well took 3.5 times the current bound, which fails G3 in this prototype: there are about 200 pieces, and each needs its own matrix and eigenvalue problem per window.

### Rigour (G4)

The window norms are proven upper bounds with numpy alone, at a cost of three matrix products per window, included above. The coefficients are another matter. The verifier computes them in doubles and inflates the result by ROUNDING = 1e-9, which its docstring calls empirical. The same rows in exact rational arithmetic (`python spikes/patch_norm.py exact`, every double of the input taken as exact) agree with the doubles to within 1.5e-15 relative on the 8- and 12-qubit chains, and take 2.7 to 6.3 times as long (13.5 s against 2.3 s on the 12-qubit chain). So a fully proven bound is within reach, at some factor in time, whichever norm is used.

### Verdict on 276: go

G1 to G4 hold for patching the rows. A verifier change would need:

- **Norm.** In `verify/certified.py`, the row norms of `formula_rows` taken by patches: a window family fixed by the task (a new task field, for instance windows of 8 consecutive qubits in the task's qubit order), the equal split above, and `rigorous_norm` or an equivalent proof on each window. Leave the remainder pieces on the Pauli norm until a faster implementation passes the time limit.
- **numpy in the certified path.** `verify/certified.py` is stdlib only today. The verifier already imports numpy for the small tasks, so no new dependency, but the module's promise changes.
- **Proven arithmetic, if wanted.** Either keep the 1e-9 allowance for the coefficients and say so, or compute them in exact rationals (measured above at 2.7 to 6.3 times the time) or with a running error bound.
- **Work units.** The windows' cost counted in the cap: strings placed plus about (2^w)^3 per window. Then recalibrate `max_work` on the pinned runner. Fix BLAS to one thread so that the last bits of a bound do not depend on the runner.
- **Tests and pins.** Tests against dense matrices up to 10 qubits, as in `tests/test_patch_norm.py`, a re-pinned `verify/validator_manifest.json`, and the bound's description in `README.md` and `SUBMIT.md`.
- **Effect on the board.** Every certified entry keeps passing, since the bound only falls. No ranked figure moves, since figures come from the words. The baselines could then be retuned to fewer steps, which is a baseline change with its suite version bump.

## 277: results

All with a fourth-order Suzuki formula over commuting groups (41 factors with five groups), the field draws of `spikes/relevance_scale.py`, and the Pauli norm unless stated.

`fieldnotes/2026-12-24-relevance-and-scale.md` tried expansion orders 5 and 6 only. Order 4, the formula's own order, is much cheaper: the rows X_1 to X_3 vanish, and the whole bound sits in the remainder pieces, each bounded on its own, with no cancellation between factors. It is looser (on 4 x 4, 30 steps at order 4 against 21 at order 5), but it is the order that fits. T gates below are the estimate of `spikes/relevance_scale.py`, 3 log2(1/precision) + 4 a rotation with half of epsilon for the words.

- **Hubbard, 10 x 5 sites (100 qubits), four hopping colours and the on-site term, order 4:** 49,102,862 units, 82% of the present cap; 69 s here and 107 MB. 46 steps at epsilon / 2, about 1.6 x 10^7 T. At order 5 it is over 200,000,000 units.
- **Heisenberg 10 x 10, four bond colours and the field, order 4:** 154,369,462 units; 343 s here and 327 MB. 62 steps, about 3.0 x 10^7 T.
- **Heisenberg 10 x 10, three groups (every XX bond, every YY bond, and ZZ with the field: 21 factors), order 4:** 127,184,526 units; 267 s and 327 MB. 68 steps, about 2.7 x 10^7 T.
- **Smaller grids, for the trend.** Heisenberg 4 x 4: 9.15 million units at order 4 (30 steps) and 59.6 million at order 5 (21 steps); with three groups, 7.58 million (34 steps) and 50.0 million (24 steps). Heisenberg 6 x 6 at order 4: 38.3 million (44 steps), and 31.6 million (48 steps) with three groups.
- **Against second order** (the earlier note: 1,229 steps on Heisenberg and 740 on Hubbard, about 0.6 to 1.4 x 10^8 T), order 4 needs 16 to 20 times fewer steps.

Memory is not what binds: 327 MB at 154 million units. Time is. `suite/suite.json` records that the pinned runner reaches 60 million units in about 42 s against a budget of 300 s, so at that rate 127 to 154 million units would take about 90 to 110 s.

Patch norms do not lower the work here, and in this prototype they cost too much to add. At order 4 every term of the bound is one of 164 remainder pieces, each a 100-qubit operator, so the patch norm needs up to 164 x 334 dense eigenvalue problems of up to 512 x 512 on the 10 x 10 grid. On a 4 x 4 grid, with 22 windows, the patched order-4 bound did not finish within 10 minutes here, and was stopped. The tightening itself is real in 2D (17 steps to 12 on the 3 x 4 grid above); its cost at 100 qubits is what rules it out in this prototype.

### Verdict on 277

Go for 2D Hubbard: 10 x 5 sites at 100 qubits fits the present cap with the present bound, at expansion order 4, using 49 million of the 60 million units, and needs 46 steps where second order needs 740.

No-go for 2D Heisenberg under the criteria committed above: its cheapest grouping needs 127 million units at order 4, 6% over the 120 million they allowed, though it stays within the time and memory they set. A cap of about 160 million units would admit both groupings, and by the runner's rate it should still fit the 300 s budget. Whether to raise the cap is the maintainers' decision, after a calibration on the pinned runner.

The patch norm of #276 does not lower the 2D work; it adds to it. The route the issue names first, computing the commutators of each local patch once with the disorder entering only as coefficients, was not tried.

Two cautions for a Hubbard task. At 82% of the cap, a formula with more factors than five-group Suzuki (Blanes-Moan, for instance) may not fit, so the cap would rank fourth-order Suzuki-like formulas only. And a task needs what `fieldnotes/2026-12-24-relevance-and-scale.md` lists for the Ising lattice: a builder in `suite/generate/build_suite.py`, the task file, baselines, a cap calibration on the pinned runner and a re-pinned manifest.

## What was not verified

- Times come from a heavily loaded shared machine, not the pinned runner. No cap was calibrated.
- The proof in `rigorous_norm` is written out but was not checked by anyone else, and its floating-point error constants are generous rather than tight.
- The 12-qubit exact errors are Lanczos estimates, not dense.
- Only one window family per model and one field draw per disordered model. Windows that follow the structure of each row, or unequal shares, could do better.
- No entry was retuned to the new bound, and no circuit or word was built: the step counts hold the word error per step fixed.
