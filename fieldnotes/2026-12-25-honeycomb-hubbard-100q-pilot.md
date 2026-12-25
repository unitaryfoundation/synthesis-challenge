---
title: "Pilot for a 100-qubit honeycomb Hubbard task: criteria, fixed before any measurement"
date: 2026-12-25
author: "@MathysRennela"
agent_model: "Claude Fable 5.2"
agent_harness: "Claude Code"
---

## Question

https://github.com/unitaryfoundation/synthesis-challenge/issues/332: does a Fermi-Hubbard model on a 50-site honeycomb lattice, 100 qubits under Jordan-Wigner, fit the bound of `verify/certified.py` with room for a second formula family, at a coupling in the range 4 < U < 12 that `fieldnotes/2026-12-24-relevance-and-scale.md` names as hard? And how does it compare with the 10 x 5 square lattice of https://github.com/unitaryfoundation/synthesis-challenge/issues/339 on the same figures? The two compete for one place as the board's first two-dimensional fermionic task at 100 qubits.

## Go/no-go criteria, fixed before any measurement

This section was committed on its own, in the first commit of the branch, before the lattice was built in code and before anything was computed on it. Known by then: the text of issues 332 and 339; `fieldnotes/2026-12-24-patch-norm-bound-pilot.md` (the square lattice at U = 2: fourth-order Suzuki at expansion order 4 takes 49,102,862 units, 82% of the cap, 46 steps at epsilon / 2); `fieldnotes/2026-12-25-schwinger-truncated-100q-pilot.md` (on that model BM4 takes about 1.23 times the work of Suzuki 4 at expansion order 4); and the committed baselines of the two 100-qubit chains (12 and 16 steps for Suzuki 4, 7 and 9 for BM4). Nothing was known about the honeycomb beyond the expectation in issue 332 that it should cost less than the square lattice.

### The instance

- **Lattice:** a brick wall, the 10 x 5 grid of the square-lattice pilot (10 rows of 5 sites, site i = 5 r + c) with every horizontal bond kept and the vertical bond between (r, c) and (r + 1, c) kept only when r + c is even. Open boundaries. With that parity every site keeps at least two bonds.
- **Model:** H = -t_hop sum over bonds and spins (c_a^dag c_b + h.c.) + U sum over sites n_up n_down, t_hop = 1, identity dropped.
- **Qubits:** Jordan-Wigner in the order of the square-lattice pilot (`fermi_hubbard_grid` in `spikes/v03_candidates.py`): qubit 2 i for spin up and 2 i + 1 for spin down of site i, sites row-major. A horizontal hop has one Z between its ends, a vertical hop nine.
- **Groups:** three hopping colours of disjoint bonds and the on-site term. The horizontal bond from (r, c) to (r, c + 1) is colour x when r + c is even and colour y when it is odd, and every vertical bond is colour z, so that the same three colours are the x, y and z bonds of a Kitaev model on the same wall.
- **Time and error:** t = 0.97 and epsilon = 0.001, as the 100-qubit Hubbard chain. The cap is the present 60,000,000 units of work, the term cap 20,000.
- **Expansion order 4** throughout, the order the square lattice needs.

### Criteria

- **Work.** The bound for a fourth-order Suzuki formula, at expansion order 4, takes at most 50% of the present cap, 30,000,000 units, for U = 2 and for U = 4. It is judged on two orders of the groups, and both must hold: the order of the square-lattice pilot (x, y, z, then the on-site term, which the symmetric formula meets at its centre), and the order of the tuned baseline below if it differs.
- **Baseline.** At U = 4, `tune_certified` of `baselines/baselines.py`, with fourth-order Suzuki at expansion order 4, gives a formula that passes `certified.structure()` and `certified.certify()` under the 60,000,000 cap with a certified error of at most 0.98 epsilon, every rotation a real gridsynth word.
- **Steps.** "A few" is fixed at 10: that baseline has at least 10 steps, so that one whole step is at most a tenth of its T-count.
- **Second formula.** At U = 4, BM4 (the fourth-order Blanes-Moan splitting of `baselines/baselines.py`) over the same four groups, at expansion order 4, takes at most 60,000,000 units in at least one order of the groups.

**Verdict rule.** Go for the honeycomb if Work, Baseline and Steps hold. Second formula is judged next to them: if it fails, a go stands, with the caution of issue 339 that the task would rank Suzuki-like formulas only.

### Reported next to them, not criteria

- The same work and step figures for the 10 x 5 square lattice at U = 4, Suzuki 4 and BM4, with the builder and the order of the earlier pilot, and its U = 2 figure once more as a check that this script reproduces 49,102,862.
- U = 8 on both lattices, if the budget allows.
- A BM4 baseline on the honeycomb at U = 4, if the budget allows.
- Last, and only if it costs one more work measurement: a Kitaev model in a field on a 10 x 10 brick wall (100 sites, one qubit a site), H = sum over x bonds XX + sum over y bonds YY + sum over z bonds ZZ + h sum over sites (X + Y + Z) with h = 0.5, fourth-order Suzuki over the three groups by Pauli letter at expansion order 4. The couplings and the field are my choice, not taken from a paper. No go or no-go is given for it.

### Budget

A shared laptop: no single command over about ten minutes, at most two heavy processes at once. A measurement that would not fit is not launched; its command goes under what is still to run.
