# Frequently asked questions

The rules are in the [README](README.md#what-counts), and the verifier in `verify/` is their binding implementation. This page explains them; it adds none.

## The error

**What error must my circuit meet?** The spectral-norm distance between your circuit, with its ancillas starting in |0⟩, and e^{−iHt} (or its controlled version) with every ancilla back in |0⟩, minimised over one global phase. That distance plus a small numerical margin must be at most ε = 10⁻³. The verifier simulates the whole circuit; it does not sample states.

**And on the tasks at 36 and 100 qubits?** They are too large for this check, so nothing is simulated. An entry is a product formula with one Clifford+T word per rotation, or small Clifford+T blocks checked densely, and `verify/certified.py` computes a proven upper bound on its error, which must be at most ε = 10⁻³. The board shows that bound as the entry's error. See [Tasks at application size](README.md#tasks-at-application-size).

**Would these T-counts hold at a useful size?** Not as they stand. Entries are tuned to the exact error, which can be computed only for small instances. A compiler for 50 or 100 qubits has a provable bound instead, and needs more T gates to satisfy it. See [Scope](README.md#scope).

**Does the global phase matter?** Not for an uncontrolled task. On a controlled task, a phase on the evolution is a relative phase on the control, so the Hamiltonian's identity term matters. Only a phase on the whole controlled operator is free.

**My method is exact in the physical particle-number sector. Does that count?** No. Error is measured on the full qubit space.

**My circuit looks right but fails with a large error. What should I check first?** Qubit order. Tasks are big-endian: qubit 0 is the most significant bit, and character k of a Pauli string acts on qubit k. On a controlled task qubit 0 is the control, so character k acts on qubit k + 1. Qiskit labels Pauli strings the other way round; see [`starter/`](starter/).

## Counting

**How is T-depth counted?** On the gates in the order you submit them, with no commutation or simplification. Each qubit has a counter, T and Tdg add one to it, and every CNOT or CZ sets both its qubits' counters to the larger of the two. T-depth is the largest final counter. An entry for a task checked by a bound lists rotations instead of gates, so its T-depth follows a fixed layout, stated in `verify/certified.py`.

**Can I lower my T-depth just by reordering gates?** Yes, if the gates share a qubit. `T 0`, `CNOT 0 1`, `T 1` has T-depth 2. A T commutes with the control of a CNOT, so `CNOT 0 1`, `T 0`, `T 1` is the same unitary, with T-depth 1. Scheduling is part of the challenge: the verifier counts the order you submit and does not look for a better one. Swapping neighbouring gates on disjoint qubits never changes the T-depth.

**Can I file a better schedule of an existing entry?** Yes, if it moves gates that share a qubit: the duplicate check sees a different circuit, and the entry is ranked on its figures. A copy that differs only in the order of two-qubit gates on disjoint qubits is refused as a duplicate, and its T-depth would be the same anyway.

**Is T-depth the depth on a real machine?** No. It counts Clifford gates as free and lets T gates on separate qubits run at the same time, however many there are. It need not be the smallest depth the same gates could have either, since another order of commuting gates may do better.

**What does each ranked axis stand for on a fault-tolerant machine?** Under a surface code with magic-state factories, roughly this:

- **T-count** is the number of magic states the circuit consumes. It sets how much the factories must produce, and under a layout that runs one T gate at a time, the runtime.
- **T-depth,** and the Pauli layers the receipt reports, set the runtime when there are enough factories to run the T gates of a layer at once. Litinski ([arXiv:1808.02892](https://arxiv.org/abs/1808.02892)) shows this trade of space for time: in his abstract's example, one computation of T-count 10⁸ and T-depth 10⁶ takes 4 hours on 55,000 physical qubits, 22 minutes on 120,000, or 1 second on 330 million.
- **Ancillas** are extra logical data qubits. At 8 to 12 logical qubits they are small next to the factories: for the Hubbard 2×2 entry with 2 ancillas, the factories take 77% to 91% of the physical qubits, depending on the qubit model ([`fieldnotes/2026-12-24-code-and-noise-models.md`](fieldnotes/2026-12-24-code-and-noise-models.md)).

The board ranks the three logical axes together because which one matters most depends on the machine's layout, which no task fixes.

**Why is no physical figure, such as physical qubits or runtime, ranked?** Because it would depend more on the model than on the circuit. That fieldnote ran the Microsoft resource estimator (`qdk` 1.35.0, whose model is that of Beverland et al., [arXiv:2211.07629](https://arxiv.org/abs/2211.07629)) on three frontiers, and found:

- **It freezes assumptions into every task.** The layout, the qubit and code parameters, the factory designs and the split of the error budget would all become part of the rules, and a frozen task cannot be edited. Its default layout runs one T gate per logical cycle, so T-depth stops counting, and entries that spend ancillas to cut T-depth drop off their frontier.
- **It jumps.** At 10 logical qubits under the `qubit_gate_ns_e4` model, a T-count of 2,347 needs 12,940 physical qubits and 2,348 needs 30,380, because the factory count steps up. A figure where one T gate can more than double the cost rewards tuning to the model, not better circuits.
- **It assumes measurement and feed-forward,** which the gate set leaves out (see [Scope](README.md#scope)).

The fieldnote gives the estimator's numbers for each frontier entry it ran, and the conditions under which the question is worth reopening.

**What is the "logical space-time volume" in the receipt?** Total qubits × Toffoli-equivalents, that is total qubits × T-count / 4. It counts logical qubits and T gates, so it is neither a physical volume nor qubits × depth. It is not ranked, and it can disagree with a physical estimate: on the two Hubbard 1×4 frontier entries the estimator and this figure order them the other way round.

**Are Clifford gates free?** They are not ranked, but the total gate cap and the dense-op cap apply. The receipt and the board report the two-qubit gate count and depth.

**What are the ancilla rules?** Any qubit above the target qubits is an ancilla. It starts in |0⟩ and must return to |0⟩, and leakage counts towards the error. There is no measurement, so ancillas are uncomputed unitarily. Each task sets its own ancilla cap.

**Why are block-encoding T counts higher than published Toffoli counts (e.g. FeMoco or hamming-weight phasing)?** On the evolution and block-encoding tracks, measurement and feed-forward are outside the ranked unitary gate set, so uncomputation is unitary: a forward logical AND costs 4 T (Gidney, [arXiv:1709.06648](https://arxiv.org/abs/1709.06648)) and its unitary inverse (written `ANDDG` in block-encoding `circuit.txt`, mapped internally to `AND_UNC` and counted in `and_unc_gadgets`) costs 4 more (8 T per compute/uncompute pair). In block-encoding receipts, `and_gadgets` counts all 4-T AND gadgets (forward `AND` plus unitary `ANDDG`, so typically 2× the forward AND count when everything is uncomputed unitarily), while `and_unc_gadgets` counts only the `ANDDG` uncomputations. Literature estimates that uncompute by X-basis measurement and classically controlled Clifford fix-up pay 0 T for the inverse (4 T per pair), and typically report Toffoli or AND counts rather than T counts. On the block-encoding track, the board shows an unranked `T (meas. eq.)` column next to the ranked unitary figure: it subtracts `4 * and_unc_gadgets` T gates (replacing each unitary `ANDDG` while leaving forward `AND`s, non-AND T gates, and phase-gradient preparation unchanged). That column measures the part of the gap due to the unitary-uncomputation rule; comparing against published Toffoli or AND counts also uses the 4 T per AND factor above, and whatever gap remains is a circuit difference.

**Why are arithmetic AND-counts lower than unitary block-encoding Toffoli counts?** The `arithmetic` track admits measurement-assisted uncomputation via its `AND_UNC` instruction (different from block-encoding's unitary `ANDDG` inverse, even though both names appear in verifier code and receipts). In `verify/arithmetic.py`, a forward `AND` on a clean target counts 1 in `and_count` and adds +1 layer to `and_depth`, while `AND_UNC` (uncomputation by measurement and classically controlled CZ fix-up) counts 0 in `and_count` and adds 0 layers to `and_depth` (synchronizing its operand qubits to their latest layer). Thus arithmetic's ranked `and_count` is a measurement-assisted Toffoli-equivalent cost (≈ T-count / 4, matching the evolution track's unranked `toffoli_equivalents` and block-encoding's unranked `T (meas. eq.)` convention), not unitary T-count. Because `X`/`CNOT` permute basis states, `AND` on a basis-clean target adds no phase, and `AND_UNC`'s measurement phase cancels on basis states, exhaustive basis-state simulation proves correctness on arbitrary superpositions. The three Toffoli-related figures across tracks (`toffoli_equivalents` on evolution, `T (meas. eq.)` on block-encoding, and `and_count` on arithmetic) are not directly interchangeable.

**What is a dense op, and will I hit the cap?** A maximal run of single-qubit gates on one qubit that contains at least one H. The cap bounds verification time. Product formulas usually stay well inside it, but Clifford-heavy circuits can come close, so check the receipt.

## Submitting

**Can I submit to the H₂ task?** Yes. It is a smoke test: entries there can be valid and can be records, but never significant records.

**Can I use randomised methods, or numerical search on one instance?** Yes, as long as you submit one fixed circuit. The one exception is the [mixed-unitary tasks](README.md#mixed-unitary-tasks), whose ids end in `-mixed`: there a run or a term may hold a mixture of words, drawn afresh on every use, and the averaged channel is what is checked. Every new entry declares its `training_regime`. Tuning only how accurate the circuit is (steps, rotation precisions, bit widths, truncation thresholds), or picking among methods named in advance, is still `"general"`, even with the verifier in the loop. Searching or fitting the circuit's structure to the instance, such as a term order, splitting coefficients, angles or gate words, is `"instance_specific"`, however few variants you tried. The board shows and filters on it, and never ranks by it.

**Must I publish my code?** No, but `provenance` has fields for a repository and a commit, and a note that lets others rebuild the circuit is worth more to them than the circuit alone. The board marks every entry as rebuilt by a tested recipe, with a source declared by its submitter, or unpublished. The mark never affects the ranking.

**Can I fix or withdraw a merged entry?** Entries are immutable once merged. Submit the correction under a new id.

**Someone merged a better circuit while my pull request was open. What happens?** Entries are judged in merge order, so yours is measured against the entries merged before it. Run `cli/synth.py frontier` again on an up-to-date `main` before you ask for a merge.

**Why have the checks not started on my pull request?** On a first contribution from a fork, a maintainer has to approve the workflow run.

**The duplicate check refuses my own open pull request when I run the checks locally.** `make preflight` normally detects the pull request by itself. If it does not, pass `PR=<number>`.

## Versions and citing

**What does "frozen" mean?** A frozen task, like an open family, keeps its terms, time, members and significance bar: changing any of them makes a new id. A change to an existing task's caps comes with a suite version bump, and the task records that version as `revised`. Adding a task changes no version.

**Which suite version do I name?** The current one, which `cli/synth.py new` writes, or any earlier version in `compatible_versions`, unless that version is older than your task's `suite_version`, or than its `revised` once a bump has changed its file. Entries made earlier stay valid. The git history of `suite/suite.json` records what each version changed ([`CONTRIBUTING.md`](CONTRIBUTING.md#suite-versions)).

**How do I cite a result?** Cite the challenge as [`CITATION.cff`](CITATION.cff) gives, name the commit or date you read the board at, and cite an entry by its `submissions/<id>/` path.

**My question is not here.** Open an [issue](https://github.com/unitaryfoundation/synthesis-challenge/issues/new/choose).
