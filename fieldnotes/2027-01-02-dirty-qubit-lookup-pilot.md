---
title: "Dirty-qubit lookup pilot (issue 471): nothing beats the published count by 5%, so no board"
date: 2027-01-02
author: "@MathysRennela"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
---

## Question

https://github.com/unitaryfoundation/synthesis-challenge/issues/471 asks whether a lookup (QROM) board with a pinned pool of borrowed dirty qubits would rank anything new. @vprusso decided on 31 December that the real-table half is a no, and that the dirty-qubit half can be piloted. The pilot "fixes in advance a table of 101,475 words of 32 bits and a pinned pool of D pass-through qubits. It is a go only if a checked circuit beats the published dirty-qubit count by at least 5% with the same pool. The check has to hold for every value of the dirty register, phase included." The criteria below were committed before any circuit was measured (commit e5d82eb); the sections after them were added once the measurements were in.

## Criteria, fixed before measuring

**The table.** 101,475 words of 32 bits, the FeMoco table length of `fieldnotes/2026-12-23-v02-lookup-pilot.md`, pseudorandom as there: `numpy.random.default_rng(55).integers(0, 2**32, 101_475)`. The address has 17 bits, and the domain is addresses 0 to 101,474. @vprusso's comment gives the reason values do not matter: in these lookups the words enter only as CNOTs and conditioned Zs.

**The pool.** D = 2,016 dirty qubits. That is b(λ − 1) at b = 32 and λ = 64, the pool of the published construction at its best power-of-two block size. A circuit may also use at most C = 64 clean ancillas beyond the 17 address and 32 output qubits. Without a clean budget the clean-ancilla lookup (4,260 ANDs with 2,280 clean ancillas) would win trivially.

**The published reference.** Motlagh and Pocrnic, "Halving the cost of QROM" (arXiv:2605.20334), give SelectCopy with b(λ − 1) dirty qubits at 2N/λ + 2b(λ − 1) + 2λ − 6 Toffolis. Their family over α, whose dirty count is bλ − b/α, does no better at this size and pool. Taking the smallest value over every integer λ with b(λ − 1) ≤ 2,016, and 2⌈N/λ⌉ for 2N/λ, gives:

- R = 7,250 at λ = 55, which is the reference;
- 7,326 at λ = 64, the best power of two.

A Toffoli counts as one AND, with its uncomputation measured (AND_UNC).

**Go** if, and only if, a circuit passes the spike checker of this pilot (below), on every address and every value of the dirty register with phase included, uses at most D dirty and C clean qubits, and has at most 0.95 R = **6,887 ANDs**.

**Conditions on the reference and the checker.** Both must hold before any count is read:

- **The reference is built and checked.** Motlagh and Pocrnic's SelectCopy is built at this size and pool and checked. Its AND count must be within 1% of its formula. If it is not, the reference is investigated and the verdict waits.
- **The checker agrees with the merged one.** On small instances within the caps of `verify/arithmetic.py`, where both apply (no measurements), the spike checker and `verify/arithmetic.py` disagree on no circuit: random circuits, the constructions, and single-gate defects of them.
- **The checker agrees with a dense state vector.** On tiny instances, every circuit the spike checker accepts reproduces the ideal state. The state is a random superposition of address and dirty register, with the dirty register entangled with an outside qubit. Every measurement branch must agree, up to one global phase per branch.

**The clean reference**, reported and not ranked against: Berry et al. (arXiv:1902.02134), the measured-erasure lookup of `spikes/erasure.py` with blocks of 64 and 256. That note measured it at 4,260 ANDs. It is checked again in the spike checker.

**Also reported, not part of the verdict:**

- AND depth, by the rule of `spikes/lookup_pilot.py`;
- a second pool, D = 992 (λ = 32, reference 8,386);
- the FeMoco one-body table of `suite/generate/qrom_tables.py` (1,485 words of 16 bits);
- a pseudorandom table of the same size, for contrast.

**The admission test** (`fieldnotes/2026-12-25-task-admission-test.md`). T1 is passed by @vprusso's reading: no board ranks borrowing. A go would then also need T3. The note would state the room a newcomer has, and the start a published construction gives. It would also state T4, the check's cost at full size.

**If no-go:** the note names the conditions under which a retry is worth it.

