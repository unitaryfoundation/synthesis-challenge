# Split residue tables with a depth-9 carry network

## Approach

The target is the least nonnegative residue of `1337 x` modulo 4093. A bit of weight 4096 folds back as 3, so the carry leaving the high end also affects the two lowest positions. Use three disjoint masks `645, 1074, 2376`. The corresponding four-bit lookups return `(1337 (x & mask) + offset) mod 4093` with offsets `694, 3417, 4078`. The offsets sum to twice the modulus plus 3. Compress the three rows to a parity row and a shifted majority row, account for the offset in the wrap correction and predict the high carries. For a fixed column the carry map is affine in the incoming bit. Its coefficient is the XOR of the two row bits, so coefficients for adjacent segments combine by multiplication.

A separate all-word replay also returns 0, 1337 and 2674 on the three inputs 4093 through 4095 beyond the scored domain.

## What was searched

The prediction starts at column 3. The source columns for the final carries into columns 4 through 11 are `3 3 5 5 5 0 0 0`. Those for the predicted carries into columns 4 through 12 are `0 3 0 0 5 8 9 10 8`. A zero in the first list takes the prediction directly. In the second it omits that column. A negative source uses the difference between the final and predicted carries at its absolute index. The masks and schedule are specific to this multiplier and modulus.

## Dead ends

The starting carry network used 31 ancillas at this count and depth. Erasing each product in strict reverse creation order would keep unnecessary values alive.

## Tools and compute

Local verification used Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. A single-thread replay took about 0.05 seconds on x86_64. This measures verification only. The original search time was not recorded for this entry. GPT-6 assisted through the OpenAI CLI.

## Reproduction

The task is `arithmetic.mod-mul-12b` in suite `0.18.0`. The gate sequence in `submissions/mod-mul-12b-split-sum-54-9-30/circuit.txt` fixes the physical order, including all control copies and inverses. The ASCII file has 23,278 bytes and SHA-256 `544a537819982a43a580daee188828fbc527554c50afe74c557d291dad63fdfe`. No random choices are required for replay.

```sh
uv run --frozen python cli/synth.py verify mod-mul-12b-split-sum-54-9-30 --json
```

### Product program

The following data give an independent way to recover the entire output function. Start a bit vector with the constant 1 in bit 0 and the 12 input bits in bits 1 through 12, least significant first. For each hexadecimal pair `a/b` in reading order, append `parity(v & a) AND parity(v & b)` to the high end of `v`. Masks always refer to the vector before that append. The final single masks specify output parities, least significant first. This representation suppresses wire reuse. The deposited gate order determines the space and depth figures.

Product pairs

```
a/402 102/402 4/800
24/44 a/102 10/200
20/8000 8000/10000 4d07/4702
8c0b/140b 2c04/2411 8029/1008
800/60 20000/402 20007/20212
20529/60719 3870/41154 88043/13
188065/80 19816f/18b 20d909/40281e
80b429/108805b 90/1010 603cd49/4025598
4026965/4066101 40281e/604109 108805b/1802408
804073b/14046c6c 200000000/22388ae2 400000000/401880e6
801981ef/10002031c 18a96f/80000319a 401880e6/804100000b
10002031c/18000010b 18041afcf6/80018b9fe 200201bcd9/3800189df6
40000000000/24000c0200b 80000000000/10000000000 14046c6c/1800050b
10000000000/400108020109 1000000000001/9028041ab6f2 4000000000000/22000c0000003
100000006e0d/80080018f6f8 801981ef/22000c0000003 58002014006409/20000000000000
10002031c/10000018000010b 200000000/280000000200a05 58002014006409/200201bcd9
58002014006409/1000000000001 804073b/400000108020109 20d909/280000000200a05
80b429/800004000c0200b 400000000/800004000c0200b 40000000000/800004000c0200b
```

Output masks

```
5800201203b9d0 10000018041afcf6 200090080018d7f3 28000000020960f
8000000000606d1d 800004000c0b023 1000000000188a45a 200000080411880ef
400002000c01981ed 10000018002031d 400000108040631 400000001c066c6f
```

### Wire schedule and checks

Forward products per layer are `4 8 10 9 7 4 3 2 7`. Inverse counts at times 0 through 9 are `0 0 0 0 0 0 6 8 3 25`. The output wires in increasing bit significance are `53 34 43 45 39 35 40 44 42 30 28 37`. At each AND the target must be zero. At each inverse it must equal the product of the two current controls.

Serialize the 4,093 scored outputs in order of increasing input, two bytes per word, low byte first. The SHA-256 is `bacf0bdc36f832540561d5dd9a8dfc0cbfa68bc34dae43ec7f43def6ada32dd7`. An independent bit-parallel replay checked all 4,096 inputs for restoration of the input and erasure of every work wire.

## Results and tradeoffs

The verifier reports 54 ANDs, AND-depth 9 and 30 ancillas. All 4,093 scored residues are exact. The circuit has 54 wires and 2,280 operations, including 42 inverse ANDs.

The revised allocation saves 1 ancillas at fixed count and depth. The 2,016 CNOTs include the work of changing coordinates.
