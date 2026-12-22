# ZX-calculus phase teleportation and a gate-level pass over the rotation-choice circuit

## Approach

This entry applies the T-count reduction of Kissinger and van de Wetering, [Reducing T-count with the ZX-calculus](https://arxiv.org/abs/1903.10477) (arXiv:1903.10477), to a finished Clifford+T circuit. The input is the circuit of `submissions/hubbard-2x2-8q-term-order-rotation-choice/`, read from its `circuit.txt`.

- **Phase teleportation:** the circuit is turned into a ZX diagram and simplified. The simplification only finds which T-like phases can be fused. The phases are then moved back onto the original circuit, so its structure is kept and only phase gates change. Two phases that fuse into a Clifford remove a pair of T gates.
- **Gate-level pass:** PyZX's `basic_optimization` then commutes and cancels gates. It moves phase gates through CNOT controls, cancels adjacent Hadamards and CNOTs, and merges phases. Its effect on T-depth comes from the order in which it leaves the gates, which the board's T-depth counter reads as submitted.
- **Conversion:** every phase after the pass is a multiple of π/4, so each maps to T, S, Z or their inverses. The output is rewritten in the board's gate set as a gate list. Its unitary is that of the input up to rounding, and the verifier checks it.

What differs from the paper: the paper reports its gains on arithmetic and benchmark circuits, where many T gates come from Toffolis and share phase polynomials. Here the T gates come from gridsynth words, which are already close to T-optimal for each single rotation. Phase teleportation can only fuse phases that meet across neighbouring words, so the T-count gain is small. No re-extraction of the circuit from the diagram was used, because it changes the structure and raises the T-depth.

## Key parameters and reproducibility

- **Task:** `lattice-evolution.hubbard-2x2-8q-uncontrolled-t0.26-eps1e-3`
- **Input:** `submissions/hubbard-2x2-8q-term-order-rotation-choice/circuit.txt`, 6,012 T gates.
- **Passes:** `zx.simplify.teleport_reduce` on the circuit's graph, `zx.Circuit.from_graph`, `to_basic_gates`, then `zx.optimize.basic_optimization` and `to_basic_gates` again.
- **Software:** PyZX 0.10.9 from PyPI (https://github.com/zxcalc/pyzx, release 0.10.9). The conversion script between the board's format and PyZX is not published.

## Results and tradeoffs

T-count 5,998, T-depth 3,242, no ancillas, verified error 9.20e-4, the same error as the input. Against `submissions/hubbard-2x2-8q-term-order-rotation-choice/` (6,012 and 3,424), that is 14 fewer T gates (0.2%) and 5.3% less T-depth.

The two passes contribute differently. Phase teleportation alone gives 5,998 and 3,417: it removes the 14 T gates and only 7 layers of T-depth. The gate-level pass gives the T-depth: run alone, with no ZX step, it gives 6,004 and 3,245, which already clears the 5% bar, and 8 of the 14 T gates. So this is mainly a gate-reordering entry, with a small T-count gain from teleportation.

The passes were applied once. A second application to the submitted circuit gives 5,998 and 3,205, another 37 layers (1.1%), so the circuit is not a fixed point of its own method.

The T-depth gain is not specific to this input. On `submissions/hubbard-2x2-8q-term-order-search/` the same passes take 8,144 and 4,546 to 8,144 and 4,233, a 6.9% cut with no T gates saved, so the gain looks like a property of this task's term layout. On other tasks the passes raise the T-depth: `submissions/hubbard-1x4-8q-term-order-search-fanout1/` goes from 6,440 to 7,322 layers (13.7% worse, no T gates saved) and `submissions/heisenberg-10q-multirate-error-budget/` from 3,510 to 3,963 (12.9% worse, 26 T gates saved). The method is cheap and general, but on circuits built from gridsynth words it mainly moves T-depth, and in either direction.
