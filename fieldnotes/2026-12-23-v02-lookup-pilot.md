---
title: "v0.2 lookup pilot: no room to improve on the published lookup, so the board does not open"
date: 2026-12-23
author: "@MathysRennela"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
---

## Question

https://github.com/unitaryfoundation/synthesis-challenge/issues/55 opens a lookup (QROM) board only if a pilot shows room to improve on the published circuits. `fieldnotes/2026-12-22-v02-register-wide-erasure-spike.md` made the published lookup of Berry et al. (arXiv:1902.02134) checkable at 101,475 words. This pilot asks whether anything beats it on the figures the board would rank: AND count, AND depth and ancillas. The code is `spikes/lookup_pilot.py` and the tests are `tests/test_lookup_pilot.py`.

## Setup

- **Tables:** 1,000 words of 8 bits, and 101,475 words of 32 bits, the length of the FeMoco table. The words are pseudorandom.
- **Published circuits:** the lookup of `spikes/erasure.py` over its two block sizes, 2^s words per loaded block and 2^s_erase entries per block of the fixup lookup. With s = 0 it is plain unary iteration.
- **Parallel circuits:** the same lookup with the load split into 2^p parts that run at the same time, each with its own copy of the index bits and its own block registers. Every controlled swap of a level runs at once. The fixup lookup can also be split into 2^pe parts. The blocks that the other parts leave behind are erased with the rest, by measurement, so they cost no AND.
- **Compressed circuits:** a lookup of a GF(2) basis of the output bits only, with the other bits made from it by CNOTs.
- **AND depth:** the rule the verifier uses for T-depth, with the AND in place of T. An AND moves its qubits one layer past the latest of them. A Clifford gate, or a measured uncomputation, brings its qubits to the latest of their layers. A conditioned Z or CZ also waits for the outcomes it names.
- **Ancillas:** every qubit beyond the index and the output.
- **Check:** every circuit below passed the exact check of `spikes/erasure.py` over every index value: output, clean work qubits and phase. The tests also refuse a flipped fixup bit, a deleted copy gate and a deleted CNOT of the compressed lookup. On a laptop each check at full size took 4 s to 5 minutes.

## Outcome

**AND count.** At 101,475 words the fewest checked ANDs are 4,260, with blocks of 64 for the load and 256 for the fixup. The paper's formulas give 4,255 at the best powers of two. Block sizes that need not be powers of two would allow about 4,209, 1% less. That is out of reach here, because a block is a set of index bits and so has a power-of-two size. At 1,000 words the best is 241 ANDs, against 245 from the formulas.

**The frontier at 101,475 words** (ANDs, AND depth, ancillas):

- published, s = 6, s_erase = 8: 4,260, 4,132, 2,280;
- parallel, s = 6, p = 2: 4,260, 1,045, 10,275;
- parallel, s = 6, p = 4: 4,261, 669, 28,831;
- parallel, s = 6, p = 4, s_erase = 6, pe = 4: 5,260, 299, 28,831;
- parallel, s = 6, p = 6, s_erase = 5, pe = 6: 6,834, 167, 104,975;
- published, s = 5, s_erase = 8: 4,822, 4,694, 1,256;
- published, s = 4, s_erase = 8: 7,482, 7,354, 744;
- unary iteration: 101,483, 101,483, 16.

`spikes/lookup_pilot.py` prints the full list, with the points in between.

**What it shows.**

- **Count:** the published lookup sits at its own formula, and nothing tried does better.
- **Depth:** running the load in parallel cuts depth by a factor of 4 at the same count. Running the fixup in parallel as well takes it to 167, 25 times below the published circuit, for more ANDs and 46 times the ancillas. Both are the usual exchange of space and count for time, with copies of the index and the registers.
- **Ancillas:** fewer ancillas come only from smaller blocks, which the published circuits already cover.

So every point on the frontier is the published circuit with some of four settings changed: the two block sizes, and how many parts load and fix up in parallel. An entry could move along this frontier, but not past it.

## The questions that would have left room

**A better published circuit.** Two recent papers were checked:

- Motlagh and Pocrnic (arXiv:2605.20334) cut the cost of the lookup that borrows dirty qubits. At this table their best is about 7,300 ANDs, above the 4,260 measured here with clean ancillas.
- Khattar and Gidney (arXiv:2407.17966) give no unary iteration below N - 1 ANDs over N items with clean ancillas.

A lookup task on its own also has no other register to borrow dirty qubits from, so dirty-qubit methods don't apply. Neither paper states a lower bound. A board would therefore need a new idea to beat the published circuit, and no candidate is known.

**Structure in the table.** In this construction the words enter only as CNOTs and conditioned Zs. The AND count depends on the number of words and their width, not on their values.

- The one structure tried, output bits that are XORs of other bits, shrinks the lookup to its GF(2) rank. Bits made by CNOTs cost no AND. It passes the check and lowers the count, as the tests show.
- The pinned random table has rank 32 of 32, so it has nothing to remove.
- Structure in a real table makes the same construction smaller and adds no new circuit, so it can be measured when a table is pinned rather than left for entrants.

**The depth rule.** It is the verifier's T-depth rule, so a board would rank in the same order shown here.

**Verdict: fail.**

## Limits

- **Only the methods named above were tried.** Measurements in other bases, and fixups other than a lookup, were not.
- **Times are from a laptop**, not the pinned runner.

## Recommendation

- **Don't open the lookup board.** Close https://github.com/unitaryfoundation/synthesis-challenge/issues/55 with this note, as its own rule asks when the pilot fails.
- **Keep the spikes as they are.** The measured AND and the register-wide erasure stay checked and tested. An evolution board with measured AND is a separate question, as before.
