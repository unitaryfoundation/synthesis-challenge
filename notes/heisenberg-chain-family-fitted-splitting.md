# Heisenberg chain: one splitting fitted for the whole family, then frozen

The circuits of `heisenberg-chain-o4-paired-rotations` with a fitted product formula in place of O4. One set of weights serves every member of the family. It was fitted on chains with other random fields, never on a scored member, and written to a file before any member was evaluated with it. One step of the fitted formula serves each member. The pilot behind it is https://github.com/unitaryfoundation/synthesis-challenge/pull/345, for https://github.com/unitaryfoundation/synthesis-challenge/issues/285, which asks for exactly this: one formula fitted once for the family.

**Grouping and pairing.** Unchanged from `heisenberg-chain-o4-paired-rotations`: the bond blocks of the family baselines, two groups (the bonds starting on odd qubits, then those starting on even qubits), each qubit's field split between the blocks of the bonds it touches. The XX + YY exchange and field difference of a bond are one parity-controlled gate, and within a layer the equal ZZ parity rotations, and the equal mean-field rotations, are paired into one parity-controlled rotation, taken in qubit order. No ancillas.

**The formula.** A palindromic list of R = 20 ramps, run as one step over the whole time t = 0.4. Ramp j applies the two groups in order for even j and in reverse order for odd j, each for its ramp's share of t, and neighbouring exponentials of the same group merge, so a step has 21 exponentials. The ramps add up to 1; every other weight is free and no order condition is imposed.

- **What it was fitted to.** Chains of the family's own form with fields drawn uniform in [-1, 1], as the family's are, from seeds that are not the suite's: 16 at 8 qubits and 8 at 10, fitted at once. The fit minimises the largest exact error over those chains at t = 0.4, in the verifier's phase-invariant spectral norm, with SLSQP and exact gradients. 16 more fields at 8 qubits and 8 at 10 were held out and served no choice.
- **R and the start,** by a rule on the training chains alone, fixed before any fit: R runs over 16 to 30, starting from whole steps of textbook formulas. The fit with the lowest summed estimate of the two sizes' worst-training-chain T-counts wins, provided each worst error is at most 0.9 of the 0.98e-3 the tuner allows. The chosen fit started from the best 8-qubit-only fit at R = 20, itself from two steps of O4. To save time, R = 16 and 18 were never fitted with 10-qubit chains, because their 8-qubit fits had failed; had either passed, the rule would have picked it.
- **Errors of the formula alone,** as fractions of epsilon = 1e-3: worst training chain 0.48 at 8 qubits and 0.43 at 10; worst held-out chain 0.46 and 0.65; scored members 0.25, 0.25, 0.35 (8q-f1 to f3) and 0.40, 0.29, 0.62 (10q-f1 to f3). `10q-f3` and one held-out field lie above every 10-qubit training chain: eight draws did not reach the tail there.

The frozen ramps, as written to the weights file before any scored member was evaluated:

```
heisenberg-A, R = 20:
[0.06367538084403766, 0.09108301171607001, 0.13980422587255603, -0.17812767045382438, 0.12419459316649316,
 0.13412222377899996, -0.18253624833800952, 0.12377724924111333, 0.08091190643483624, 0.1030953277377275,
 0.1030953277377275, 0.08091190643483624, 0.12377724924111333, -0.18253624833800952, 0.13412222377899996,
 0.12419459316649316, -0.17812767045382438, 0.13980422587255603, 0.09108301171607001, 0.06367538084403766]
```

**Steps and precisions.** The tuner of `baselines/baselines.py` (`tune_suzuki`), which the O4 entry used, chose one step and one rotation precision per member from that member's own error:

```
RECIPE {"member": "4q", "formula": "FIT-heisenberg-A-R20", "steps": 1, "precision": 0.0001256939759785712}
RECIPE {"member": "6q", "formula": "FIT-heisenberg-A-R20", "steps": 1, "precision": 6.839117226675017e-05}
RECIPE {"member": "8q-f1", "formula": "FIT-heisenberg-A-R20", "steps": 1, "precision": 6.182386841838762e-05}
RECIPE {"member": "8q-f2", "formula": "FIT-heisenberg-A-R20", "steps": 1, "precision": 6.170017517891109e-05}
RECIPE {"member": "8q-f3", "formula": "FIT-heisenberg-A-R20", "steps": 1, "precision": 5.481816659241442e-05}
RECIPE {"member": "10q-f1", "formula": "FIT-heisenberg-A-R20", "steps": 1, "precision": 4.3260645115964774e-05}
RECIPE {"member": "10q-f2", "formula": "FIT-heisenberg-A-R20", "steps": 1, "precision": 5.856447867496276e-05}
RECIPE {"member": "10q-f3", "formula": "FIT-heisenberg-A-R20", "steps": 1, "precision": 3.988474741362905e-05}
```

**Why instance_specific.** `SUBMIT.md` counts fitted splitting coefficients as `instance_specific`, and it does not address weights fitted only on chains that are not scored. The training fields come from the family's own distribution, so the weights are tuned to the family, if not to any member. A second variant, one formula per scored size, was also built and scored on these members before this entry was filed; this one is filed because the pilot's criteria named it first, and it also came out slightly ahead, so the choice was not blind to the scores.

**Source and rebuild.** The fit, the frozen weights and the pilot's write-up are `spikes/family_fit.py`, `spikes/family_fit_weights.json` and `fieldnotes/2026-12-25-family-fitted-splitting-pilot.md`, added at commit fc42a1da86529fa1ef019aadb09af6eb6ac0c234. With the eight RECIPE lines above in a file, `python spikes/family_fit.py build heisenberg-A heisenberg <out dir> <that file>` writes one gate list per member, which `cli/synth.py new` turns into this entry.
