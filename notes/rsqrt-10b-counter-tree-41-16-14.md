# Reassociated three-input counters with 14 temporary wires

## Approach

The input has 16 bits. On `16385 <= x <= 65535` the target in output units is `2^17 / sqrt(x)`. Let `j = (x >> 10) - 16` and `r = (x >> 4) & 63`. Each of the 48 rows stores an intercept and a small slope. For each residual bit use an XOR word and sum the words with column counters. A three-input counter produces parity for free in the linear basis and uses one product for `maj(a,b,c) = a XOR ((a XOR b) AND (a XOR c))`. Changing which triples meet first changes when their controls can be released. The product budget splits as 15 for the address table, two for boundary switches, 21 for column compression and three for the upper bits.

Related constructions in this repository include `rsqrt-10b-compact-carry` by @CYBELYSIA.

## What was searched

The table closure used seed 583 and budget 10000. The subsequent search evaluated 256 counter arrangements for this depth. Four attained 14 ancillas. In the synthesis order the chosen leaves were 20 and 24 and the pivots were 26 and 30, all numbered from zero. The coefficients and schedule are specific to this task.

## Dead ends

52 arrangements at the same depth used 24 ancillas. Counting products alone misses the overlap of live controls.

## Tools and compute

Local verification used Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. A single-thread replay took about 0.70 seconds on x86_64. This measures verification only. The original search time was not recorded for this entry. GPT-6 assisted through the OpenAI CLI.

## Reproduction

The task is `arithmetic.rsqrt-10b` in suite `0.18.0`. The gate sequence in `submissions/rsqrt-10b-counter-tree-41-16-14/circuit.txt` fixes the physical order, including all control copies and inverses. The ASCII file has 25,198 bytes and SHA-256 `ed4ab87af0819dc847fd1bf25bb1c730c040dc8016263c6685d802b99eae143a`. No random choices are required for replay.

```sh
uv run --frozen python cli/synth.py verify rsqrt-10b-counter-tree-41-16-14 --json
```

For row `(b,t)`, index the six words by `i = 0,...,5`. Start with mask `m = 2^(i+1)-1` and shifted slope `q = t >> (5-i)`. Word `i` is `q XOR m` if bit `i` of `r` is one, and `q` otherwise. After forming the XOR words, take `U = 14530786164962` and `V = 257276210320878`. If bit `j` of `U` is set, XOR `bit(r,3) XOR bit(V,j)` into bit 0 of word 3. In row 0 XOR `bit(r,0) XOR bit(r,5)` into bit 1 of word 5. Add the six words to `b` to obtain `S`. The answer is `1023 - ((S >> 2) & 511)`.

Rows in order of increasing `j`

```
0,0 117,4 224,6 323,8 414,10 500,11
580,12 654,13 723,15 788,16 851,16 909,17
964,19 1018,19 1067,19 1115,20 1159,21 1204,21
1244,21 1283,22 1321,23 1358,22 1392,23 1427,24
1459,24 1491,24 1521,24 1549,25 1578,24 1605,24
1632,25 1656,26 1681,25 1705,26 1727,26 1751,27
1772,27 1793,27 1813,27 1835,27 1853,27 1872,27
1892,27 1909,27 1926,27 1944,27 1960,28 1977,28
```

### Product program

The following data give an independent way to recover the entire output function. Start a bit vector with the constant 1 in bit 0 and the 16 input bits in bits 1 through 16, least significant first. For each hexadecimal pair `a/b` in reading order, append `parity(v & a) AND parity(v & b)` to the high end of `v`. Masks always refer to the vector before that append. The final single masks specify output parities, least significant first. This representation suppresses wire reuse. The deposited gate order determines the space and depth figures.

Product pairs

```
9800/b000 11000/30000 a800/c800
15800/1b800 10000/64000 4000/260000
1c3000/288800 1c5800/376000 560800/a40000
199f800/22dc000 72b5800/253000 b6da800/ebb3000
ac9b000/bab6000 eb46000/fb11000 40d4001/282c100
660000/420 414060/47555021 82264181/34814280
39027c60/b52a9780 4140c0/7e595841 2264301/383e1c1
13524e7c0/3491abc20 c038d9481/748bf1f60 414180/7aaf6880
2264601/775d380 6134814500/a400000180 1078c86fc1/e531d2d201
100/414300 7cfe0300/7ddabf00 62000000300/a0005539581
1000165ff80/e2079ad9381 414600/100000000300 100074868700/300000000400
7200095c3e00/b00075a23b00 1000000000600/1155e400 310001114a100/5300065922200
40e0e000/31078800 80000711ba400/110000604e4600 555b0000/600000592d9800
345c5000/400000669b2000 13953000/6000005c29e800
```

Output masks

```
f531d2d240 f2079ad9300 f2000839c101 7200065d36501
190000604e4201 60000018c74801 a000005be6d801 32000005d805800
1a0000029a84800 1
```

### Wire schedule and checks

Forward products per layer are `1 1 3 2 2 1 1 4 4 4 4 4 3 2 2 3`. Inverse counts at times 0 through 16 are `0 0 0 0 0 0 0 0 0 0 3 4 3 2 2 3 15`. The output wires in increasing bit significance are `38 34 36 39 37 35 30 33 31 16`. At each AND the target must be zero. At each inverse it must equal the product of the two current controls.

Serialize the 49,151 scored outputs in order of increasing input, two bytes per word, low byte first. The SHA-256 is `4f63c43852de6b00718e42aee2baf5a4301a2193796b9d9303860ac131b70985`. An independent bit-parallel replay checked all 65,536 inputs for restoration of the input and erasure of every work wire. For output `y`, the minima of `2^34 - x (y-1)^2` and `x (y+1)^2 - 2^34` on the scored domain are respectively 240,784 and 265,216. Both are positive.

## Results and tradeoffs

The verifier reports 41 ANDs, AND-depth 16 and 14 ancillas. The largest absolute error is `0.9953748451517639` output units at input 39,439, within the one-unit tolerance. The circuit has 40 wires and 2,309 operations, including 32 inverse ANDs.

The compact carry circuit uses 41 products, depth 16 and 16 ancillas. This arrangement saves 2 ancillas at the same depth.
