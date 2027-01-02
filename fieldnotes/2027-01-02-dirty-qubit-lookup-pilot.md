---
title: "Dirty-qubit lookup pilot (issue 471): criteria fixed before measuring"
date: 2027-01-02
author: "@MathysRennela"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
---

## Question

https://github.com/unitaryfoundation/synthesis-challenge/issues/471 asks whether a lookup (QROM) board with a pinned pool of borrowed dirty qubits would rank anything new. @vprusso decided on 31 December that the real-table half is a no, and that the dirty-qubit half can be piloted. The pilot "fixes in advance a table of 101,475 words of 32 bits and a pinned pool of D pass-through qubits. It is a go only if a checked circuit beats the published dirty-qubit count by at least 5% with the same pool. The check has to hold for every value of the dirty register, phase included." This note fixes the criteria before any circuit is measured. The outcome sections are added after measuring.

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
