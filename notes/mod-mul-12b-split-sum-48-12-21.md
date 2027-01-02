# Split residue tables with a depth-12 carry network

## Approach

The target is the least nonnegative residue of `1337 x` modulo 4093. A bit of weight 4096 folds back as 3, so the carry leaving the high end also affects the two lowest positions. Use three disjoint masks `645, 1074, 2376`. The corresponding four-bit lookups return `(1337 (x & mask) + offset) mod 4093` with offsets `694, 3417, 4078`. The offsets sum to twice the modulus plus 3. Compress the three rows to a parity row and a shifted majority row, account for the offset in the wrap correction and predict the high carries. For a fixed column the carry map is affine in the incoming bit. Its coefficient is the XOR of the two row bits, so coefficients for adjacent segments combine by multiplication.

A separate all-word replay also returns 0, 1337 and 2674 on the three inputs 4093 through 4095 beyond the scored domain.

## What was searched

The prediction starts at column 3. The source columns for the final carries into columns 4 through 11 are `3 4 -3 6 6 0 0 0`. Those for the predicted carries into columns 4 through 12 are `3 0 4 0 6 8 9 10 11`. A zero in the first list takes the prediction directly. In the second it omits that column. A negative source uses the difference between the final and predicted carries at its absolute index. The masks and schedule are specific to this multiplier and modulus.

## Dead ends

The starting carry network used 25 ancillas at this count and depth. Erasing each product in strict reverse creation order would keep unnecessary values alive.

## Tools and compute

Local verification used Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. A single-thread replay took about 0.04 seconds on x86_64. This measures verification only. The original search time was not recorded for this entry. GPT-6 assisted through the OpenAI CLI.

## Reproduction

The task is `arithmetic.mod-mul-12b` in suite `0.18.0`. The gate sequence in `submissions/mod-mul-12b-split-sum-48-12-21/circuit.txt` fixes the physical order, including all control copies and inverses. The ASCII file has 20,135 bytes and SHA-256 `1b753409bad5a8842dc0fad7eda49f5accdebe43d8a741f0a4b1caa38b0cfd60`. No random choices are required for replay.

```sh
uv run --frozen python cli/synth.py verify mod-mul-12b-split-sum-48-12-21 --json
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
40281e/80b429 a/102 80b429/c0200b
10000000/8604109 208805b/41880e6 20000000/402
188065/80 41880e6/600000b 100000000/c2802408
90/1010 22005cd49/220005598 19816f/18b
4001981ef/1c04000003 18a96f/200000319a 622018fcf6/200018b9fe
20000007/20000212 220006965/220026101 802000031c/1840000010b
20000006e0d/4200018f6f8 20000529/20020719 10000005bcd9/106000189df6
8000002073b/288020000109 1000000000001/16222018b6f2 800200026c6c/288000000050b
20d909/10000000 8900200006409/4000000000000 20d909/20400000200a05
10000000000000/204000011c80e7 8900200006409/10000005bcd9 8900200006409/1000000000001
40281e/40000000604109 208805b/800000c2802408 100000000/800000c2802408
```

Output masks

```
890002005b9d0 10000622018fcf6 20006200018d7f3 2040000020960f
40000000606d1d 400000000c0b023 800000c288a45a 8000000061880ef
1000000c041981ed 1842000031d 288000020631 2880220026c6f
```

### Wire schedule and checks

Forward products per layer are `5 7 5 4 5 4 4 3 2 2 3 4`. Inverse counts at times 0 through 12 are `0 0 0 0 2 0 0 2 4 1 2 5 20`. The output wires in increasing bit significance are `33 34 38 43 22 44 29 40 19 26 36 12`. At each AND the target must be zero. At each inverse it must equal the product of the two current controls.

Serialize the 4,093 scored outputs in order of increasing input, two bytes per word, low byte first. The SHA-256 is `bacf0bdc36f832540561d5dd9a8dfc0cbfa68bc34dae43ec7f43def6ada32dd7`. An independent bit-parallel replay checked all 4,096 inputs for restoration of the input and erasure of every work wire.

## Results and tradeoffs

The verifier reports 48 ANDs, AND-depth 12 and 21 ancillas. All 4,093 scored residues are exact. The circuit has 45 wires and 1,967 operations, including 36 inverse ANDs.

The revised allocation saves 4 ancillas at fixed count and depth. The 1,727 CNOTs include the work of changing coordinates.
