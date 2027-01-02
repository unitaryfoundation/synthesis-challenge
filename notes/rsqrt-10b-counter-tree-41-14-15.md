# Reassociated three-input counters with 15 temporary wires

## Approach

The input has 16 bits. On `16385 <= x <= 65535` the target in output units is `2^17 / sqrt(x)`. Let `j = (x >> 10) - 16` and `r = (x >> 4) & 63`. Each of the 48 rows stores an intercept and a small slope. For each residual bit use an XOR word and sum the words with column counters. A three-input counter produces parity for free in the linear basis and uses one product for `maj(a,b,c) = a XOR ((a XOR b) AND (a XOR c))`. Changing which triples meet first changes when their controls can be released. The product budget splits as 15 for the address table, two for boundary switches, 21 for column compression and three for the upper bits.

Related constructions in this repository include `rsqrt-10b-compact-carry` by @CYBELYSIA.

## What was searched

The table closure used seed 583 and budget 10000. The subsequent search evaluated 256 counter arrangements for this depth. Four attained 15 ancillas. In the synthesis order the chosen leaves were 20 and 24 and the pivots were 26 and 30, all numbered from zero. The coefficients and schedule are specific to this task.

## Dead ends

104 arrangements at the same depth used 24 ancillas. Counting products alone misses the overlap of live controls.

## Tools and compute

Local verification used Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. A single-thread replay took about 0.73 seconds on x86_64. This measures verification only. The original search time was not recorded for this entry. GPT-6 assisted through the OpenAI CLI.

## Reproduction

The task is `arithmetic.rsqrt-10b` in suite `0.18.0`. The gate sequence in `submissions/rsqrt-10b-counter-tree-41-14-15/circuit.txt` fixes the physical order, including all control copies and inverses. The ASCII file has 25,287 bytes and SHA-256 `6417cbf8bbdf3859f6ec6e2a51f9bb354799ec9818c193a26118a97b2c2c09fc`. No random choices are required for replay.

```sh
uv run --frozen python cli/synth.py verify rsqrt-10b-counter-tree-41-14-15 --json
```

For row `(b,t)`, index the six words by `i = 0,...,5`. Start with mask `m = 2^(i+1)-1` and shifted slope `q = t >> (5-i)`. Word `i` is `q XOR m` if bit `i` of `r` is one, and `q` otherwise. After forming the XOR words, take `U = 181767852879942` and `V = 169983621884823`. If bit `j` of `U` is set, XOR `bit(r,3) XOR bit(V,j)` into bit 0 of word 3. In row 0 XOR `bit(r,0) XOR bit(r,5)` into bit 1 of word 5. Add the six words to `b` to obtain `S`. The answer is `1023 - ((S >> 2) & 511)`.

Rows in order of increasing `j`

```
0,0 117,4 224,6 323,8 414,10 500,11
579,12 653,13 724,14 788,16 851,16 910,17
964,18 1016,19 1066,19 1115,20 1159,21 1203,20
1244,22 1283,22 1322,23 1358,22 1393,23 1427,24
1458,23 1490,25 1520,24 1549,24 1578,25 1604,25
1631,24 1656,25 1681,25 1705,25 1728,27 1752,26
1772,27 1794,27 1815,26 1835,27 1855,27 1873,27
1892,27 1910,27 1927,26 1945,27 1960,28 1978,28
```

### Product program

The following data give an independent way to recover the entire output function. Start a bit vector with the constant 1 in bit 0 and the 16 input bits in bits 1 through 16, least significant first. For each hexadecimal pair `a/b` in reading order, append `parity(v & a) AND parity(v & b)` to the high end of `v`. Masks always refer to the vector before that append. The final single masks specify output parities, least significant first. This representation suppresses wire reuse. The deposited gate order determines the space and depth figures.

Product pairs

```
2000/3000 10000/18800 13000/16000
7000/32000 31000/5e800 6000/258800
169000/3c2000 11d000/390800 15ac800/9a5000
964000/2afb800 36aa800/179e000 174c800/cbf5000
adbb000/244800 74a8001/241101 cf56800/b70000
658800/420 5a6060/2441f021 41963180/1eb4a80
3c599461/78019781 195ac000/aab69800 5a60c0/a05fc841
1963300/803b41c0 180463fc0/321d5a421 c387cec81/7a078d761
5a6180/203eea81 1cc5780/109d89ec01 c101eb4d00/14400000180
30bded67c0/1e521d5a5c1 100/5a6300 20648f01/100924a300
c4001963500/142021a8dc41 210291a4f81/1e60019635c0 5a6600/200000000300
2010a3262f00/600000000400 e41082d49001/16210a37c4c80 2000000000600/10203f1400
6201020657100/a600083435a00 100010873d0400/220000a7021600 11bd9000/400010aca0e800
8e354801/400010929a5800 1095468801/4000108b263000
```

Output masks

```
1f59c38c240 1e70288c7ac0 1e61082d49080 e400083193d01
320000a7021201 400010bd6f3801 8000003e2a2801 100001000789000
28000108aa07001 1
```

### Wire schedule and checks

Forward products per layer are `2 3 3 1 2 3 5 5 4 4 3 2 1 3`. Inverse counts at times 0 through 14 are `0 0 0 0 0 0 0 0 3 4 3 2 2 3 15`. The output wires in increasing bit significance are `39 34 37 40 38 32 29 31 33 16`. At each AND the target must be zero. At each inverse it must equal the product of the two current controls.

Serialize the 49,151 scored outputs in order of increasing input, two bytes per word, low byte first. The SHA-256 is `ffe0912b6275d1a611bdea53f23e88cee794129c08e26a977fc4bfdd69ba8fa8`. An independent bit-parallel replay checked all 65,536 inputs for restoration of the input and erasure of every work wire. For output `y`, the minima of `2^34 - x (y-1)^2` and `x (y+1)^2 - 2^34` on the scored domain are respectively 240,784 and 265,216. Both are positive.

## Results and tradeoffs

The verifier reports 41 ANDs, AND-depth 14 and 15 ancillas. The largest absolute error is `0.9953748451517639` output units at input 39,439, within the one-unit tolerance. The circuit has 41 wires and 2,320 operations, including 32 inverse ANDs.

The compact carry circuit uses 41 products, depth 16 and 16 ancillas. This arrangement saves 1 ancilla and two layers.
