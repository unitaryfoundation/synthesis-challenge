---
author: "@MathysRennela"
date: 2026-12-31
verdict: pending
issue: 648
---

# Mg-24 USDB Pauli-target block-encoding census (protons-first vs interleaved)

Using the new deterministic Jordan–Wigner Pauli generator `suite/generate/make_mg24_pauli.py` over `suite/hamiltonians/mg24-usdb-24m.json` (SHA-256 `d0ff351cba6813bb75a2f92cf681dcb097040e22cd2e104ca5d56554f76c6d4b`, `two_body_scale = 0.9173147546424016`, `units = "MeV"`, `delta_target = 0.01`):

| Mode order | Non-identity Pauli terms `K` | Identity coeff (MeV) | `alpha_traceless` (MeV) | `alpha_full` (MeV) | Weight max | Weight median | Weight mean |
|---|---:|---:|---:|---:|---:|---:|---:|
| `protons-first` | 12,892 | -90.5608349731 | 912.6354173207 | 1003.1962522938 | 24 | 9 | 9.1027 |
| `interleaved` | 12,892 | -90.5608349731 | 912.6354173207 | 1003.1962522938 | 24 | 12 | 11.2293 |

## Observation

Both mode orders preserve the exact term count (`K = 12,892`) and Pauli 1-norm (`alpha_traceless = 912.64 MeV`), but **`protons-first` produces shorter Jordan–Wigner strings** (median weight 9 vs 12, mean weight 9.10 vs 11.23) because same-species (pp and nn) two-body terms stay contiguous.

## Open gates before proposing a scored task

1. **Licensing disposition (maintainer decision required):** confirm whether the MIT wrapper over Brown & Richter's published USDB matrix elements (*Phys. Rev. C* 74, 034315 (2006), `doi:10.1103/PhysRevC.74.034315`) suffices before freezing any scored task, and record SPDX/citation metadata.
2. **Competing constructions:** build and verify two competing block-encoding constructions at `delta = 0.01 MeV` before opening a `task-proposal` issue (per `AGENTS.md`).
