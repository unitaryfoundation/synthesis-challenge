---
title: "A 100-qubit Hubbard model on a honeycomb lattice fits the certified bound with room for a second formula, a go for #332: Suzuki 4 takes 29% of the cap and BM4 35%, against 82% and 94% to 102% on the 10 x 5 square lattice"
date: 2026-12-25
author: "@MathysRennela"
agent_model: "Claude Fable 5.2"
agent_harness: "Claude Code"
---

## Question

https://github.com/unitaryfoundation/synthesis-challenge/issues/332: does a Fermi-Hubbard model on a 50-site honeycomb lattice, 100 qubits under Jordan-Wigner, fit the bound of `verify/certified.py` with room for a second formula family, at a coupling in the range 4 < U < 12 that `fieldnotes/2026-12-24-relevance-and-scale.md` names as hard? And how does it compare with the 10 x 5 square lattice of https://github.com/unitaryfoundation/synthesis-challenge/issues/339 on the same figures? The two compete for one place as the board's first two-dimensional fermionic task at 100 qubits.

The script is `spikes/honeycomb_hubbard.py`, tested in `tests/test_honeycomb_hubbard.py`, and `spikes/honeycomb_hubbard_runs.txt` holds what every command below printed. It uses `verify/certified.py` and the certified tuning of `baselines/baselines.py` as they stand on `main` at 39de4bc, and builds its task dicts in memory. Nothing under `suite/`, `verify/` or `baselines/` changed.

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

## Verdict in brief

- **Go for the honeycomb.** Work, Baseline and Steps hold, and so does Second formula.
- **Work:** fourth-order Suzuki takes 17,265,060 units, 28.8% of the cap, at U = 2, 4 and 8 alike, and 17,316,246 (28.9%) in the order of the tuned baseline. BM4 takes 21,223,704 (35.4%). Across the six orders of the groups measured, Suzuki 4 takes 26.0% to 28.9% and BM4 31.9% to 35.5%.
- **Baselines at U = 4:** Suzuki 4 passes at 43 steps with T = 11,476,528 and a certified error of 9.270e-4; BM4 at 29 steps with T = 8,754,984 and 9.796e-4.
- **The square lattice on the same rows:** Suzuki 4 takes 49,102,862 units (81.8%), as the earlier pilot found, and 53 steps with T = 18,419,620 at U = 4. BM4 takes 60,396,506 units, 100.7% of the cap, in the earlier pilot's order, and is over the cap in all five orders that `tune_certified` tries. It fits in two of four further orders, at 93.8% and 96.5%, and a BM4 baseline in the first of them passes at 36 steps with T = 14,819,040.
- **So the honeycomb costs 35% of the square lattice's work** for either formula, and 59% to 62% of its T gates, and leaves room for formulas with more factors where the square lattice leaves 6% at best.
- **Expansion order 5 does not fit** the honeycomb either: 76,843,026 units, 128% of the cap.
- **Kitaev in a field, one measurement:** 4,235,950 units, 7.1% of the cap.

## The lattices

`census`, in seconds.

| lattice | bonds | by colour | hexagons or squares | sites of degree 2, 3, 4 | terms | hops of weight 3 | hops of weight 11 | lambda_1 t at U = 2, 4, 8 |
|---|---:|---|---:|---|---:|---:|---:|---|
| honeycomb | 63 | 20 x, 20 y, 23 z | 14 | 24, 26, 0 | 402 | 160 | 92 | 194.97, 267.72, 413.22 |
| square | 85 | 20, 20, 25, 20 | 36 | 4, 22, 24 | 490 | 160 | 180 | 237.65, 310.4, 455.9 |

Both have 100 Z and 50 ZZ terms on the sites. The honeycomb's terms are a subset of the square lattice's, with the same coefficients; what it drops is 88 of the 180 hops that carry nine Z between their ends. The tests check the builder against the fermionic operators at 8 qubits, the square lattice against `fermi_hubbard_grid` of `spikes/v03_candidates.py` term by term, and the bound against the exact error at 8 qubits for both formulas.

## Measurements

