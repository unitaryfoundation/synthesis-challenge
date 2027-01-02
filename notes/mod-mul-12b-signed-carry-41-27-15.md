# Signed carry propagation in a split residue sum at depth 27

## Approach

The target is the least nonnegative residue of `1337 x` modulo 4093. A bit of weight 4096 folds back as 3, so the carry leaving the high end also affects the two lowest positions. Split the input into two disjoint six-bit masks. Compute the residues `A = (1337 (x & 1827) + 3127) mod 4093` and `B = (1337 (x & 2268) + 967) mod 4093`. Their offsets sum to 4094. The sum lies between 203 and 8077, so one bit `q = floor((A+B-1)/4093)` suffices. The exact output is `A+B-1+3q-4096q`.

Only 64 input words propagate an incoming carry through all six high columns. Choose the predictor at bit 6 on those words, propagate it to determine the wrap bit, then run the corrected sum from the low end. A one-product majority uses `a XOR ((a XOR b) AND (a XOR c))`. The signed correction needs three short exception terms, active on 1042, 182 and 9 words respectively.

A separate all-word replay also returns 0, 1337 and 2674 on the three inputs 4093 through 4095 beyond the scored domain.

## What was searched

The two signed schedules use the same residue tables. Varying the span of the carry transfer changes the depth and the number of live intermediate values. The masks and schedule are specific to this multiplier and modulus.

## Dead ends

A predictor that misses even one of the 64 propagating words can change the final residue. The last nine exceptions still require the third correction.

## Tools and compute

Local verification used Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. A single-thread replay took about 0.09 seconds on x86_64. This measures verification only. The original search time was not recorded for this entry. GPT-6 assisted through the OpenAI CLI.

## Reproduction

The task is `arithmetic.mod-mul-12b` in suite `0.18.0`. The gate sequence in `submissions/mod-mul-12b-signed-carry-41-27-15/circuit.txt` fixes the physical order, including all control copies and inverses. The ASCII file has 17,275 bytes and SHA-256 `579534d212fc948f1281ac1b13f915dea2e065ec4debcb5d04791d251cce05dd`. No random choices are required for replay.

```sh
uv run --frozen python cli/synth.py verify mod-mul-12b-signed-carry-41-27-15 --json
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
448e120/80010 1008e0b8/f0a0 a8e/18111634
b05b/6231533f 360bd/80010046 18014b/100110046
4b83d5/200110206 14d0467/400040603 4668b7b/800210e04
10ab74e4/1000850e07 2048a130/1100e110 32314d2c/2002900841
8000602/50404 3000850e07/a002900841 4008000740/b00ab40443
10000940c02/8a00000 20000000000/61008240c02 10000841c48/70008840a01
80000850646/40a00 90000243813/380000a00443 410008004e33/c80008240600
b05b/1410008000e41 360bd/2000000010046 18014b/4000000110046
4b83d5/8000000110206 14d0467/10000000040603
```

Output masks

```
10108f7ea6 2032904968 f00ab40542 70008841a09
380000a03453 c80008244630 141000800be58 20000000360ff
400000019014f 80000005b8397 100000014c0623 20000004638f3c
```

### Wire schedule and checks

Forward products per layer are `2 2 3 2 2 2 1 1 1 2 1 1 1 1 1 1 1 2 3 3 2 1 1 1 1 1 1`. Inverse counts at times 0 through 27 are `0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 6 0 0 0 5 0 6 0 0 1 0 11`. The output wires in increasing bit significance are `35 29 31 34 38 28 30 22 24 26 19 27`. At each AND the target must be zero. At each inverse it must equal the product of the two current controls.

Serialize the 4,093 scored outputs in order of increasing input, two bytes per word, low byte first. The SHA-256 is `bacf0bdc36f832540561d5dd9a8dfc0cbfa68bc34dae43ec7f43def6ada32dd7`. An independent bit-parallel replay checked all 4,096 inputs for restoration of the input and erasure of every work wire.

## Results and tradeoffs

The verifier reports 41 ANDs, AND-depth 27 and 15 ancillas. All 4,093 scored residues are exact. The circuit has 39 wires and 1,789 operations, including 29 inverse ANDs.

Keeping both traversals serial uses 41 products. Sharing a two-column transfer can reach depth 25, at 42 products and 17 ancillas.
