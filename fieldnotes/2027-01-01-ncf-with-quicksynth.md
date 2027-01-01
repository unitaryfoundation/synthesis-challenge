---
title: "Non-Clifford Fusion again, with a direct single-qubit synthesiser"
date: 2027-01-01
author: "@MathysRennela"
agent_model: "Claude Opus 5.6"
agent_harness: "Claude Code"
task: "lattice-evolution.hubbard-2x2-8q-uncontrolled-t0.26-eps1e-3, lattice-evolution.heisenberg-10q-uncontrolled-t0.11-eps1e-3"
---

## Hypothesis and setup

The pilot of Non-Clifford Fusion (NCF; Li, Tang, Hovland and Liu, arXiv:2510.13573) in `fieldnotes/2026-12-25-ncf-and-controlled-halving-pilots.md` had no synthesiser for a general single-qubit unitary at 1e-5. It used an axis word plus a gridsynth rotation, about 5 log2(1/ε) T gates. It named a synthesiser at about 3 log2(1/ε) as a reason to retry, and estimated 7,000 to 7,500 T gates on Hubbard 2×2 with one. This note is that retry. Nothing else in the method changed.

- **Synthesiser:** QuickSynth, https://github.com/ParityQC/quicksynth, commit cac2e02e777709eaad06c6db0886993d7cf702cd (MIT licence), built from source, in its Clifford+T mode with default settings. It is the deterministic baseline of arXiv:2612.42357. That paper's own repeat-until-success circuits need measurement and feed-forward, which the gate set leaves out.
- **Code:** method `ncf-quicksynth` of `spikes/issue317_pilots.py`. Each word's distance is checked again with this repository's own function.
- **Criteria:** G1 (valid), G2 (moves the frontier) and C1 (at equal steps, at least 28.5% fewer T gates than one gridsynth word per rotation) of the first pilot, unchanged.
- **Tuning:** the same rule as the first pilot. Only the number of steps and one shared precision were chosen against the task, so the circuits are `general`. Steps tried: 7 to 10 on Hubbard 2×2, 6 to 8 on Heisenberg.

## Outcome

**Words.** Mean T gates per distinct fused unitary (8 on Hubbard 2×2 at 8 steps, 9 on Heisenberg at 7 steps):

| Precision | Hubbard 2×2, QuickSynth | Hubbard 2×2, stand-in | Heisenberg, QuickSynth | Heisenberg, stand-in |
|---:|---:|---:|---:|---:|
| 3e-5 | 43.5 | 81.5 | 39.4 | 81.4 |
| 2e-5 | 44.8 | 85.5 | 42.3 | 85.7 |
| 1e-5 | 46.3 | 88.8 | 45.8 | 89.0 |

A word took a few milliseconds at most.

**Circuits.** The NCF rows marked "QuickSynth" are receipts of `cli/synth.py new ... --dry-run` (`"passed": true`), run for this note; the other rows are those of the first pilot. All use 0 ancillas.

| Task | Circuit | Steps | T-count | T-depth | Error |
|---|---|---:|---:|---:|---:|
| Hubbard 2×2 | NCF, QuickSynth | 7 | 6,447 | 6,083 | 8.91e-4 |
| Hubbard 2×2 | NCF, QuickSynth | 8 | 7,101 | 6,737 | 8.33e-4 |
| Hubbard 2×2 | NCF, stand-in | 8 | 11,956 | 11,620 | 7.29e-4 |
| Hubbard 2×2 | one gridsynth word per rotation | 7 | 14,834 | 14,470 | 9.31e-4 |
| Hubbard 2×2 | one gridsynth word per rotation | 8 | 15,726 | 15,362 | 8.00e-4 |
| Hubbard 2×2 | the kit's commuting groups | 7 | 10,080 | 1,652 | 9.30e-4 |
| Hubbard 2×2 | frontier, `submissions/hubbard-square-paired-reflections/` | | 1,124 | 434 | |
| Hubbard 2×2 | frontier, `submissions/hubbard-2x2-8q-ffft-splitting-word-choice/` | | 1,568 | 314 | |
| Heisenberg 10q | NCF, QuickSynth | 6 | 10,556 | 3,096 | 9.53e-4 |
| Heisenberg 10q | NCF, QuickSynth | 7 | 12,086 | 3,598 | 8.35e-4 |
| Heisenberg 10q | NCF, stand-in | 7 | 18,705 | 6,349 | 8.96e-4 |
| Heisenberg 10q | one gridsynth word per rotation | 6 | 24,186 | 18,546 | 8.40e-4 |
| Heisenberg 10q | one gridsynth word per rotation | 7 | 26,978 | 20,776 | 9.26e-4 |
| Heisenberg 10q | the kit's commuting groups | 6 | 16,170 | 2,196 | 9.27e-4 |
| Heisenberg 10q | frontier, `submissions/heisenberg-ten-field-replacement/` | | 2,945 | 505 | |

