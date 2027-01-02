# Split residue tables with a depth-11 carry network

## Approach

The target is the least nonnegative residue of `1337 x` modulo 4093. A bit of weight 4096 folds back as 3, so the carry leaving the high end also affects the two lowest positions. Use three disjoint masks `645, 1074, 2376`. The corresponding four-bit lookups return `(1337 (x & mask) + offset) mod 4093` with offsets `694, 3417, 4078`. The offsets sum to twice the modulus plus 3. Compress the three rows to a parity row and a shifted majority row, account for the offset in the wrap correction and predict the high carries. For a fixed column the carry map is affine in the incoming bit. Its coefficient is the XOR of the two row bits, so coefficients for adjacent segments combine by multiplication.

A separate all-word replay also returns 0, 1337 and 2674 on the three inputs 4093 through 4095 beyond the scored domain.

## What was searched

The prediction starts at column 3. The source columns for the final carries into columns 4 through 11 are `3 3 5 5 5 0 0 0`. Those for the predicted carries into columns 4 through 12 are `0 3 0 0 5 8 9 9 11`. A zero in the first list takes the prediction directly. In the second it omits that column. A negative source uses the difference between the final and predicted carries at its absolute index. The masks and schedule are specific to this multiplier and modulus.

## Dead ends

The starting carry network used 27 ancillas at this count and depth. Erasing each product in strict reverse creation order would keep unnecessary values alive.

## Tools and compute

Local verification used Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. A single-thread replay took about 0.04 seconds on x86_64. This measures verification only. The original search time was not recorded for this entry. GPT-6 assisted through the OpenAI CLI.

## Reproduction

The task is `arithmetic.mod-mul-12b` in suite `0.18.0`. The gate sequence in `submissions/mod-mul-12b-split-sum-50-11-22/circuit.txt` fixes the physical order, including all control copies and inverses. The ASCII file has 20,796 bytes and SHA-256 `ee332b696a447e18afefac517db3bbdc89232a4f4d6698106cb5b7c438fe24de`. No random choices are required for replay.

```sh
uv run --frozen python cli/synth.py verify mod-mul-12b-split-sum-50-11-22 --json
```

### Product program

The following data give an independent way to recover the entire output function. Start a bit vector with the constant 1 in bit 0 and the 12 input bits in bits 1 through 12, least significant first. For each hexadecimal pair `a/b` in reading order, append `parity(v & a) AND parity(v & b)` to the high end of `v`. Masks always refer to the vector before that append. The final single masks specify output parities, least significant first. This representation suppresses wire reuse. The deposited gate order determines the space and depth figures.

Product pairs

```
a/102 a/402 102/402
4/800 800/60 24/44
10/200 2000/402 20/10000
8d07/8702 10c0b/140b 4c04/4411
10029/1008 90/1010 10000/40000
5870/81154 17ad49/10b598 210043/13
419909/80481e 1015429/221005b 821496f/400519a
80481e/c08109 221005b/3004408 80000000/18630ae2
100000000/482100e6 2c31fcf6/c2159fe 2007/2212
8210065/80 825016f/18b 482100e6/84200000b
2000000000/140180400b 20000ce0d/400c21d6f8 10e965/18e101
2000000231c/800008073b 100082501ef/d0040000003 2529/82719
800008073b/28000002109 200000075cd9/20002c211df6 400000000000/83000000010b
4000000000001/20420c3176f2 2000000231c/83000000010b 100000018cc6c/b00800000050b
4120000010c409/10000000000000 4120000010c409/200000075cd9 4120000010c409/4000000000001
80000000/80100000400a05 419909/80100000400a05 1015429/40000040180400b
100000000/40000040180400b 2000000000/40000040180400b
```

Output masks

```
412000000779d0 10000002c31fcf6 20000420c2197f3 8010000041160f
800000000c0cd1d 400000401815023 100000000321445a 200000084a2100ef
40000500482501ed 83000000231d 20028000080631 b00800018ec6f
```

### Wire schedule and checks

Forward products per layer are `4 9 7 6 6 3 4 3 1 3 4`. Inverse counts at times 0 through 11 are `0 0 0 0 0 2 4 2 3 2 5 20`. The output wires in increasing bit significance are `15 25 32 43 22 33 20 39 26 44 38 35`. At each AND the target must be zero. At each inverse it must equal the product of the two current controls.

Serialize the 4,093 scored outputs in order of increasing input, two bytes per word, low byte first. The SHA-256 is `bacf0bdc36f832540561d5dd9a8dfc0cbfa68bc34dae43ec7f43def6ada32dd7`. An independent bit-parallel replay checked all 4,096 inputs for restoration of the input and erasure of every work wire.

## Results and tradeoffs

The verifier reports 50 ANDs, AND-depth 11 and 22 ancillas. All 4,093 scored residues are exact. The circuit has 46 wires and 2,034 operations, including 38 inverse ANDs.

The revised allocation saves 5 ancillas at fixed count and depth. The 1,783 CNOTs include the work of changing coordinates.