## The checker

`verify/arithmetic.py` checks a dirty register by running every dirty value, so it caps address plus dirty bits at 20. At 101,475 words that leaves 3 dirty qubits, against the 2,016 the published circuit borrows. As @vprusso's comment asks, the check for this pilot lives in `spikes/`:

- **`spikes/dirty_check.py`** keeps each dirty bit as a symbol. Every qubit holds a function of the address and the dirty value, stored as its algebraic normal form in the dirty bits, one address bitset per term. The form is unique, so the conditions of `verify/arithmetic.py` become exact comparisons:
  - every AND target is 0 and every AND_UNC target equals its AND, for every (address, dirty value);
  - address and dirty qubits come back, clean qubits come back to 0, and the output is independent of the dirty value;
  - every phase, on every measurement outcome, is constant in (address, dirty value).
- **Measured erasure** uses the ops of `spikes/erasure.py` (MX, Z_IF, CZ_IF), and a measured dirty qubit is refused.
- **Cross-checks** are in `tests/test_dirty_check_spike.py`; every one holds:
  - **Against the merged checker, on 3,020 circuits, with no disagreement.** 2,400 are random circuits in the style of `tests/test_arithmetic_qrom.py` and single-gate defects of them. 620 are the three dirty constructions below at 5 to 7 address bits, their wrong-table runs and 600 of their single-gate defects, of which the merged checker refused 582.
  - **Against a dense state vector.** The state is a random superposition of address and dirty register, with the dirty register entangled with an outside qubit, and several measurement branches are run per circuit. Covered are the three dirty constructions, the measured-erasure lookup, and ten phase cases that the merged format cannot write: a measured copy of a dirty bit fixed and not fixed, a fix on the wrong bit, Z and CZ on dirty bits, and a global phase. The dense verdict matches the spike checker's on each.
- **At full size** it refuses three single defects of SelectCopy: a copy Toffoli deleted, an unload CNOT deleted and a Z on a dirty qubit.
- **Cost:** each full-size check took 12 to 19 s, with about 3.3 million ops. One process running all six peaked at 1.4 GB.

## Candidates

All in `spikes/dirty_lookup.py`; the measurements are in `spikes/dirty_lookup_results.json`. Every one below passed the check.

- **Clean reference:** Berry et al. (arXiv:1902.02134), the measured-erasure lookup of `spikes/erasure.py`, blocks of 64 and 256.
- **SelectCopy**, Motlagh and Pocrnic (arXiv:2605.20334, read on arXiv on 2 January 2027), with b(λ − 1) dirty qubits. Load, copy under a one-hot iteration over the low address bits, unload, copy again.
- **SelectCopy with kept flags**, this pilot's variant. The one-hot flags of the low address bits are computed once, with `erasure.unary`, and kept over both copies, so that iteration is paid once. It needs λ more clean qubits.
- **Dirty SelectSwap**, the earlier construction with bλ dirty qubits that Motlagh and Pocrnic improve on. It is Low, Kliuchnikov and Schaeffer (arXiv:1812.00954); its count of 2N/λ + 4b(λ − 1) is the one Motlagh and Pocrnic quote.

Khattar and Gidney (arXiv:2407.17966, read on arXiv the same day) give unary iteration over N items in 1.25N Toffolis with n dirty ancillas. That is a whole lookup at one item per leaf, far above these block lookups at this size, so it was not built.

## Outcome

**At 101,475 words of 32 bits** (ANDs, AND depth, clean ancillas, dirty qubits; formula in brackets):

| Circuit | λ | ANDs | AND depth | clean | dirty |
|---|---:|---:|---:|---:|---:|
| clean, Berry et al. | 64, erase 256 | 4,260 | 4,132 | 2,280 | 0 |
| SelectCopy | 64 | 7,336 (7,326) | 7,336 | 11 | 2,016 |
| SelectCopy, kept flags | 64 | 7,274 | 7,202 | **75** | 2,016 |
| SelectCopy | 32 | 8,396 (8,386) | 8,396 | 12 | 992 |
| SelectCopy, kept flags | 32 | 8,366 | 8,325 | 44 | 992 |
| dirty SelectSwap | 32 | 10,320 (10,312) | 10,298 | 12 | 1,024 |

