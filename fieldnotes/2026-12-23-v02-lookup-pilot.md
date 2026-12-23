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
- **Parallel circuits:** the same lookup, with the load split into 2^p parts that run at the same time. Each part has its own copy of the index bits and its own block registers, and every controlled swap of a level runs at once. The blocks the other parts leave behind are erased with the rest, by measurement, so they cost no AND.
- **AND depth:** a convention chosen for this pilot, not the board's. Every qubit has a layer counter. An AND moves its three qubits one past the largest counter among them. A Clifford gate or a measured uncomputation brings its qubits to their largest counter. A conditioned Z or CZ also waits for the outcomes it names.
- **Ancillas:** every qubit beyond the index and the output.
- **Check:** every circuit below passed the exact check of `spikes/erasure.py` over every index value: output, clean work qubits and phase. The tests also refuse a flipped fixup bit and a deleted copy gate. On a laptop, each check at full size took 5 s to 3 minutes.

## Outcome

**AND count.** At 101,475 words the fewest checked ANDs are 4,260, with blocks of 64 for the load and 256 for the fixup. The paper's formulas give 4,255 at the best powers of two. If the block sizes did not have to be powers of two, the formulas would allow about 4,209. That is about 1% less, and these circuits can't use it: a block must be a set of index bits. Nothing tried here does better on count. At 1,000 words the best is 241 ANDs, against 245 from the formulas.

**The frontier at 101,475 words** (ANDs, AND depth, ancillas):

- published, s = 6, s_erase = 8: 4,260, 4,132, 2,280;
- parallel, s = 6, p = 2: 4,260, 1,045, 10,275;
- parallel, s = 6, p = 4: 4,261, 669, 28,831;
- parallel, s = 6, p = 6, s_erase = 9: 4,328, 530, 104,975;
- published, s = 5, s_erase = 8: 4,822, 4,694, 1,256;
- parallel, s = 5, p = 2: 4,822, 1,556, 5,162;
- published, s = 4, s_erase = 8: 7,482, 7,354, 744;
- unary iteration: 101,483, 101,483, 16.

The full list, with the points in between, is printed by `spikes/lookup_pilot.py`.

**What it shows.**

- **Count:** the published lookup sits at its own formula. The only gap left is the 1% that block sizes that are not powers of two would allow, and those don't fit how the index is read.
- **Depth:** parallel loading cuts depth by a factor of 4 for 4.5 times the ancillas, and by 8 for 46 times. That is the usual exchange of space for time. It needs no new idea, only copies of the index and of the registers. After it, the sequential fixup lookup is most of the depth that remains.
- **Ancillas:** fewer ancillas come only from smaller blocks, which the published family already covers.

**So every point on the frontier is the published circuit with one of three knobs turned:** the two block sizes, or how many parts load in parallel. An entry could move along the frontier, but not past it.

**Verdict: fail.**

## Limits

- **Random words.** A real factorization's table has structure, such as repeated or sparse words, and a circuit could use it. Random words leave nothing to exploit, and the board would pin random words until a public FeMoco factorization is pinned.
- **Clean ancillas only.** The paper's versions that borrow dirty qubits trade ancillas for ANDs, and the check does not support them. They are published too, so they would add more of the same frontier, not room past it.
- **One depth convention.** Another convention could order the points differently. It would not make the count any lower.
- **Not tried:** circuits that measure in other bases, or a fixup made of anything other than a lookup.

## Recommendation

- **Don't open the lookup board for v0.2.** Close https://github.com/unitaryfoundation/synthesis-challenge/issues/55 with this note, as its own rule asks when the pilot fails.
- **Reconsider it if a public factorization table is pinned.** Its structure is the one place this pilot leaves room. The check and both spikes already work at that size.
- **Keep the spikes as they are.** The measured AND and the register-wide erasure are still the right gates if the board is reconsidered. An evolution board with measured AND is a separate question, as before.