Every command is `uv run --frozen --group dev python spikes/honeycomb_hubbard.py` followed by what the tables give. All at expansion order 4 unless stated. The runs were made on a shared laptop at a load average of 7 to 36, so their times are only relative, from 11 s to 110 s for one Hubbard bound; the U = 4 rows of the pilot's order were run again the next day at a load of about 5, with the baselines at U = 2, and those are the seconds quoted in the text. Work units, steps and T-counts are exact and do not depend on the load. Peak memory was 90 to 132 MB at order 4.

An order lists the groups as the symmetric formula meets them, outermost first. In Suzuki 4 the outermost group merges across the five second-order blocks and is met six times a step, the last one five times, and the others ten. "Steps" are the fewest for the formula bound alone to reach epsilon / 2 and 0.98 epsilon, with no words. The order x, y, z, U is the earlier pilot's, colours first and the on-site term at the centre; on the square lattice that is h0, h1, v0, v1, U, with h the two horizontal colours and v the two vertical ones.

### Work on the honeycomb (the Work and Second formula criteria)

`work --lattice honeycomb --u 2 4 --order 4`, `work --lattice honeycomb --u 4 2 8 --order bm4`, `work --lattice honeycomb --u 8 --order 4`, `work --lattice honeycomb --u 2 --order 4 --middle 2`, `work --lattice honeycomb --u 4 --order 4 bm4 --middle 0 2 3`, `work --lattice honeycomb --u 4 --order 4 bm4 --perm 2013 3012` and `work --lattice honeycomb square --u 4 --order o4`.

| U | formula | order | factors | rotations a step | work | of the cap | steps at epsilon / 2 | steps at 0.98 epsilon |
|---:|---|---|---:|---:|---:|---:|---:|---:|
| 2 | Suzuki 4 | x, y, z, U | 31 | 2,950 | 17,265,060 | 28.8% | 36 | 31 |
| 2 | Suzuki 4 | x, z, y, U | 31 | 2,950 | 17,316,246 | 28.9% | 36 | 31 |
| 4 | Suzuki 4 | x, y, z, U | 31 | 2,950 | 17,265,060 | 28.8% | 49 | 42 |
| 4 | Suzuki 4 | x, z, y, U | 31 | 2,950 | 17,316,246 | 28.9% | 49 | 41 |
| 4 | Suzuki 4 | y, x, z, U | 31 | 2,950 | 17,155,556 | 28.6% | 49 | 42 |
| 4 | Suzuki 4 | x, U, y, z | 31 | 3,240 | 16,685,970 | 27.8% | 48 | 41 |
| 4 | Suzuki 4 | z, x, y, U | 31 | 2,902 | 15,620,886 | 26.0% | 49 | 41 |
| 4 | Suzuki 4 | U, x, y, z | 31 | 2,960 | 15,619,242 | 26.0% | 52 | 44 |
| 8 | Suzuki 4 | x, y, z, U | 31 | 2,950 | 17,265,060 | 28.8% | 75 | 63 |
| 2 | BM4 | x, y, z, U | 37 | 3,524 | 21,223,704 | 35.4% | 26 | 22 |
| 4 | BM4 | x, y, z, U | 37 | 3,524 | 21,223,704 | 35.4% | 33 | 28 |
| 4 | BM4 | x, z, y, U | 37 | 3,524 | 21,274,890 | 35.5% | 33 | 28 |
| 4 | BM4 | y, x, z, U | 37 | 3,524 | 21,089,056 | 35.1% | 33 | 28 |
| 4 | BM4 | x, U, y, z | 37 | 3,872 | 20,450,758 | 34.1% | 31 | 27 |
| 4 | BM4 | z, x, y, U | 37 | 3,464 | 19,155,334 | 31.9% | 33 | 28 |
| 4 | BM4 | U, x, y, z | 37 | 3,522 | 19,153,690 | 31.9% | 31 | 26 |
| 8 | BM4 | x, y, z, U | 37 | 3,524 | 21,223,704 | 35.4% | 47 | 39 |
| 4 | O4 | x, y, z, U | 31 | 2,950 | 17,265,060 | 28.8% | 43 | 36 |

