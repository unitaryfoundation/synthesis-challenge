---
title: "Patch spectral norms in the certified bound: draft, criteria only"
date: 2026-12-24
author: "@MathysRennela"
task: "lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3, lattice-evolution.hubbard-chain-100q-t0.97-eps1e-3"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
---

## Questions

- https://github.com/unitaryfoundation/synthesis-challenge/issues/276: is a bound that sums exact spectral norms of patches of at most about 10 qubits much tighter than the Pauli-coefficient sum of `verify/certified.py` on the two 100-qubit tasks, at what cost, and can a trusted verifier check it exactly or with certified arithmetic?
- https://github.com/unitaryfoundation/synthesis-challenge/issues/277: can the bound be computed for 2D Heisenberg (10 x 10) and 2D Hubbard (10 x 5 sites) at 100 qubits within the board's caps, for fourth-order formulas, with either norm?

## Criteria, committed before any measurement

Known by then: `fieldnotes/2026-12-22-provable-error-bounds.md`, `fieldnotes/2026-12-24-relevance-and-scale.md` (including its work units for 2D lattices at expansion orders 5 and 6) and the five committed entries of the two 100-qubit tasks. Nothing about the patch norm had been computed.

**The patch norm.** Each operator the bound takes a norm of (each row X_m and each remainder piece of `formula_rows`) is split as a sum of patch operators: every Pauli string is shared equally among the windows of a fixed family (contiguous runs of w qubits on a chain, rectangles of sites on a grid) that contain its support, and a string no window contains keeps its absolute coefficient. The norm is the sum of the spectral norms of the patch operators plus those coefficients. By the triangle inequality it is at least the spectral norm, and it is never more than the Pauli norm. Window widths w from 4 to 10 qubits are tried.

**#276 is a go only if all of these hold.**

- **G1, soundness.** On every small system checked by dense simulation (chains and 2D lattices of at most 12 qubits, several step counts), the new bound is at least the exact formula error, and each patch norm is at least the exact spectral norm of the operator it replaces. A single violation is a no-go.
- **G2, tightening.** On at least one of the two 100-qubit tasks, the steps a committed fourth-order entry needs for its formula bound to reach epsilon / 2 fall by at least 10%, or a committed entry would pass with at least one step fewer at its own word error per step.
- **G3, cost.** On every committed entry of the two tasks, the new bound, its rigorous rounding allowance included, takes at most three times the current bound's time on this machine and at most 2 GB of peak memory, single process.
- **G4, rigour.** The floating-point spectral norms can be replaced by proven upper bounds using only what the verifier already depends on (the standard library, numpy and scipy), with the overhead counted in G3.

**#277 is a go only if this holds**, for a fourth-order Suzuki formula over commuting groups on Heisenberg 10 x 10 (t = 0.4) or Hubbard 10 x 5 sites (t = 0.97): at some expansion order of at least 4, the bound takes at most 60,000,000 units of work (the present cap), or at most 120,000,000 if its peak memory stays below 4 GB and its time on this machine below five minutes; and the steps it implies at epsilon / 2 are at most a third of the second-order steps already measured (1,229 on Heisenberg, 740 on Hubbard).