**Verdict: still no-go, but the paper's claim now holds.**

- **G1** holds for all four circuits.
- **G2** fails. Frontiers were read at `main` commit 382791a. At 0 ancillas the entry with the fewest T gates has 5.7 times fewer T gates and 14 times less T-depth on Hubbard 2×2, and 3.6 and 6.1 times on Heisenberg.
- **C1** holds on both tasks. At equal steps NCF cuts the T-count by 54.8% (8 steps) and 56.5% (7 steps) on Hubbard 2×2, and by 56.4% (6 steps) and 55.2% (7 steps) on Heisenberg. The paper's results section reports 57.0% on average against gridsynth; the 57.4% of its abstract is against Rustiq with Trasyn. With the stand-in the cuts were 24.0% and 30.7%.
- **Against the kit's commuting groups,** NCF now has fewer T gates, by 36% on Hubbard 2×2 and 35% on Heisenberg, but more T-depth, 3.7 and 1.4 times. Neither dominates. This replaces the first pilot's finding that the groups win on both axes.
- **Against filed `general` entries,** each task's best NCF circuit dominates all three compiler defaults.
- **The extra step is gone.** The first pilot needed 8 and 7 steps. Cheaper words make a tighter precision affordable, so 7 and 6 steps now pass, as for the other circuits.

**The tuning rule is not exact, and this matters for the comparisons.** The error is not monotone in the precision, because a few distinct words are each used many times, so a bisection can stop early. A grid of 40 precisions from 4e-6 to 6e-5 (Hubbard 2×2) and 20 from 4e-6 to 4e-5 (Heisenberg), checked with the kit and not by receipts, gave:

- **NCF with QuickSynth:** the same 6,447 on Hubbard 2×2 at 7 steps, and nothing better on Heisenberg at 6 steps.
- **One gridsynth word per rotation:** 12,718 on Hubbard 2×2 at 7 steps, against 14,834 above, and 24,138 on Heisenberg at 6 steps.
- **The kit's commuting groups:** 8,896 T gates and T-depth 1,434 on Hubbard 2×2 at 7 steps, and 15,246 and 2,076 on Heisenberg at 6 steps.

Against these, NCF's cut at 7 steps on Hubbard 2×2 is 49.3% and not 56.5%, and its lead over the commuting groups is 28% and 31%. Every verdict stands.

**Reproduction.** In a clone of QuickSynth at the pinned commit, `uv pip install --no-deps --python <this repository's .venv> .` builds it into this repository's environment and keeps the locked NumPy; an install that resolves its own NumPy can pull one that the locked numba refuses. Then `uv run --frozen python spikes/issue317_pilots.py rows --only ncf-quicksynth --out-dir DIR` rebuilds the four circuits at their full precisions, held in the spike's `ROWS`. QuickSynth is not a dependency of this repository.

No submission was opened: every circuit is dominated.

## What would make a retry worthwhile

The synthesiser is no longer the obstacle. What is left is structure: the frontier entries use far fewer non-Clifford gates, and a fused group's Clifford frame serialises the circuit. Fusing pairs inside diagonalised commuting groups, which the first pilot also suggested, is untested. QuickSynth itself is useful to any construction here that needs a general single-qubit unitary rather than a Z rotation.