- **Work holds.** At U = 2 and at U = 4, Suzuki 4 takes 17,265,060 units in the pilot's order and 17,316,246 in the baseline's (x, z, y, U), both under 30,000,000. At a load of about 5 the pilot's order took 9 s.
- **Second formula holds.** BM4 takes 21,223,704 units at U = 4, 35.4% of the cap, in 11 s at that load, and no order measured takes more than 35.5%.
- **The work does not depend on U.** It counts strings, and the coupling only changes coefficients. The steps do: 36, 49 and 75 for Suzuki 4 at U = 2, 4 and 8.
- **O4**, the splitting of Ostmeyer in `baselines/baselines.py`, has Suzuki's sequence of factors with other weights, so it takes exactly Suzuki's work, and 43 steps against 49.
- **Expansion order 5** (`work --lattice honeycomb --u 4 --order 4 --expansion 5 --cap 120000000`): 76,843,026 units, 128.1% of the cap, 144 s and 159 MB at a high load, for 33 steps at epsilon / 2 instead of 49. It does not fit.

### Baselines on the honeycomb (the Baseline and Steps criteria)

`tune --lattice honeycomb --u 4 --order 4`, `tune --lattice honeycomb --u 4 --order bm4`, `tune --lattice honeycomb --u 8 --order 4 bm4` and `tune --lattice honeycomb --u 2 --order 4 bm4`: `tune_certified` at expansion order 4 with real gridsynth words, each formula written out in the file format, parsed back, and checked by `structure()` and `certify()` under the 60,000,000 cap. `tune_certified` tries four orders, each with one group moved to second place.

| U | formula | order | steps | precision | T-count | T-depth | rotations | distinct angles a step | certified error | formula bound | words | work | of the cap | seconds |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 4 | Suzuki 4 | x, z, y, U | 43 | 2.69e-9 | 11,476,528 | 756,800 | 126,850 | 6 | 9.270e-4 | 8.089e-4 | 1.181e-4 | 17,316,246 | 28.9% | 56 |
| 4 | BM4 | x, z, y, U | 29 | 5.41e-9 | 8,754,984 | 576,056 | 102,196 | 22 | 9.796e-4 | 7.840e-4 | 1.956e-4 | 21,274,890 | 35.5% | 98 |
| 2 | Suzuki 4 | x, z, y, U | 32 | 4.83e-9 | 8,297,600 | 546,176 | 94,400 | 5 | 9.158e-4 | 7.876e-4 | 1.282e-4 | 17,316,246 | 28.9% | 51 |
| 2 | BM4 | x, U, y, z | 20 | 3.99e-9 | 6,726,880 | 301,120 | 77,440 | 21 | 9.762e-4 | 8.496e-4 | 1.266e-4 | 20,450,758 | 34.1% | 54 |
| 8 | Suzuki 4 | x, z, y, U | 65 | 2.03e-9 | 17,431,960 | 1,148,680 | 191,750 | 6 | 9.373e-4 | 8.422e-4 | 9.512e-5 | 17,316,246 | 28.9% | 109 |
| 8 | BM4 | x, z, y, U | 41 | 3.09e-9 | 12,792,328 | 844,272 | 144,484 | 20 | 9.626e-4 | 7.917e-4 | 1.708e-4 | 21,274,890 | 35.5% | 109 |

- **Baseline holds.** At U = 4 the Suzuki 4 baseline passes with a certified error of 9.270e-4, under 0.98 epsilon. `certify()` takes the same 17,316,246 units as the rows of that order.
- **Steps holds.** 43 steps, against the 10 fixed beforehand: one step is 2.3% of the T-count. BM4 has 29.
- **BM4 saves 24% of Suzuki's T gates at U = 4** (19% at U = 2, 27% at U = 8), against 32% to 35% on the two 100-qubit chains and 24% on the truncated Schwinger model (`fieldnotes/2026-12-25-schwinger-truncated-100q-pilot.md`).
- **For scale:** the committed baselines of the 100-qubit Hubbard chain (`submissions/baseline-hubbard-chain-100q-suzuki4-certified/`, `submissions/baseline-hubbard-chain-100q-bm4-certified/`) have 16 and 9 steps and T = 3,018,176 and 2,041,632, at U = 2 and expansion order 6. The honeycomb at U = 4 costs 3.8 and 4.3 times that.

### The square lattice on the same rows

`work --lattice square --u 2 --order 4`, `work --lattice square --u 4 --order 4 bm4`, `work --lattice square --u 8 --order 4 bm4`, `work --lattice square --u 4 --order bm4 --middle 0 2`, the same with `--middle 3 4`, `work --lattice square --u 4 --order bm4 --perm 40123 23014 42301 01423` and `work --lattice square --u 4 --order 4 --perm 23014 40123`.

