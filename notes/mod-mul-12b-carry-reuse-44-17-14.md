# Output-basis selection and earlier uncomputation of carry products

## Approach

The target is the least nonnegative residue of `1337 x` modulo 4093. A bit of weight 4096 folds back as 3, so the carry leaving the high end also affects the two lowest positions. Use three disjoint masks `645, 1074, 2376`. The corresponding four-bit lookups return `(1337 (x & mask) + offset) mod 4093` with offsets `694, 3417, 4078`. The offsets sum to twice the modulus plus 3. Compress the three rows to a parity row and a shifted majority row, account for the offset in the wrap correction and predict the high carries. For a fixed column the carry map is affine in the incoming bit. Its coefficient is the XOR of the two row bits, so coefficients for adjacent segments combine by multiplication.

This adapts `mod-mul-12b-early-release` by @Sasatds, `mod-mul-12b-suffix-prediction` by @CYBELYSIA. The change concerns the basis of the output space and the time at which intermediate products are erased. Retain twelve independent product coordinates for the outputs. Solve for each other product in the remaining controls and release its target as soon as the last dependent operation allows.

A separate all-word replay also returns 0, 1337 and 2674 on the three inputs 4093 through 4095 beyond the scored domain.

## What was searched

Compare output pivots and inverse schedules while keeping the forward product count at 44 and the depth at 17. The chosen synthesis indices for the retained coordinates, numbered from zero before scheduling, are `2 19 24 27 30 33 35 37 38 39 40 41`. The masks and schedule are specific to this multiplier and modulus.

## Dead ends

The earlier schedules used 17 and 16 ancillas. Releasing a wire on its last forward use alone can destroy a control needed for an inverse.

## Tools and compute

Local verification used Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. A single-thread replay took about 0.05 seconds on x86_64. This measures verification only. The original search time was not recorded for this entry. GPT-6 assisted through the OpenAI CLI.

## Reproduction

The task is `arithmetic.mod-mul-12b` in suite `0.18.0`. The gate sequence in `submissions/mod-mul-12b-carry-reuse-44-17-14/circuit.txt` fixes the physical order, including all control copies and inverses. The ASCII file has 17,559 bytes and SHA-256 `b5d74a8e4774083de8e54ac2dc2c40616c7acb882f30889e8bef79818860b55f`. No random choices are required for replay.

```sh
uv run --frozen python cli/synth.py verify mod-mul-12b-carry-reuse-44-17-14 --json
```

### Product program

The following data give an independent way to recover the entire output function. Start a bit vector with the constant 1 in bit 0 and the 12 input bits in bits 1 through 12, least significant first. For each hexadecimal pair `a/b` in reading order, append `parity(v & a) AND parity(v & b)` to the high end of `v`. Masks always refer to the vector before that append. The final single masks specify output parities, least significant first. This representation suppresses wire reuse. The deposited gate order determines the space and depth figures.

Product pairs

```
102/402 4/800 10/200
24/44 20/4000 4029/1008
9020/2c04 a/102 4000/10000
24043/13 6405b/cef26 100007/100212
224065/80 23416f/18b 6240e6/c4000b
410031c/100873b 22341ef/a400003 a/402
100000/402 100529/108719 100873b/5100109
10000000/2600010b 800/60 c0102965/c010a101
1c000ac6c/70100050b 90/1010 880116d49/80103598
31c0002409/1840015cd9 4022496f/404000119a c0c0327cf6/40402259fe
10000000000/d000225df6 2d07/2702 20040002e0d/440402276f8
831c0002409/74880330a2a 4c0b/140b 100000007909/7831c0002e0c
40000c04/40000411 80004000081e/1900000002109 2000040005429/680004000000b
6405b/a000040040408 6240e6/1000000044000b 22341ef/20000002400003
410031c/4000000600010b 10000000/4000000600010b
```

Output masks

```
39401159d0 1c0c0327cf6 e71c02253fa 7831c0007206
1900040002d1d 6800040005023 a00004006445a 100000006640ef
200000026341ed 4000000610031d 80000005008631 1000003c110ac6f
```

### Wire schedule and checks

Forward products per layer are `3 4 4 4 2 5 3 3 3 3 2 2 1 1 1 1 2`. Inverse counts at times 0 through 17 are `0 0 0 0 0 0 0 6 0 2 7 2 1 2 1 1 1 9`. The output wires in increasing bit significance are `36 26 33 37 22 23 18 12 17 21 14 31`. At each AND the target must be zero. At each inverse it must equal the product of the two current controls.

Serialize the 4,093 scored outputs in order of increasing input, two bytes per word, low byte first. The SHA-256 is `bacf0bdc36f832540561d5dd9a8dfc0cbfa68bc34dae43ec7f43def6ada32dd7`. An independent bit-parallel replay checked all 4,096 inputs for restoration of the input and erasure of every work wire.

## Results and tradeoffs

The verifier reports 44 ANDs, AND-depth 17 and 14 ancillas. All 4,093 scored residues are exact. The circuit has 38 wires and 1,729 operations, including 32 inverse ANDs.

The 16-ancilla schedule used 1,694 operations. This one saves two ancillas at the same product count and depth, with 1,729 operations.
