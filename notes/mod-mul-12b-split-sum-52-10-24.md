# Split residue tables with a depth-10 carry network

## Approach

The target is the least nonnegative residue of `1337 x` modulo 4093. A bit of weight 4096 folds back as 3, so the carry leaving the high end also affects the two lowest positions. Use three disjoint masks `645, 1074, 2376`. The corresponding four-bit lookups return `(1337 (x & mask) + offset) mod 4093` with offsets `694, 3417, 4078`. The offsets sum to twice the modulus plus 3. Compress the three rows to a parity row and a shifted majority row, account for the offset in the wrap correction and predict the high carries. For a fixed column the carry map is affine in the incoming bit. Its coefficient is the XOR of the two row bits, so coefficients for adjacent segments combine by multiplication.

A separate all-word replay also returns 0, 1337 and 2674 on the three inputs 4093 through 4095 beyond the scored domain.

## What was searched

The prediction starts at column 3. The source columns for the final carries into columns 4 through 11 are `3 -3 5 5 5 0 0 0`. Those for the predicted carries into columns 4 through 12 are `3 4 0 0 5 8 9 8 11`. A zero in the first list takes the prediction directly. In the second it omits that column. A negative source uses the difference between the final and predicted carries at its absolute index. The masks and schedule are specific to this multiplier and modulus.

## Dead ends

The starting carry network used 30 ancillas at this count and depth. Erasing each product in strict reverse creation order would keep unnecessary values alive.

## Tools and compute

Local verification used Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. A single-thread replay took about 0.05 seconds on x86_64. This measures verification only. The original search time was not recorded for this entry. GPT-6 assisted through the OpenAI CLI.

## Reproduction

The task is `arithmetic.mod-mul-12b` in suite `0.18.0`. The gate sequence in `submissions/mod-mul-12b-split-sum-52-10-24/circuit.txt` fixes the physical order, including all control copies and inverses. The ASCII file has 22,617 bytes and SHA-256 `07af1a1320561c2b04a4d4f1a38d53faa95d394db3b94ca73ee5161fa54bf358`. No random choices are required for replay.

```sh
uv run --frozen python cli/synth.py verify mod-mul-12b-split-sum-52-10-24 --json
```

### Product program

The following data give an independent way to recover the entire output function. Start a bit vector with the constant 1 in bit 0 and the 12 input bits in bits 1 through 12, least significant first. For each hexadecimal pair `a/b` in reading order, append `parity(v & a) AND parity(v & b)` to the high end of `v`. Masks always refer to the vector before that append. The final single masks specify output parities, least significant first. This representation suppresses wire reuse. The deposited gate order determines the space and depth figures.

Product pairs

```
a/102 a/402 102/402
4/800 24/44 10/200
800/60 2000/402 20/10000
10000/20000 8d07/8702 4c04/4411
10029/1008 5870/41154 90/1010
10c0b/140b 1bad49/10b598 210043/13
610065/80 63016f/18b 819909/4e90ae2
1015429/221005b 2007/2212 61496f/800519a
221005b/3004408 1000481e/210808109 400000000/406100e6
806301ef/10000231c 2871fcf6/86159fe 10e965/14e101
406100e6/204200000b 10000231c/18000010b 8000000000/401100400b
10000000000/80004073b 100000ce0d/2000861d6f8 2529/42719
400000b5cd9/40028611df6 80004073b/100900002109 400000000000/2800c0000003
2000000000001/610087176f2 806301ef/2800c0000003 100000014cc6c/d00080000050b
819909/1000481e 4104000010c409/10000000000000 10000231c/2000018000010b
4104000010c409/2000000000001 80000000000000/1008000046900e7 4104000010c409/400000b5cd9
819909/100800000800a05 1015429/80000401100400b 400000000/80000401100400b
8000000000/80000401100400b
```

Output masks

```
410400000b79d0 100000002871fcf6 4000210086197f3 10080000081160f
200000001080cd1d 800004011015023 400000000321445a 80000020426100ef
100000800c06301ed 2000018000231d 200000900040631 d00080014ec6f
```

### Wire schedule and checks

Forward products per layer are `6 8 8 7 6 4 3 2 3 5`. Inverse counts at times 0 through 10 are `0 0 0 0 1 2 4 2 2 8 21`. The output wires in increasing bit significance are `15 26 35 45 27 37 20 30 21 42 34 46`. At each AND the target must be zero. At each inverse it must equal the product of the two current controls.

Serialize the 4,093 scored outputs in order of increasing input, two bytes per word, low byte first. The SHA-256 is `bacf0bdc36f832540561d5dd9a8dfc0cbfa68bc34dae43ec7f43def6ada32dd7`. An independent bit-parallel replay checked all 4,096 inputs for restoration of the input and erasure of every work wire.

## Results and tradeoffs

The verifier reports 52 ANDs, AND-depth 10 and 24 ancillas. All 4,093 scored residues are exact. The circuit has 48 wires and 2,222 operations, including 40 inverse ANDs.

The revised allocation saves 6 ancillas at fixed count and depth. The 1,947 CNOTs include the work of changing coordinates.
