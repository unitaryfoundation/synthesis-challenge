# Split residue tables with a depth-15 carry network

## Approach

The target is the least nonnegative residue of `1337 x` modulo 4093. A bit of weight 4096 folds back as 3, so the carry leaving the high end also affects the two lowest positions. Use three disjoint masks `645, 1074, 2376`. The corresponding four-bit lookups return `(1337 (x & mask) + offset) mod 4093` with offsets `694, 3417, 4078`. The offsets sum to twice the modulus plus 3. Compress the three rows to a parity row and a shifted majority row, account for the offset in the wrap correction and predict the high carries. For a fixed column the carry map is affine in the incoming bit. Its coefficient is the XOR of the two row bits, so coefficients for adjacent segments combine by multiplication.

A separate all-word replay also returns 0, 1337 and 2674 on the three inputs 4093 through 4095 beyond the scored domain.

## What was searched

The prediction starts at column 3. The source columns for the final carries into columns 4 through 11 are `3 4 4 6 6 0 0 0`. Those for the predicted carries into columns 4 through 12 are `3 0 4 0 6 8 9 10 11`. A zero in the first list takes the prediction directly. In the second it omits that column. A negative source uses the difference between the final and predicted carries at its absolute index. The masks and schedule are specific to this multiplier and modulus.

## Dead ends

The starting carry network used 21 ancillas at this count and depth. Erasing each product in strict reverse creation order would keep unnecessary values alive.

## Tools and compute

Local verification used Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. A single-thread replay took about 0.04 seconds on x86_64. This measures verification only. The original search time was not recorded for this entry. GPT-6 assisted through the OpenAI CLI.

## Reproduction

The task is `arithmetic.mod-mul-12b` in suite `0.18.0`. The gate sequence in `submissions/mod-mul-12b-split-sum-45-15-17/circuit.txt` fixes the physical order, including all control copies and inverses. The ASCII file has 19,599 bytes and SHA-256 `036eda03f05611201b6ea98b730536ba598c617cbc456baab9e18e55cfa0eb4e`. No random choices are required for replay.

```sh
uv run --frozen python cli/synth.py verify mod-mul-12b-split-sum-45-15-17 --json
```

### Product program

The following data give an independent way to recover the entire output function. Start a bit vector with the constant 1 in bit 0 and the 12 input bits in bits 1 through 12, least significant first. For each hexadecimal pair `a/b` in reading order, append `parity(v & a) AND parity(v & b)` to the high end of `v`. Masks always refer to the vector before that append. The final single masks specify output parities, least significant first. This representation suppresses wire reuse. The deposited gate order determines the space and depth figures.

Product pairs

```
a/402 102/402 4/800
24/44 10/200 800/60
20/8000 8000/10000 4d07/4702
8c0b/140b 2c04/2411 3870/21154
8029/1008 88043/13 20d909/13c8ae2
40281e/80b429 80b429/c0200b 10000000/8604109
208805b/41880e6 188065/80 41880e6/600000b
80000000/62802408 a/102 19816f/18b
1001981ef/704000003 800000007/800000212 180000031c/310000010b
800000000/402 90/1010 800000529/800020719
400002073b/d800000109 1080005cd49/10800005598 18a96f/2000000319a
10800006965/10800026101 50000026c6c/c400000050b 13080018fcf6/2000018b9fe
c50000006409/40000005bcd9 200000006e0d/102000018f6f8 2000000000000/520000189df6
8c50000006409/163080018b6f2 20d909/14000000200a05 10000000/20000000604109
40281e/20000000604109 208805b/40000022802408 80000000/40000022802408
```

Output masks

```
c4080005b9d0 213080018fcf6 9e7000018b3fa 1400000020960f
20000000606d1d 80000000c0b023 4000002288a45a 1000000061880ef
2000003041981ed 390000031d d000020631 d4800026c6f
```

### Wire schedule and checks

Forward products per layer are `5 7 4 3 3 3 4 4 3 2 1 1 1 1 3`. Inverse counts at times 0 through 15 are `0 0 0 0 0 0 0 6 1 2 2 0 9 0 0 13`. The output wires in increasing bit significance are `36 19 32 37 23 25 22 38 18 31 35 12`. At each AND the target must be zero. At each inverse it must equal the product of the two current controls.

Serialize the 4,093 scored outputs in order of increasing input, two bytes per word, low byte first. The SHA-256 is `bacf0bdc36f832540561d5dd9a8dfc0cbfa68bc34dae43ec7f43def6ada32dd7`. An independent bit-parallel replay checked all 4,096 inputs for restoration of the input and erasure of every work wire.

## Results and tradeoffs

The verifier reports 45 ANDs, AND-depth 15 and 17 ancillas. All 4,093 scored residues are exact. The circuit has 41 wires and 1,917 operations, including 33 inverse ANDs.

The revised allocation saves 4 ancillas at fixed count and depth. The 1,695 CNOTs include the work of changing coordinates.
