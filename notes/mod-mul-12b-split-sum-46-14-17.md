# Split residue tables with a depth-14 carry network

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

The task is `arithmetic.mod-mul-12b` in suite `0.18.0`. The gate sequence in `submissions/mod-mul-12b-split-sum-46-14-17/circuit.txt` fixes the physical order, including all control copies and inverses. The ASCII file has 19,627 bytes and SHA-256 `5a61ce67f47b52ce77427e4a36218c0f9708e2d1ab822b4e92ea1c569b7c8b22`. No random choices are required for replay.

```sh
uv run --frozen python cli/synth.py verify mod-mul-12b-split-sum-46-14-17 --json
```

### Product program

The following data give an independent way to recover the entire output function. Start a bit vector with the constant 1 in bit 0 and the 12 input bits in bits 1 through 12, least significant first. For each hexadecimal pair `a/b` in reading order, append `parity(v & a) AND parity(v & b)` to the high end of `v`. Masks always refer to the vector before that append. The final single masks specify output parities, least significant first. This representation suppresses wire reuse. The deposited gate order determines the space and depth figures.

Product pairs

```
a/402 102/402 4/800
24/44 10/200 a/102
800/60 20/8000 8000/10000
4d07/4702 8c0b/140b 2c04/2411
3870/21154 40000/402 8029/1008
108043/13 40d909/2788ae2 80281e/100b429
90/1010 40dcd49/4045598 100b429/180200b
40000000/20c04109 810805b/103080e6 30a96f/8000319a
18434fcf6/8030b9fe 308065/80 103080e6/1800000b
800000000/609002408 1000006e0d/208030f6f8 31816f/18b
40003181ef/1c010000003 40007/40212 4000004031c/c400000010b
40529/60719 4046965/4066101 10000002073b/340000040109
80000009bcd9/800180309df6 400004026c6c/150000000050b 4c00004006409/2000000000001
8000000000000/80308434b6f2 40d909/10020000400a05 40000000/20000000c04109
4c00004006409/80000009bcd9 80281e/20000000c04109 810805b/40000209002408
800000000/40000209002408
```

Output masks

```
4c000000db9d0 8000018434fcf6 800308030d7f3 1002000040960f
20000000c06d1d 10000000180b023 4000020910a45a 2000000183080ef
40000c0103181ed c400004031d 340000020631 1500004066c6f
```

### Wire schedule and checks

Forward products per layer are `6 8 6 5 4 2 2 3 2 1 1 1 2 3`. Inverse counts at times 0 through 14 are `0 0 0 0 0 2 5 0 4 0 0 3 0 7 13`. The output wires in increasing bit significance are `15 31 35 40 12 27 23 37 19 36 24 39`. At each AND the target must be zero. At each inverse it must equal the product of the two current controls.

Serialize the 4,093 scored outputs in order of increasing input, two bytes per word, low byte first. The SHA-256 is `bacf0bdc36f832540561d5dd9a8dfc0cbfa68bc34dae43ec7f43def6ada32dd7`. An independent bit-parallel replay checked all 4,096 inputs for restoration of the input and erasure of every work wire.

## Results and tradeoffs

The verifier reports 46 ANDs, AND-depth 14 and 17 ancillas. All 4,093 scored residues are exact. The circuit has 41 wires and 1,921 operations, including 34 inverse ANDs.

The revised allocation saves 4 ancillas at fixed count and depth. The 1,692 CNOTs include the work of changing coordinates.
