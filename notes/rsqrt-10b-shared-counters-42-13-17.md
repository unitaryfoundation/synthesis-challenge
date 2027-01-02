# Two boundary adjustments with shared column counters

## Approach

The input has 16 bits. On `16385 <= x <= 65535` the target in output units is `2^17 / sqrt(x)`. Let `j = (x >> 10) - 16` and `r = (x >> 4) & 63`. Each of the 48 rows stores an intercept and a small slope. For each residual bit use an XOR word and sum the words with column counters. A three-input counter produces parity for free in the linear basis and uses one product for `maj(a,b,c) = a XOR ((a XOR b) AND (a XOR c))`. Changing which triples meet first changes when their controls can be released. The table takes 16 products, the exceptional rows use two, and the sum and upper output take 21 and three.

Related constructions in this repository include `rsqrt-10b-pivot-lifetime` by @CYBELYSIA.

## What was searched

The table and the exceptional XOR masks were fitted to the error bands for this task. The carry grouping shares column terms and targets depth 13. The coefficients and schedule are specific to this task.

## Dead ends

The compact 41-product carry arrangement takes 16 layers. The extra lookup product buys an earlier start for the last counters.

## Tools and compute

Local verification used Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. A single-thread replay took about 0.73 seconds on x86_64. This measures verification only. The original search time was not recorded for this entry. GPT-6 assisted through the OpenAI CLI.

## Reproduction

The task is `arithmetic.rsqrt-10b` in suite `0.18.0`. The gate sequence in `submissions/rsqrt-10b-shared-counters-42-13-17/circuit.txt` fixes the physical order, including all control copies and inverses. The ASCII file has 26,942 bytes and SHA-256 `e2f31748a383ce0ce07db2e3a17fbdb7ff7a042a0f7688c452f1a38bd7617a8e`. No random choices are required for replay.

```sh
uv run --frozen python cli/synth.py verify rsqrt-10b-shared-counters-42-13-17 --json
```

For row `(b,t)`, index the six words by `i = 0,...,5`. Start with mask `m = 2^(i+1)-1` and shifted slope `q = t >> (5-i)`. Word `i` is `q XOR m` if bit `i` of `r` is one, and `q` otherwise. In row 0 set the masks at positions 0 and 5 to 3 and 61. In row 1 at position 3 set the mask to 14 and the shifted slope to zero. Apply these substitutions before taking the XOR. Add the six words to `b` to obtain `S`. The answer is `1023 - ((S >> 2) & 511)`.

Rows in order of increasing `j`

```
0,0 117,4 224,6 323,8 414,10 500,11
580,12 653,13 724,14 788,16 851,16 910,17
964,19 1018,19 1066,19 1115,20 1159,21 1204,21
1244,21 1283,22 1321,23 1358,22 1392,23 1426,23
1459,24 1490,24 1521,24 1550,25 1577,24 1605,24
1632,25 1656,26 1682,25 1704,26 1728,26 1751,27
1771,26 1794,27 1815,27 1833,27 1853,27 1873,27
1892,27 1909,27 1928,27 1945,27 1960,28 1977,28
```

### Product program

The following data give an independent way to recover the entire output function. Start a bit vector with the constant 1 in bit 0 and the 16 input bits in bits 1 through 16, least significant first. For each hexadecimal pair `a/b` in reading order, append `parity(v & a) AND parity(v & b)` to the high end of `v`. Masks always refer to the vector before that append. The final single masks specify output parities, least significant first. This representation suppresses wire reuse. The deposited gate order determines the space and depth figures.

Product pairs

```
7000/12000 9800/10000 e000/14000
3c000/45000 4d800/86000 78800/85000
ec800/210000 15a000/671800 1000/278800
89000/e7c800 9c5800/15c8000 b000/473800
1ad2800/ec23000 100/2279800 369800/c569800
549800/53bf000 1a1f800/ac8b000 420/1000b000
359ae020/28070a0 5ff47c01/619920a0 3667a40/7925eea1
12ad78c0/14a42a41 39bb30ac1/48923c1 788f87fc1/b99337be1
1fde7bcfe1/304748b200 12ad7980/a4de7081 a2d72580/16245e01
80a65e0541/40a05757c0 2d0f0ddb501/1c33f6d7ec0 100/2807400
102d0f00/14366201 80002123b00/40016b61781 1c00a2456c00/2cc0a44c3e81
28ec5e201/12ad7e00 40029c689e01/80028ec5e401 1c0029873f300/2cc028cd7df81
138ac5400/4000000000600 c0003a4c4c801/14c003b669b201 20000235dad401/4400030d768601
80000231657001/10c1f3801 80000235635801/18c329001 800000110cf001/1871001
```

Output masks

```
3d369eecec1 3cc0041b6900 3cc029a61c881 1cc0012a012c01
6400030d768200 80000204d14001 10000012d13c001 20000039264a000
400000000010001 1
```

### Wire schedule and checks

Forward products per layer are `3 3 2 3 3 7 4 4 4 3 2 1 3`. Inverse counts at times 0 through 13 are `0 0 0 0 0 0 0 3 3 3 3 3 2 16`. The output wires in increasing bit significance are `40 41 42 38 35 33 29 34 36 16`. At each AND the target must be zero. At each inverse it must equal the product of the two current controls.

Serialize the 49,151 scored outputs in order of increasing input, two bytes per word, low byte first. The SHA-256 is `f0c4945992bb8d0731e9a00efa39b15a64a1ff8e6157492e4b0560edc685f23c`. An independent bit-parallel replay checked all 65,536 inputs for restoration of the input and erasure of every work wire. For output `y`, the minima of `2^34 - x (y-1)^2` and `x (y+1)^2 - 2^34` on the scored domain are respectively 240,784 and 265,216. Both are positive.

## Results and tradeoffs

The verifier reports 42 ANDs, AND-depth 13 and 17 ancillas. The largest absolute error is `0.9953748451517639` output units at input 39,439, within the one-unit tolerance. The circuit has 43 wires and 2,486 operations, including 33 inverse ANDs.

Compared with the 41-product, depth-16, 16-ancilla compact carry circuit this uses one more product and one more ancilla to save three layers.