| U | formula | order | factors | rotations a step | work | of the cap | steps at epsilon / 2 | steps at 0.98 epsilon |
|---:|---|---|---:|---:|---:|---:|---:|---:|
| 2 | Suzuki 4 | h0, h1, v0, v1, U | 41 | 3,830 | 49,102,862 | 81.8% | 46 | 39 |
| 4 | Suzuki 4 | h0, h1, v0, v1, U | 41 | 3,830 | 49,102,862 | 81.8% | 61 | 51 |
| 4 | Suzuki 4 | v0, v1, h0, h1, U | 41 | 3,750 | 45,829,558 | 76.4% | 60 | 51 |
| 4 | Suzuki 4 | U, h0, h1, v0, v1 | 41 | 3,900 | 47,246,852 | 78.7% | 67 | 56 |
| 8 | Suzuki 4 | h0, h1, v0, v1, U | 41 | 3,830 | 49,102,862 | 81.8% | 88 | 74 |
| 4 | O4 | h0, h1, v0, v1, U | 41 | 3,830 | 49,102,862 | 81.8% | 54 | 46 |
| 4 | BM4 | h0, h1, v0, v1, U | 49 | 4,580 | 60,396,506 | 100.7% | 42 | 36 |
| 4 | BM4 | h1, h0, v0, v1, U | 49 | 4,580 | 60,396,506 | 100.7% | 42 | 36 |
| 4 | BM4 | h0, v0, h1, v1, U | 49 | 4,580 | 60,431,358 | 100.7% | 42 | 36 |
| 4 | BM4 | h0, v1, h1, v0, U | 49 | 4,580 | 60,430,448 | 100.7% | 42 | 36 |
| 4 | BM4 | h0, U, h1, v0, v1 | 49 | 5,000 | 61,048,378 | 101.7% | 39 | 33 |
| 4 | BM4 | U, h0, h1, v0, v1 | 49 | 4,650 | 57,882,784 | 96.5% | 39 | 33 |
| 4 | BM4 | v0, v1, h0, h1, U | 49 | 4,480 | 56,252,794 | 93.8% | 42 | 35 |
| 4 | BM4 | U, v0, v1, h0, h1 | 49 | 4,650 | 61,437,390 | 102.4% | 39 | 33 |
| 4 | BM4 | h0, h1, U, v0, v1 | 49 | 5,000 | 61,024,306 | 101.7% | 38 | 33 |
| 8 | BM4 | h0, h1, v0, v1, U | 49 | 4,580 | 60,396,506 | 100.7% | 57 | 48 |

- **The script reproduces the earlier pilot:** 49,102,862 units and 46 steps at U = 2. At a load of about 5, Suzuki 4 took 32 s and BM4 52 s.
- **BM4 is over the cap in the earlier pilot's order, by 396,506 units, 0.7%.** The first five BM4 rows at U = 4 are the five orders that `tune_certified` tries, and all are over, so `baselines/baselines.py` as it stands cannot give this lattice a BM4 baseline under the present cap.
- **BM4 does fit in two of the four further orders,** with the vertical colours outermost (93.8%) or the on-site term outermost (96.5%). So the caution of issue 339 is half right: BM4 can enter, in an order chosen for the cap, with 3.5% to 6.2% of room.
- **A formula with Suzuki's 41 factors fits at 76% to 82%,** O4 among them.

Baselines on the square lattice at U = 4, `tune --lattice square --u 4 --order 4` and `tune --lattice square --u 4 --order bm4 --perm 23014` (the second keeps the one order that `--perm` names, which `tune_certified` does not try by itself):

| formula | order | steps | precision | T-count | T-depth | rotations | distinct angles a step | certified error | work | of the cap | seconds |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Suzuki 4 | h1, h0, v0, v1, U | 53 | 1.56e-9 | 18,419,620 | 2,271,580 | 202,990 | 6 | 9.464e-4 | 49,102,862 | 81.8% | 347 |
| BM4 | v0, v1, h0, h1, U | 36 | 1.92e-9 | 14,819,040 | 1,615,968 | 161,280 | 21 | 9.631e-4 | 56,252,794 | 93.8% | 78 |