- **The reference reproduces.** The built SelectCopy is 10 ANDs (0.14%) above its formula: this unary iteration spends one or two ANDs more than the paper counts. The clean lookup gives 4,260 again, as `fieldnotes/2026-12-23-v02-lookup-pilot.md` measured.
- **The best circuit in the pool is 7,274 ANDs,** the kept-flags variant. That is 0.3% above R and 0.8% below the built SelectCopy. It also uses 75 clean qubits, over the budget of 64. Within the budget the best is SelectCopy itself, at 7,336.
- **The go line is 6,887.** No circuit comes within 5% of it.

**Smaller tables** (1,485 words of 16 bits over 11 address bits; the FeMoco one-body table of `suite/generate/qrom_tables.py` and a pseudorandom table of the same size):

- both tables give the same counts, as the construction predicts: SelectCopy 846, 610 and 696 ANDs at λ = 4, 8 and 16 (formulas 842, 606, 692); dirty SelectSwap 822 at λ = 8 (820); clean 376;
- the structured table changes only the number of CNOTs, 17,031 against 24,921 ops at λ = 4.

**Why nothing gets near 5%.** With D dirty qubits and the output as register 0, every lookup tried:

- loads the table twice through the dirty registers and copies from them twice;
- a load costs about N/λ ANDs and a copy b(λ − 1);
- so the count is at least about 2N/λ + 2b(λ − 1), which at the best integer λ (55) is 7,146, 1.4% below R;
- the rest of R is the one-hot iterations, which the kept-flags variant halves.

The levers looked at without a circuit, and what each could give:

- **Non-power-of-two λ:** R itself, at λ = 55, is 1% below the best power of two, and it needs an address split that is not a set of bits.
- **Motlagh and Pocrnic's family over α:** it lowers the load's factor from 2 towards 1 + 1/b, but at this size its other terms rise more. The best other member is 7,964 at α = 2, λ = 32.
- **Measured erasure of the dirty registers:** not allowed, since a measured borrowed qubit is not given back.
- **One copy instead of two:** the two copies differ by exactly the table, so replacing them with one would itself be a lookup.
- **Clean blocks inside the budget:** 64 clean qubits hold two words, too few to change the count.

**Verdict: no-go.** No checked circuit is 5% below the published dirty-qubit count with the same pool. The frontier is Motlagh and Pocrnic's SelectCopy with its block size as the knob, as the clean lookup was Berry et al.'s in the pilot of 23 December.

## The admission test

- **T1:** passed, by @vprusso's reading. No board ranks borrowing.
- **T3:** fails. The room below the published construction is at most about 2% by the argument above, and the one variant found (0.8%) is a bookkeeping change. An entrant could move along λ and the clean budget, but not past the published circuit.
- **T4, had it passed:** the verifier caps a dirty register at 20 address plus dirty bits, so a board at this size would need the symbolic check in `verify/`, a trusted change. At full size it checks one entry in under 20 s.

## Retry conditions

A retry is worth it if any of these holds:

- a published or proposed dirty-qubit lookup counts at most 6,887 at this size with at most 2,016 dirty and 64 clean qubits;
- a lower bound argument shows the double load and copy is not forced;
- the question changes, for example a pool smaller than b(λ − 1) at the best λ, where the family over α trades differently. That would be a new pilot with criteria fixed first.

## Limits

- **Only the constructions named above were built.** Measurements in other bases, fixups other than a lookup, and the α > 1 members of Motlagh and Pocrnic's family were not built. Those figures are their formulas, read from the paper's HTML on arXiv.
- **The clean budget of 64 was fixed before measuring.** The kept-flags variant would fit a budget of 75.
- **The spike checker is not the verifier.** It is tested against it and against dense state vectors, but it has not been reviewed as trusted code.
- **Times are from this machine,** not the pinned runner.

## Recommendation

- **Don't open a dirty-qubit lookup board.** Record this outcome on https://github.com/unitaryfoundation/synthesis-challenge/issues/471.
- **Leave the verifier as it is.** https://github.com/unitaryfoundation/synthesis-challenge/issues/661's move of the check into `verify/` waited for a go, so it waits on.
- **Keep the spikes and their tests,** so that a retry starts from a checked reference.
