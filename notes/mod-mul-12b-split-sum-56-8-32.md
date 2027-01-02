# Split residue tables with a depth-8 carry network

## Approach

The target is the least nonnegative residue of `1337 x` modulo 4093. A bit of weight 4096 folds back as 3, so the carry leaving the high end also affects the two lowest positions. Use three disjoint masks `645, 1074, 2376`. The corresponding four-bit lookups return `(1337 (x & mask) + offset) mod 4093` with offsets `694, 3417, 4078`. The offsets sum to twice the modulus plus 3. Compress the three rows to a parity row and a shifted majority row, account for the offset in the wrap correction and predict the high carries. For a fixed column the carry map is affine in the incoming bit. Its coefficient is the XOR of the two row bits, so coefficients for adjacent segments combine by multiplication.

A separate all-word replay also returns 0, 1337 and 2674 on the three inputs 4093 through 4095 beyond the scored domain.

## What was searched

The prediction starts at column 3. The source columns for the final carries into columns 4 through 11 are `3 1 5 5 5 0 0 0`. Those for the predicted carries into columns 4 through 12 are `0 3 0 0 5 8 9 10 8`. A zero in the first list takes the prediction directly. In the second it omits that column. A negative source uses the difference between the final and predicted carries at its absolute index. The additional raw-carry and enable sources are `0 3 0 0 0 0 0 0` and `0 3 0 0 0 0 0 0`. The masks and schedule are specific to this multiplier and modulus.

## Dead ends

The starting carry network used 34 ancillas at this count and depth. Erasing each product in strict reverse creation order would keep unnecessary values alive.

## Tools and compute

Local verification used Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. A single-thread replay took about 0.05 seconds on x86_64. This measures verification only. The original search time was not recorded for this entry. GPT-6 assisted through the OpenAI CLI.

## Reproduction

The task is `arithmetic.mod-mul-12b` in suite `0.18.0`. The gate sequence in `submissions/mod-mul-12b-split-sum-56-8-32/circuit.txt` fixes the physical order, including all control copies and inverses. The ASCII file has 22,563 bytes and SHA-256 `10a0b74ef53feb30f68dead5faf0e00b76f38531989df589f23b588b81e3a329`. No random choices are required for replay.

```sh
uv run --frozen python cli/synth.py verify mod-mul-12b-split-sum-56-8-32 --json
```

### Product program

The following data give an independent way to recover the entire output function. Start a bit vector with the constant 1 in bit 0 and the 12 input bits in bits 1 through 12, least significant first. For each hexadecimal pair `a/b` in reading order, append `parity(v & a) AND parity(v & b)` to the high end of `v`. Masks always refer to the vector before that append. The final single masks specify output parities, least significant first. This representation suppresses wire reuse. The deposited gate order determines the space and depth figures.

Product pairs

```
a/102 a/402 102/402
4/800 24/44 800/60
10/200 2000/402 20/10000
10000/20000 8d07/8702 10c0b/140b
4c04/4411 10029/1008 90/1010
2007/2212 2529/82719 5870/81154
17ad49/10b598 210043/13 610065/80
63016f/18b 10e965/18e101 819909/100481e
2015429/421005b 61496f/800519a 100481e/1808109
421005b/6004408 1008073b/2018cc6c 1000000000/40e50ae2
2000000000/1006100e6 2006301ef/40000231c 8871fcf6/86159fe
800075cd9/888611df6 1006100e6/1010400000b 40000231c/60000010b
80000000000/4800300400b 100000000000/20000000000 400000000001/2048087176f2
400000ce0d/20000861d6f8 2018cc6c/3000050b 20000000000/1000410002109
2006301ef/2800300000003 4000000000000/2800300000003 8000000000000/1000000000
1000000000/10000000800a05 40000231c/8000060000010b 16000082010c409/8000000000000
16000082010c409/200000000000000 16000082010c409/800075cd9 16000082010c409/400000000001
1008073b/800000410002109 819909/1010000000800a05 2015429/240000800300400b
2000000000/240000800300400b 80000000000/240000800300400b
```

Output masks

```
1600008200779d0 400000008871fcf6 80002040086197f3 101000000081160f
2000000000180cd1d 2400008003015023 4000000000621445a 800000101046100ef
1000008003006301ed 8000060000231d 800000410080631 1000000003018ec6f
```

### Wire schedule and checks

Forward products per layer are `5 9 11 9 6 5 4 7`. Inverse counts at times 0 through 8 are `0 0 0 0 0 2 10 8 24`. The output wires in increasing bit significance are `53 26 37 51 35 41 38 52 21 32 30 33`. At each AND the target must be zero. At each inverse it must equal the product of the two current controls.

Serialize the 4,093 scored outputs in order of increasing input, two bytes per word, low byte first. The SHA-256 is `bacf0bdc36f832540561d5dd9a8dfc0cbfa68bc34dae43ec7f43def6ada32dd7`. An independent bit-parallel replay checked all 4,096 inputs for restoration of the input and erasure of every work wire.

## Results and tradeoffs

The verifier reports 56 ANDs, AND-depth 8 and 32 ancillas. All 4,093 scored residues are exact. The circuit has 56 wires and 2,213 operations, including 44 inverse ANDs.

The revised allocation saves 2 ancillas at fixed count and depth. The 1,940 CNOTs include the work of changing coordinates.
