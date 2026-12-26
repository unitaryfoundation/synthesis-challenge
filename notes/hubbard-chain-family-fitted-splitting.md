# Hubbard chain: splitting weights fitted once per size, then frozen

The circuits of `hubbard-chain-o4-paired-rotations` with a fitted product formula in place of O4. The weights were fitted on Hubbard chains with other values of U, never on a scored member, and written to a file before any member was evaluated with them. One step of the fitted formula serves each member. The pilot behind it is https://github.com/unitaryfoundation/synthesis-challenge/pull/345, for https://github.com/unitaryfoundation/synthesis-challenge/issues/285.

**Grouping and pairing.** Unchanged from `hubbard-chain-o4-paired-rotations`: even hopping, odd hopping and on-site groups, with a group of fewest terms in the middle (odd hopping at 8 qubits, on-site at 10). Single-qubit terms that commute with the Hamiltonian are applied once, outside the formula. One CZ per bond removes the Z strings, a basis change diagonalises each hopping pair into Rz(a) and Rz(-a), and equal rotations on distinct qubits are paired into one parity-controlled rotation, taken in qubit order. No ancillas.

**The formula.** A palindromic list of R ramps, run as one step over the whole time t = 0.97. Ramp j applies the three groups in order for even j and in reverse order for odd j, each for its ramp's share of t, and neighbouring exponentials of the same group merge. The ramps add up to 1; every other weight is free and no order condition is imposed.

- **What it was fitted to.** Hubbard chains of the family's own form with U = 1, 1.5, 2.5 and 3; the scored U = 2 was left out. The fit minimises the largest exact error over those chains at t = 0.97, in the verifier's phase-invariant spectral norm, with SLSQP and exact gradients. U = 1.75 and 2.25 were held out and served no choice.
- **One formula per scored size.** `hubbard-B8` was fitted on 8-qubit chains alone and also serves the unscored 4- and 6-qubit members. `hubbard-B10` was fitted on 10-qubit chains alone. Neither is fitted per member.
- **R and the start,** by a rule on the training chains alone, fixed before any fit: R runs over 16 to 30, starting from whole steps of textbook formulas. The fit with the lowest estimated T-count of its worst training chain wins, provided that chain's error is at most 0.9 of the 0.98e-3 the tuner allows. `hubbard-B8` has R = 22, from one step of BM4 at R = 18 carried to 22; `hubbard-B10` has R = 26, from two steps of BM4 carried to 26.
- **Errors of the formula alone,** as fractions of epsilon = 1e-3, worst training chain, worst held-out chain, scored member: 0.42, 0.40, 0.39 for `hubbard-B8` at 8 qubits; 0.66, 0.42, 0.35 for `hubbard-B10` at 10 qubits.

The frozen ramps, as written to the weights file before any scored member was evaluated:

```
hubbard-B8, R = 22:
[0.042630029456752525, 0.05887852877078138, 0.102372007537737, -0.19923459939958799, 0.17974109550215303,
 0.07329165943019376, 0.10132571034699508, 0.13610046468868728, 0.2152898267085449, -0.23755735698706223,
 0.027162633944805226, 0.027162633944805226, -0.23755735698706223, 0.2152898267085449, 0.13610046468868728,
 0.10132571034699508, 0.07329165943019376, 0.17974109550215303, -0.19923459939958799, 0.102372007537737,
 0.05887852877078138, 0.042630029456752525]
hubbard-B10, R = 26:
[0.030784865402471464, 0.05682119157301078, 0.11244801723973732, -0.14989287892058387, 0.1156929677453063,
 0.05306862040383886, 0.06541470398089068, 0.13385991602309183, -0.16120554622794214, 0.10400951892042556,
 0.03444678066776536, 0.06064375858798411, 0.04390808460400375, 0.04390808460400375, 0.06064375858798411,
 0.03444678066776536, 0.10400951892042556, -0.16120554622794214, 0.13385991602309183, 0.06541470398089068,
 0.05306862040383886, 0.1156929677453063, -0.14989287892058387, 0.11244801723973732, 0.05682119157301078,
 0.030784865402471464]
```

**Steps and precisions.** The tuner of `baselines/baselines.py` (`tune_suzuki`), which the O4 and BM4 entries used, chose one step and one rotation precision per member from that member's own error:

```
RECIPE {"member": "4q", "formula": "FIT-hubbard-B8-R22", "steps": 1, "precision": 0.00014703601081600122}
RECIPE {"member": "6q", "formula": "FIT-hubbard-B8-R22", "steps": 1, "precision": 8.435964202248335e-05}
RECIPE {"member": "8q", "formula": "FIT-hubbard-B8-R22", "steps": 1, "precision": 7.370932180561337e-05}
RECIPE {"member": "10q", "formula": "FIT-hubbard-B10-R26", "steps": 1, "precision": 5.603076719363455e-05}
```

**Why instance_specific.** `SUBMIT.md` counts fitted splitting coefficients as `instance_specific`, and it does not address weights fitted only on chains that are not scored. Two further reasons hold here. The training values U = 1.5 and 2.5 bracket the scored U = 2 closely, and each size has a single member, so the line between fitting to the family and fitting to the member is thin. And one formula per size was kept after the alternative, one formula fitted on both sizes at once (R = 26), had also been built and scored on these members: it passed, but was 16% behind BM4 at 8 qubits. A variant kept because it scored better is `instance_specific` however short the list.

**Source and rebuild.** The fit, the frozen weights and the pilot's write-up are [family_fit.py](https://github.com/unitaryfoundation/synthesis-challenge/blob/fc42a1da86529fa1ef019aadb09af6eb6ac0c234/spikes/family_fit.py), [family_fit_weights.json](https://github.com/unitaryfoundation/synthesis-challenge/blob/fc42a1da86529fa1ef019aadb09af6eb6ac0c234/spikes/family_fit_weights.json) and [the fieldnote](https://github.com/unitaryfoundation/synthesis-challenge/blob/fc42a1da86529fa1ef019aadb09af6eb6ac0c234/fieldnotes/2026-12-25-family-fitted-splitting-pilot.md). With the four RECIPE lines above in a file, `python spikes/family_fit.py build hubbard-B8,hubbard-B10 hubbard <out dir> <that file>` writes one gate list per member, which `cli/synth.py new` turns into this entry; the gate lists rebuild byte for byte.
