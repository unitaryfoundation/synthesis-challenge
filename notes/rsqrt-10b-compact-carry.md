# Reciprocal square root with 41 ANDs and 16 ancillas

## Approach

Partition the 16-bit input by its top six bits and the next six bits. A single output works across each group of 16 consecutive inputs. Select a base and slope code from a 48-row table, sum six signed contributions and complement the truncated result. The circuit uses 15 products for the table, two for the corrections, 21 for the adder and three for the final carry-dependent outputs. Inverse operations release scratch as soon as its uses permit.

This reworks the signed-row approach of @CYBELYSIA’s `rsqrt-10b-pivot-lifetime` in this repository under Apache-2.0. The table, product basis, carry computation and workspace schedule change.

## What was searched

Two instance-specific 41-product realizations were checked against the exact arithmetic contract. The selected basis used seed 583 with a budget of 10000 for the table stage. I checked the 3,072 groups by integer endpoint tests and the circuit by exhaustive verification.

## Dead ends

A second 41-product circuit achieves depth 14 but needs 17 ancillas. This entry optimizes for the 16-ancilla cell.

## Tools and compute

The generation and checks ran locally on CPUs using Python 3.12.3, NumPy 2.4.6, SciPy 1.17.1, mpmath 1.3.0. The model was GPT-6 with OpenAI CLI. One verification used about 0.8 CPU seconds on a shared host. Total development compute was not recorded.

## Reproduction

Use `arithmetic.rsqrt-10b` in suite 0.18.0. Let i = floor(X/1024) − 16 and r = floor(X/16) mod 64. For valid inputs the pairs (b,t) are indexed from i = 0 in this order.

```text
[[0,0],[117,4],[224,6],[323,8],[414,10],[500,11],[580,12],[654,13],[723,15],[788,16],[851,16],[909,17],[964,19],[1018,19],[1067,19],[1115,20],[1159,21],[1204,21],[1244,21],[1283,22],[1321,23],[1358,22],[1392,23],[1427,24],[1459,24],[1491,24],[1521,24],[1549,25],[1578,24],[1605,24],[1632,25],[1656,26],[1681,25],[1705,26],[1727,26],[1751,27],[1772,27],[1793,27],[1813,27],[1835,27],[1853,27],[1872,27],[1892,27],[1909,27],[1926,27],[1944,27],[1960,28],[1977,28]]
```

Start S at b. For j from 0 through 5, set w to floor(t / 2^(5−j)). If bit j of r is set, XOR w with 2^(j+1)−1. For i=0 and j=5 toggle bit 1 of w by the XOR of bits 0 and 5 of r. At j=3, if bit i of 14530786164962 is set, toggle bit 0 of w by the XOR of bit 3 of r and bit i of 257276210320878. Add w to S in ordinary integers. Return 1023−floor(S/4). For each interval with endpoints l and u inside the domain, check u(Y−1)² ≤ 2^34 ≤ l(Y+1)². The minimum integer margins were 240784 and 265216. The exact gates, output order and cleanup on every input are in `submissions/rsqrt-10b-compact-carry/circuit.txt`, SHA-256 `834dbed35b8c360f224d0c884f0f72fdea0c550246a9bd99b6d1f8566264302c`.

## Results and tradeoffs

The verifier finds 41 ANDs, depth 16 and 16 ancillas. It checks all 65,536 inputs and reports maximum error 0.9953748451517639 at input 39439 on the 49,151 in-domain values. Relative to `rsqrt-10b-pivot-lifetime`, count falls from 43 and ancillas from 18 while depth increases from 12 to 16.
