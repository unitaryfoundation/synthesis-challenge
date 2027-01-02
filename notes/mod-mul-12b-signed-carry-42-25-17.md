# Signed carry propagation in a split residue sum at depth 25

## Approach

The target is the least nonnegative residue of `1337 x` modulo 4093. A bit of weight 4096 folds back as 3, so the carry leaving the high end also affects the two lowest positions. Split the input into two disjoint six-bit masks. Compute the residues `A = (1337 (x & 1827) + 3127) mod 4093` and `B = (1337 (x & 2268) + 967) mod 4093`. Their offsets sum to 4094. The sum lies between 203 and 8077, so one bit `q = floor((A+B-1)/4093)` suffices. The exact output is `A+B-1+3q-4096q`.

Only 64 input words propagate an incoming carry through all six high columns. Choose the predictor at bit 6 on those words, propagate it to determine the wrap bit, then run the corrected sum from the low end. A one-product majority uses `a XOR ((a XOR b) AND (a XOR c))`. The signed correction needs three short exception terms, active on 1042, 182 and 9 words respectively. Both carry passes reuse the propagation product for columns 6 and 7.

A separate all-word replay also returns 0, 1337 and 2674 on the three inputs 4093 through 4095 beyond the scored domain.

## What was searched

The two signed schedules use the same residue tables. Varying the span of the carry transfer changes the depth and the number of live intermediate values. The masks and schedule are specific to this multiplier and modulus.

## Dead ends

A predictor that misses even one of the 64 propagating words can change the final residue. The last nine exceptions still require the third correction.

## Tools and compute

Local verification used Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. A single-thread replay took about 0.08 seconds on x86_64. This measures verification only. The original search time was not recorded for this entry. GPT-6 assisted through the OpenAI CLI.

## Reproduction

The task is `arithmetic.mod-mul-12b` in suite `0.18.0`. The gate sequence in `submissions/mod-mul-12b-signed-carry-42-25-17/circuit.txt` fixes the physical order, including all control copies and inverses. The ASCII file has 17,205 bytes and SHA-256 `98a7c35aa4468a990d0d7fd9e398e414b90f69697f251935ac090c66a26ffcbf`. No random choices are required for replay.

```sh
uv run --frozen python cli/synth.py verify mod-mul-12b-signed-carry-42-25-17 --json
```

### Product program

The following data give an independent way to recover the entire output function. Start a bit vector with the constant 1 in bit 0 and the 12 input bits in bits 1 through 12, least significant first. For each hexadecimal pair `a/b` in reading order, append `parity(v & a) AND parity(v & b)` to the high end of `v`. Masks always refer to the vector before that append. The final single masks specify output parities, least significant first. This representation suppresses wire reuse. The deposited gate order determines the space and depth figures.

Product pairs

```
1000/8 2018/1018 4010/20
40/2 8008/10 10044/204
20080/60b8 10000/4 40404/10442
80008/28108 300842/140a00 4a8110/28098
810044/350644 1400128/128 2150646/210806
448e120/80010 b05b/360bd 1008e0b8/f0a0
a8e/18111634 360bd/2d0a0 20000000/c231e364
18014b/3000a61b0 4b83d5/400428098 14d0467/8010281b1
4668b7b/10050a8118 10ab74e4/2004e3857c 4048a130/1100e110
52314d2c/4002900841 8000602/50404 6004e3857c/14002900841
8008000740/1600ed28f38 20000940c02/8a00000 40000000000/c200c428779
20000841c48/e0008840a01 100000850646/40a00 120000243813/620000843c50
820008004e33/1000000007020 20000000/200000000f029 18014b/40001000a61b0
4b83d5/8000000428098 b05b/200000000f029 14d0467/100000010281b1
```

Output masks

```
2014e9f5dd 4052904968 1e00ed28e39 e0008841a09
700000a03453 1820008007e23 200000000f06b 2000000003d0a4
40001001a61f2 80000004382dc 100000010785f6 400000052e8b5b
```

### Wire schedule and checks

Forward products per layer are `2 2 3 2 2 2 1 1 1 3 2 1 1 1 1 1 2 3 3 2 1 1 1 1 2`. Inverse counts at times 0 through 25 are `0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 5 0 0 0 5 0 6 2 1 0 11`. The output wires in increasing bit significance are `36 30 33 37 40 29 32 26 22 24 19 27`. At each AND the target must be zero. At each inverse it must equal the product of the two current controls.

Serialize the 4,093 scored outputs in order of increasing input, two bytes per word, low byte first. The SHA-256 is `bacf0bdc36f832540561d5dd9a8dfc0cbfa68bc34dae43ec7f43def6ada32dd7`. An independent bit-parallel replay checked all 4,096 inputs for restoration of the input and erasure of every work wire.

## Results and tradeoffs

The verifier reports 42 ANDs, AND-depth 25 and 17 ancillas. All 4,093 scored residues are exact. The circuit has 41 wires and 1,776 operations, including 30 inverse ANDs.

The two-column transfer saves two layers relative to a serial 41-product version. It costs one additional product and two more ancillas.
