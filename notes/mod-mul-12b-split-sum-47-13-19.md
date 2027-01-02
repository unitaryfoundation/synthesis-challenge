# Split residue tables with a depth-13 carry network

## Approach

The target is the least nonnegative residue of `1337 x` modulo 4093. A bit of weight 4096 folds back as 3, so the carry leaving the high end also affects the two lowest positions. Use three disjoint masks `645, 1074, 2376`. The corresponding four-bit lookups return `(1337 (x & mask) + offset) mod 4093` with offsets `694, 3417, 4078`. The offsets sum to twice the modulus plus 3. Compress the three rows to a parity row and a shifted majority row, account for the offset in the wrap correction and predict the high carries. For a fixed column the carry map is affine in the incoming bit. Its coefficient is the XOR of the two row bits, so coefficients for adjacent segments combine by multiplication.

A separate all-word replay also returns 0, 1337 and 2674 on the three inputs 4093 through 4095 beyond the scored domain.

## What was searched

The prediction starts at column 3. The source columns for the final carries into columns 4 through 11 are `3 3 5 5 5 0 0 0`. Those for the predicted carries into columns 4 through 12 are `0 3 0 0 5 8 9 10 11`. A zero in the first list takes the prediction directly. In the second it omits that column. A negative source uses the difference between the final and predicted carries at its absolute index. The masks and schedule are specific to this multiplier and modulus.

## Dead ends

The starting carry network used 24 ancillas at this count and depth. Erasing each product in strict reverse creation order would keep unnecessary values alive.

## Tools and compute

Local verification used Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. A single-thread replay took about 0.04 seconds on x86_64. This measures verification only. The original search time was not recorded for this entry. GPT-6 assisted through the OpenAI CLI.

## Reproduction

The task is `arithmetic.mod-mul-12b` in suite `0.18.0`. The gate sequence in `submissions/mod-mul-12b-split-sum-47-13-19/circuit.txt` fixes the physical order, including all control copies and inverses. The ASCII file has 19,921 bytes and SHA-256 `dab9923fc9c71aa93b07d94ee27916c9e8187646e80ff58a821d37d7915d6eff`. No random choices are required for replay.

```sh
uv run --frozen python cli/synth.py verify mod-mul-12b-split-sum-47-13-19 --json
```

### Product program

The following data give an independent way to recover the entire output function. Start a bit vector with the constant 1 in bit 0 and the 12 input bits in bits 1 through 12, least significant first. For each hexadecimal pair `a/b` in reading order, append `parity(v & a) AND parity(v & b)` to the high end of `v`. Masks always refer to the vector before that append. The final single masks specify output parities, least significant first. This representation suppresses wire reuse. The deposited gate order determines the space and depth figures.

Product pairs

```
a/402 102/402 4/800
24/44 10/200 20/8000
4d07/4702 8c0b/140b 2c04/2411
8029/1008 a/102 800/60
8000/10000 3870/21154 48043/13
8d909/10281e 20b429/44805b 800000/402
10281e/184109 44805b/602408 10000000/70c8ae2
20000000/a0480e6 90/1010 4181cd49/40805598
2048065/80 a0480e6/10840000b 400000000/28030200b
204a96f/80000319a 205816f/18b 184284fcf6/80204b9fe
20020581ef/e008000003 800007/800212 10000006e0d/4080204f6f8
2000080031c/a200000010b 800529/820719 40806965/40826101
10000002073b/520000800109 100000101bcd9/1001802049df6 800040026c6c/290000000050b
9800040006409/4000000000001 10000000000000/105084284b6f2 9800040006409/100000101bcd9
10000000/20200000080a05 8d909/20200000080a05 20b429/8000008030200b
20000000/8000008030200b 400000000/8000008030200b
```

Output masks

```
980000181b9d0 4000184284fcf6 1005080204d7f3 2020000008960f
100000000186d1d 8000008030b023 20000000064a45a 40000010a4480ef
80000600a0581ed a200080031d 520000020631 2900040826c6f
```

### Wire schedule and checks

Forward products per layer are `3 7 7 5 5 4 3 3 2 1 1 2 4`. Inverse counts at times 0 through 13 are `0 0 0 0 0 0 4 2 4 0 0 3 7 15`. The output wires in increasing bit significance are `23 34 39 32 20 24 12 36 17 42 25 41`. At each AND the target must be zero. At each inverse it must equal the product of the two current controls.

Serialize the 4,093 scored outputs in order of increasing input, two bytes per word, low byte first. The SHA-256 is `bacf0bdc36f832540561d5dd9a8dfc0cbfa68bc34dae43ec7f43def6ada32dd7`. An independent bit-parallel replay checked all 4,096 inputs for restoration of the input and erasure of every work wire.

## Results and tradeoffs

The verifier reports 47 ANDs, AND-depth 13 and 19 ancillas. All 4,093 scored residues are exact. The circuit has 43 wires and 1,945 operations, including 35 inverse ANDs.

The revised allocation saves 5 ancillas at fixed count and depth. The 1,714 CNOTs include the work of changing coordinates.