### The honeycomb against the square lattice, at U = 4

| figure | honeycomb | square | honeycomb over square |
|---|---:|---:|---:|
| terms | 402 | 490 | 0.82 |
| Suzuki 4: work, pilot's order | 17,265,060 (28.8%) | 49,102,862 (81.8%) | 0.352 |
| BM4: work, pilot's order | 21,223,704 (35.4%) | 60,396,506 (100.7%) | 0.351 |
| BM4: work, cheapest order measured | 19,153,690 (31.9%) | 56,252,794 (93.8%) | 0.341 |
| BM4 over Suzuki 4, work | 1.229 | 1.230 | |
| Suzuki 4: seconds, pilot's order, load about 5 | 9 | 32 | |
| BM4: seconds, pilot's order, load about 5 | 11 | 52 | |
| Suzuki 4: steps at epsilon / 2 | 49 | 61 | 0.80 |
| BM4: steps at epsilon / 2 | 33 | 42 | 0.79 |
| Suzuki 4 baseline: steps, T-count | 43, 11,476,528 | 53, 18,419,620 | 0.623 |
| BM4 baseline: steps, T-count | 29, 8,754,984 | 36, 14,819,040 | 0.591 |
| Suzuki 4 baseline: T-depth | 756,800 | 2,271,580 | 0.333 |
| BM4 over Suzuki 4, T-count | 0.763 | 0.805 | |
| U = 8, Suzuki 4: steps at epsilon / 2 | 75 | 88 | 0.85 |
| U = 8, BM4: steps at epsilon / 2 | 47 | 57 | 0.82 |

The work falls to 35% where the terms fall to 82%, because what the honeycomb drops is the long hops: 92 strings of weight 11 against 180. The steps fall by a fifth, so the honeycomb is not a much easier simulation; it is a much cheaper bound.

### What an entry could vary

