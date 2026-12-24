---
title: "v0.3 determinant-loading pilot: no-go, since the task collapses to two lookups whose sizes do not depend on the molecule"
date: 2026-12-24
author: "@MathysRennela"
agent_model: "Claude Opus 5.6"
agent_harness: "Claude Code"
---

## Question

The corrected state-preparation note (`fieldnotes/2026-12-23-v03-state-preparation.md`) found no state-preparation task worth opening yet. A later search proposed one exact subroutine instead: loading a pinned list of Slater determinants. This pilot tests it and then red-teams it. It uses the gate set, the check, the ranked figures, the four criteria and the stricter "win" test of `fieldnotes/2026-12-23-v02-arithmetic-pilot.md`. The code is `spikes/det_pilot.py`, the pinned lists are `spikes/det_lists.json`, and the tests are `tests/test_det_pilot.py`.

**Verdict: no-go.** The designs that hold the frontier are two lookups and a hash, and their figures follow from the list's size, the hash size and the number of balanced bits alone. H8, H10 and N2 give the same figures at the same size, and so do random lists from the same symmetry sector. A board would rank lookup settings and hash searches, which is the lookup board of `fieldnotes/2026-12-23-v02-lookup-pilot.md` again.

## The task under test

- **Map:** given s = 2^r pinned n-bit strings, map each |k>|0>, with k < s on qubits 0 to r - 1, to a different listed string on qubits 0 to n - 1, in any order, with clean ancillas and no error.
- **Gates:** X, CNOT, AND (Gidney's 4-T AND, arXiv:1709.06648) and AND_UNC (measured uncomputation).
- **Ranked:** ANDs, AND depth (the rule of `spikes/lookup_pilot.py`) and ancillas.
- **Use:** this is the isometry step of preparing a sum of Slater determinants. Fomichev et al. (arXiv:2310.18410) prepare initial states for phase estimation this way: a dense state on the r-qubit label register, then an isometry to the determinants. We read their section III A, appendix D and the discussion of their figures 9 and 15. They use Toffoli counts and the same two steps; their own isometry is the identifier construction of their lemma III.1.

**The check** runs the circuit on all s inputs at once, one Python integer per qubit, with the bit simulator of `spikes/arith_pilot.py`. It accepts when every AND has a clean target, every AND_UNC a target equal to the AND of its controls, every ancilla ends at 0, and the s outputs are exactly the list. The phase argument of the arithmetic note carries over: each |k>|0> goes to one basis state with amplitude +1, so by linearity the circuit is the isometry on any superposition.

- **A second check** in the same file, `check_independent`, shares no code with the first: one boolean row per input, in numpy. All 36 circuits quoted here are rebuilt by `python spikes/det_pilot.py` and pass both, in 0.01 s to 0.14 s with the first and 0.01 s to 1.2 s with the second.
- **A statevector:** the tests compare a small circuit with its Clifford+T expansion in `spikes/extsim.py`. Each input lands on its string with amplitude 1, and the expansion refuses a bad AND_UNC as the bit check does.
- **Faults:** the tests show that both checks refuse an AND on a dirty target, an AND_UNC on a wrong target, a dirty ancilla, a string outside the list, a dropped CNOT, malformed ops and a list with a repeated string.
- **Criterion 4 is not in doubt:** at s = 4,096 a circuit of 74,000 ops checks in 0.13 s.

## The lists

**Recipes.** Each list holds the s determinants of largest |coefficient| in a singlet ground state from PySCF 2.15.0, run in a separate virtual environment, not the locked one (the command is at the top of `make_list`). Determinants are interleaved occupation strings: bit 2p is the alpha spin orbital of active orbital p, bit 2p + 1 its beta partner.

- **h8:** a chain of 8 hydrogen atoms 1 A apart, STO-3G, RHF orbitals adapted to D2h, full CI on 16 qubits.
- **h10:** the same with 10 atoms, on 20 qubits.
- **n2:** N2 at 2.0 A in 6-31G, with the D2h occupation pinned as in `fieldnotes/2026-12-23-v03-molecular-candidates.md` (6, 4, 2 and 2 electrons in Ag, B1u, B3u and B2g). CASCI (10e, 10o) on RHF orbitals 2 to 11 by energy, on 20 qubits. This is the real active-space molecule. That note's N2 (6e, 6o) in STO-3G has only 400 determinants, and the full valence space (10e, 8o) in STO-3G has 396 allowed by symmetry, too few for s = 1,024.
- **Ties:** coefficients within 1e-8 of each other are tied, and a tie is broken by the string's integer value. The stored vectors have residuals of 2e-15 to 4e-14, from a Lanczos refinement of PySCF's vector inside its symmetry sector. PySCF's own vectors had residuals near 1e-6, as large as some gaps at the cuts, so the list depended on the solver's tolerance.

**What the list depends on.** `python spikes/det_pilot.py facts` prints these.

- **Ties at the cut.** The pair partners of the spin flip have equal coefficients. At s = 1,024 the H10 cut falls inside such a pair, and at s = 4,096 the N2 cut inside a group of four. The tie rule pins them, but the rule is arbitrary. The earlier search's H10 list differs from ours in exactly those 2 strings.
- **Orbitals.** In localised (Löwdin) orbitals, H8's top 1,024 share only 259 strings with the canonical list and carry 0.90 of the weight, against 0.9999.
- **The active space.** N2's RHF orbitals 10 to 16 lie within 0.25 Ha of each other. Taking orbital 12 in place of 11, 8 mHa higher, changes 428 of the 1,024 strings.
- **Degenerate orbitals.** Here they are pinned by the D2h adaptation. Without it, any rotation within a degenerate pair would change the list.

So a task would have to pin the geometry, the basis, the orbitals, the active space, the symmetry adaptation, the solver's accuracy and the tie rule. Each is a choice, and none is forced by the chemistry.

**Structure.** Every list lies in its symmetry sector: fixed electron counts in each spin, and one point-group irrep. Each Z2 symmetry is a linear constraint on the strings, so the affine span has dimension d = 13 for H8 (n = 16), 17 for H10 and 15 for N2 (n = 20). The lists are closed under exchanging the two spins, except where a tie is cut. At s = 1,024, H8's list holds 41% of its sector of 2,468 determinants.

## The designs, rebuilt

All work on the d affine coordinates c of each string, which a CNOT network turns back into the string.

- **Batched zeroing** (Rupprecht and Wölk, arXiv:2601.09388, section 2, with their restricted partial unary iteration). We read their abstract, introduction and section 2. It rebuilds the earlier search's (2560, 2560, 9) exactly.
- **Hash and displace:** the label is k = M1 c XOR T[M2 c], for random linear M1 and M2, with b hash bits. T comes from a greedy displacement, largest bucket first: Pagh's scheme, as Li et al. describe it (their reference 47), with XOR displacements. The circuit loads c from k, computes the hash by CNOTs, and turns k into M1 c with a second lookup.
- **Complementary coordinates:** the same, loading only the hash and the coordinates that M1 and M2 leave open (Li et al., arXiv:2607.28260, section 4.1).
- **Unary iteration plus hash:** either of the two above, with both lookups by clean unary iteration (Babbush et al., arXiv:1805.03662).
- **Multilevel hashing** (Li et al., algorithms 3.1, 3.2 and 4.1), built here for the first time as far as we know. Load c from k, then erase k with the inverse of their promised sparse QROM. Each level hashes the unresolved strings into 2^(m_i) buckets and resolves those alone in a bucket. We read their sections 1.2, 3.1 and 4.1. Their algorithm 4.2 uses labels that do not fill 0 to s - 1, so it does not fit this task: the dense step would run on a larger label register with zero amplitudes.
- **Balanced bits**, the earlier search's idea: a of the label bits are linear functionals that split the list into 2^a equal parts. These are zeros of its Walsh spectrum. They are bits of k as they stand, so T has a fewer output bits and is addressed by them too.

**Tuning.** Every lookup is SelectSwap (Low, Kliuchnikov and Schaeffer, arXiv:1812.00954) or unary iteration. The settings swept, each lookup on its own:

- block size t from 0 to 6;
- the block one-hot kept or recomputed;
- the multiplexer's qubits kept or undone at once;
- 1 to 64 copies of each control, which is the fan-out;
- a one-hot built from the monomials of the address bits, 2^m - m - 1 ANDs against 2^m - 2.

The settings on each lookup's own frontier are then combined. Every combination on the predicted frontier is built in full and checked. The hash designs also sweep b in {r - 1, r} and a from 0 to the largest found. Batched sweeps the batch size and the order of the strings; multilevel sweeps the level sizes, the label writes and the lookups. `python spikes/det_pilot.py sweep h8 1024` runs one list in about five minutes.

## The frontier

(ANDs, AND depth, ancillas). "Earlier" is the earlier search's figure.

```
H8, s = 1,024 (n = 16, d = 13)          earlier          rebuilt and tuned
batched                                 2560, 2560, 9    2560, 2560, 9
unary iteration plus hash               1523, 1523, 29   1532, 1532, 22
hash and displace                        384,  150, 427   338,   77, 348
complementary coordinates                335,  122, 315   310,   77, 280
  the same, at depth 17                                   321,   17, 280
multilevel hashing                       not built       1154,   71, 505
balanced bits, a = 3                     297,  125, 318   253,   59, 261
  the same, at depth 17                                   263,   17, 261
```

- **Tuning alone** took the published complementary design from (335, 122, 315) to (310, 77, 280), or (321, 17, 280) at low depth. The earlier search's 48-setting sweep had found nothing below 335. With the one-hot of Berry et al. it needs 321, and with the monomial one-hot 310; fan-out gives the depth.
- **Depth hardly ranks.** Copies of the controls cut AND depth from 185 to 17 for 8 more ancillas, at the same AND count: (321, 185, 272) against (321, 17, 280).
- **Multilevel hashing loses by a factor of 4.** Its 2^(m_i)-bucket tables sum to several times s, so it is asymptotically optimal but not competitive at these sizes.
- **Between the corners**, the frontier is the same two lookups with smaller blocks, or with their garbage undone. The fewest ANDs within 32 ancillas are 1,519, within 64 are 609, within 128 are 449, and within 256 are 253, at (253, 106, 256).

**The other lists:**

```
fewest ANDs                     H10, s = 1,024    N2, s = 1,024     H10, s = 4,096    N2, s = 4,096
batched                         1664, 1664, 9     1664, 1664, 9     7684, 7684, 11    7681, 7681, 11
complementary coordinates        310,   77, 280    310,   77, 280    712,  128, 618    712,  128, 618
balanced bits                    275,   59, 294    253,   59, 261    622,  127, 519    622,  127, 519
  (largest a with a table)        a = 2             a = 3             a = 3             a = 3
multilevel hashing              1379,   84, 509   1349,   81, 507   not run           not run
```

At s = 256 the fewest ANDs are 125 (complementary) and 112 (balanced) for H8, 134 and 128 for H10, and 131 and 122 for N2. Here a few buckets of T are empty, and the lookups skip them, so the figures differ by a few ANDs between lists.

**The figures do not depend on the molecule.** At s = 1,024 and 4,096, H8, H10 and N2 give the same figures to the AND for the same a, though their strings, n and d all differ. The cost of a lookup depends on its number of words and their width, not on their values, so a design's cost is fixed by s, b, a and the load width b - a. A simple count reproduces every fewest-AND point at s = 1,024 and 4,096 exactly. For H8 with a = 3 and b = 9:

- the label lookup: 1,024 words of 6 bits with t = 4, a one-hot of 2^6 - 7 = 57 ANDs plus 6 × 15 = 90 for the multiplexer;
- the displacement lookup: 512 words of 7 bits with t = 3, 57 plus 49;
- 253 in all.

The molecule enters only through d, through how many balanced bits exist, and through whether a displacement table of 2^b buckets can be found.

## Red team

**Random lists from the same sector.** `python spikes/det_pilot.py controls` draws 1,024 strings at random from each molecule's symmetry sector, with and without spin-flip pairs.

The columns: d; balanced bits found; hash pairs for which the greedy finds a table with 512 buckets in 20 s, without and with three balanced bits; the fewest ANDs at b = 9, with the largest a for which the tuning found a table. The tuning tries three hash seeds; for the N2 molecule, marked *, a fifth seed finds the table with three balanced bits that those three miss.

```
s = 1,024                  d   bits   a = 0       a = 3      fewest ANDs
H8 molecule               13   3      324/947     11/2168    253, 59, 261   a = 3
H8 random                 13   3      345/992      3/2261    253, 59, 261   a = 3
H8 random, spin-closed    13   3      316/990      9/2298    253, 59, 261   a = 3
N2 molecule               15   3      286/1076     1/2346    253, 59, 261   a = 3 *
N2 random                 15   3      185/1105     0/2347    253, 59, 261   a = 3
N2 random, spin-closed    15   3      215/1105     1/2374    275, 59, 294   a = 2
H10 molecule              17   3      186/936      1/2273    275, 59, 294   a = 2
H10 random                17   3      154/1191     0/2737    275, 59, 294   a = 2
H10 random, spin-closed   17   3      209/1472     0/3381    275, 59, 294   a = 2
```

- **Same structure:** every list has its sector's d and three balanced bits.
- **Same circuits:** a random list reaches the molecule's figures every time, and the molecule never does better than its random lists.
- **Luck, not structure:** with three balanced bits, tables are rare for every list, and whether a few seeds find one is a matter of search luck. Three seeds missed N2's table, and a fifth found it in 0.1 s. For H10, another session found none in 182 seeds of 40 tries.
- **Smaller tables:** with 256 buckets the greedy finds no table for any list.
- **Conclusion:** the molecular lists give no advantage that a random list of the sector does not have.

**More balanced bits.** No search found a fourth bit that splits every part in half, linear or costing one AND (l0 + l1 l2), for H8 or N2, molecular or random (`redteam`). A fourth bit would be worth about 20 ANDs.

**Spin flip.** The lists are closed under exchanging the spins, so one label bit could choose between a string and its partner. Computing that bit needs at least a comparator of the two 8-bit or 10-bit spin halves, plus a rule for the closed shells, which are their own partners and break the exact halving. We estimate it would cost about what a fourth balanced bit saves, and did not build it.

**Smaller displacement tables.** These are the only route left in this family. With b = 8 instead of 9 and two or three balanced bits, both lookups shrink, and the count above gives about 210 to 230 ANDs for H8.

- **Greedy:** finds no table with 256 buckets in thousands of hash pairs, for any list.
- **Twisted buckets**, new here: each bucket also picks one of 2^q products of q fixed transvections of the label's bits. T loads the choice too, and q ANDs undo it while the choice is still in the lookup's register.
  - With q = 3 and no balanced bits, this finds tables with 256 buckets for H8 (after 138 hashes) and N2 (172). H8's circuit is (275, 79, 263), 11% fewer ANDs than complementary coordinates at a = 0.
  - That is still more than the 253 of three balanced bits. With one or two balanced bits (q = 2 to 4), or with 128 buckets (q = 3 to 5), it found no table in hundreds of hashes.
- **Local search** that evicts the buckets in the way, new here: it stalls with 1 to 10 buckets unplaced.
- **An exact integer program** (HiGHS, 258,048 binary variables) for one hash of H8 with 256 buckets: no solution in its 5-minute limit.

A better table may exist. By a count of descriptions it is not ruled out for random lists. Twisted buckets show that richer displacements help, but in the same way for any list.

**Against a floor.** The earlier search estimated by a counting argument that generic lists could need as few as about 50 ANDs. We did not rederive that estimate, and no construction here comes near it. Within the hash family, the sweep reaches the count above exactly. So "room" means a new hashing scheme, not better circuits for the current one.

## The four criteria

- **1. Two published methods on the frontier: fail.** In the frontier of all designs, batched holds one point, the corner with the fewest ancillas. Every other point is complementary coordinates with balanced bits, a variant of one published design. Among the published designs alone, complementary coordinates dominates hash and displace and multilevel hashing at every point.
- **2. A modest effort beats the best published circuit by 5%: pass, but not through the chemistry.**
  - **The gains:** balanced bits beat the tuned published frontier by the stricter test at s = 1,024 and 4,096. H8 gets 253 against 310 ANDs, 18% fewer, with 7% fewer ancillas and less depth. N2 gets the same 253 against 310. H10, for which no table with three balanced bits was found, gets 275, 11%. At s = 4,096 it is 622 against 712, 13%.
  - **At s = 256** the gain in ANDs is 10% for H8, 7% for N2 and 4.5% for H10. H10's is under the bar, though other points of its frontier clear it.
  - **Why it does not count for this task:** the idea is a hashing trick that works as well on random lists, and so are the twisted buckets. Li et al.'s algorithm 4.2 already uses hash values as label bits, though with labels that leave gaps.
- **3. A plain lookup does not win: pass.** The plain design loads c from k, then erases k with a unary iteration keyed on c, which skips the empty subtrees. It takes (3705, 3705, 26) for H8 and (4479, 4479, 30) for N2, and batched beats it on every figure.
- **4. The worst circuit verifies in time: pass.** The check is a bit simulation over s inputs.

**Plainly:**

- **Do genuinely different designs hold frontier points?** Only at the corner with the fewest ancillas.
- **Is there room after strong tuning?** None was found within the hash family. Beyond it, room would come from a new perfect-hash scheme that works on any list, not from the determinants.

## Against the dense step it leaves out

The isometry is the second half of preparing the state; the first prepares sum_k a_k |k> on r qubits. `python spikes/det_pilot.py dense` counts a rotation tree with angles from SelectSwap (Low et al., as Fomichev et al. use). The angle lookups are built and counted, at their fewest ANDs over the same grid. The phase-gradient rotations are counted, not built, at bits - 1 ANDs each, or twice that if each needs a controlled addition.

- **The estimate:** at s = 1,024 with 12-bit to 15-bit angles, the dense step takes about 480 to 710 ANDs. The earlier search's estimate was 600 to 1,150.
- **At other sizes:** 227 to 386 at s = 256, and 1,009 to 1,336 at s = 4,096.
- **Against the isometry:** the best isometry costs about a third to 70% of the dense step, at s = 1,024 (253 to 310 ANDs) and at s = 4,096 (622 to 712).
- **Against Fomichev et al.:** the formula of their appendix D gives about 4,400 Toffolis for their own isometry at D = 1,024 on 16 spin orbitals. We evaluated the formula; we did not build their circuit.
- **Against phase estimation:** they write that the cost of the improved initial state stays "negligible compared to the main costs of energy estimation". An entry that saved 50 ANDs here would save a far smaller fraction of the whole preparation, and almost nothing of the algorithm it serves.

## Limits

- **One sweep of the hash family.** The lookups are near their known costs, but other hash forms were not tried: two-choice and compress-hash-displace schemes, and more than two rounds of lookups.
- **Batched** is the restricted variant. The paper's unrestricted partial unary iteration, which it reports closer to s Toffolis on random lists, was not built. It would move the corner with the fewest ancillas, not the verdict.
- **Erasing a register by measurement and a phase fixup** (Berry et al., arXiv:1902.02134, appendix C) is outside the gate set, as in the arithmetic pilot. It would add points between the corners for every design alike.
- **Literature.** We read the parts named above of Fomichev et al., Rupprecht and Wölk, and Li et al. The other papers are cited for standard constructions that the repository's spikes already use. A published scheme we missed could hold a better point.
- **Timings** are from a shared machine.

## What would make a retry worthwhile

- **A list whose structure a design can use and a random list of its sector cannot.** That would be a cheaper label function than any perfect hash, shown on molecular lists and refused by random ones.
- **Or a contract that frees the labels**, as Li et al.'s algorithm 4.2 does, together with the dense step on the larger label register, so that the task ranks the whole preparation rather than one hash.
- **Either way, the pinning above:** orbitals, active space, symmetry adaptation, solver accuracy and ties.