- **The formula.** Suzuki 4, O4 and BM4 all fit, at 49, 43 and 33 steps for the bound at epsilon / 2. BM4's 37 factors cost 21 million units, so by proportion a formula of about 100 factors of this kind would still fit; that is an estimate, not a measurement.
- **The order of the groups.** Six of the 24 orders were measured. They change the work by 11% (15.6 to 17.3 million for Suzuki 4), the rotations a step by 12% (2,902 to 3,240) and the steps a little (48 to 52). The two cheapest in work, with z or the on-site term outermost, are not among the four that `tune_certified` tries.
- **The steps and the precision,** as on every certified task.
- **Not the words.** A Suzuki step has 6 distinct angles (5 at U = 2, as on the Hubbard chain) and a BM4 step 22: every hop has one coefficient and so has every on-site term. The equal-angle risk that issue 332 names is real, and a choice of precision per rotation has nothing to work on until certified local blocks exist (https://github.com/unitaryfoundation/synthesis-challenge/issues/279).

### Kitaev model in a field

`kitaev`: one measurement, as fixed beforehand. On a 10 x 10 brick wall, 100 sites and one qubit a site, with 45 bonds of each colour and h = 0.5: 435 terms, Suzuki 4 over the three groups by Pauli letter in the order X, Y, Z, 21 factors and 3,045 rotations a step, **4,235,950 units of work, 7.1% of the cap**, in 6 s. No time was fixed for it; at t = 0.4, the time of the Ising lattice task and only an illustration, the bound reaches epsilon / 2 in 20 steps. At expansion order 4 that is about the 6% that issue 332 quotes for the Ising lattice; orders 5 and 6 were not measured. It has the Ising lattice's caveat: each factor has two angles, a bond's and the field's. No verdict is given, as fixed beforehand.

## Verdict: go

By the rule fixed above, with every criterion as committed:

| criterion | measured | holds |
|---|---|---|
| Work, U = 2 | 17,265,060 (pilot's order) and 17,316,246 (baseline's order), at most 30,000,000 | yes |
| Work, U = 4 | 17,265,060 and 17,316,246, at most 30,000,000 | yes |
| Baseline, U = 4 | certified error 9.270e-4, at most 9.8e-4, real gridsynth words, 17,316,246 units in `certify()` | yes |
| Steps | 43, at least 10 | yes |
| Second formula, U = 4 | BM4 at 21,223,704 units, at most 60,000,000; its baseline passes at 9.796e-4 | yes |

The honeycomb lattice fits the present bound and cap at expansion order 4 with room for a second formula and more. On the choice between issues 332 and 339 these figures say: the honeycomb can rank formulas of different length under the present cap, at 26% to 36% of it; the square lattice can rank Suzuki-length formulas at 76% to 82%, and BM4 only in an order of the groups picked to fit, unless its cap is raised. The nine BM4 orders measured on the square lattice take at most 61,437,390 units, so a cap of 62 million would admit them all, with no room beyond. Which lattice the board wants is the maintainers' decision; the square lattice is the harder instance, at 1.6 to 1.7 times the T gates.

## Since these measurements: suite 0.5.0

On 2026-12-26 this branch was merged with `main` at 56dde0e. Suite 0.5.0 there has added the square lattice as a task, `lattice-evolution.hubbard-10x5-100q-t0.97-eps1e-3`, at U = 4. So the choice between issues 332 and 339 is made, and a honeycomb task would now be a second two-dimensional Hubbard board. Nothing above was measured again after the merge. What the figures above still bear on:

- **A BM4 baseline for the square-lattice task.** Its one baseline is `submissions/baseline-hubbard-10x5-100q-suzuki4-certified/`, at 53 steps and 18,419,620 T, the Suzuki 4 row measured here. BM4 runs over the cap in the five orders of the groups that `tune_certified` tries. In the order v0, v1, h0, h1, U it takes 56,252,794 units, 93.8% of the cap, and the tuned formula has 36 steps and 14,819,040 T, 19.5% fewer than the Suzuki baseline. The spike's square lattice has the task's 490 non-identity terms and its lambda_1 t of 310.4, but that formula was not certified against the task file itself.
- **The cap.** A cap of 62 million would admit all nine BM4 orders measured, as said above.
- **The tooling.** `baselines/baselines.py` now has a grouping by hopping colours and an expansion order per model, so of the two changes listed in the next section only a rule for three colours is still missing.

## What a suite change would contain

By the path issue 332 gives, in a maintainer's pull request:

- **A builder** in `suite/generate/build_suite.py` that reproduces `hubbard_groups(brick_wall(10, 5), 50, U)` of the spike, and the task file. The coupling is to be decided: at U = 4 the baselines are 43 steps (T = 11,476,528) and 29 steps (T = 8,754,984); at U = 8, 65 and 41 steps (T = 17,431,960 and 12,792,328); at U = 2, 32 and 20.
- **Two changes to `baselines/baselines.py`,** which the spike works around for the length of a call: `split_terms` returns at most three groups and has no rule for hopping colours, and `CERTIFIED_EXPANSION` is 6 for every task where this one needs 4, as the square lattice and the truncated Schwinger model do.
- **The cap** from `calibration/calibrate_caps.py` on the pinned runner. At the present 60,000,000 the baselines use 28.9% and 35.5%.
- The task page in `site/` and a re-pinned `verify/validator_manifest.json`.

## What is still to run

Nothing was held back by the budget: no command needed more than six minutes. Not run, because the question did not need them:

- A Suzuki 4 or BM4 baseline on the square lattice at U = 8: `tune --lattice square --u 8 --order 4`, by my estimate about six minutes on a busy machine, and `tune --lattice square --u 8 --order bm4 --perm 23014`.
- The other 18 orders of the honeycomb's groups and the other 111 of the square lattice's, with `work --perm`.

## What this does not show

- No cap was calibrated on the pinned runner, and nothing was written under `submissions/` or `suite/`. Times are from a shared laptop.
- One layout only: open boundaries, this parity of the removed vertical bonds, this colouring and this order of the qubits. The periodic geometry of the paper that issue 332 cites was not built, and that paper was not read for this note; what is said of it here is from the issue.
- The bound's tightness on this model was not measured. The tests check only that it is above the exact error at 8 qubits.
- Whether an order of the groups exists on the square lattice that leaves BM4 real room: nine of 120 were measured.
- T-depth follows the file order of the terms in a factor, laid out here by one greedy pass and not optimised.
- The Kitaev figure is one work measurement with couplings of my choosing: no time by a rule, no baseline, no other order of the groups.
- The bound's arithmetic is in doubles with the rounding allowance of `verify/certified.py`, as for every certified task.
