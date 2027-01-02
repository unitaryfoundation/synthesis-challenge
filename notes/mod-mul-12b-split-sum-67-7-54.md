# Split residue tables with a depth-7 carry network

## Approach

The target is the least nonnegative residue of `1337 x` modulo 4093. A bit of weight 4096 folds back as 3, so the carry leaving the high end also affects the two lowest positions. Use three disjoint masks `645, 1074, 2376`. The corresponding four-bit lookups return `(1337 (x & mask) + offset) mod 4093` with offsets `694, 3417, 4078`. The offsets sum to twice the modulus plus 3. Compress the three rows to a parity row and a shifted majority row, account for the offset in the wrap correction and predict the high carries. For a fixed column the carry map is affine in the incoming bit. Its coefficient is the XOR of the two row bits, so coefficients for adjacent segments combine by multiplication.

A separate all-word replay also returns 0, 1337 and 2674 on the three inputs 4093 through 4095 beyond the scored domain.

## What was searched

The prediction starts at column 3. The source columns for the final carries into columns 4 through 11 are `1 1 1 1 1 0 0 0`. Those for the predicted carries into columns 4 through 12 are `0 3 0 0 5 8 8 10 8`. A zero in the first list takes the prediction directly. In the second it omits that column. A negative source uses the difference between the final and predicted carries at its absolute index. The additional raw-carry and enable sources are `3 3 5 5 5 0 0 0` and `3 3 3 3 3 0 0 0`. The masks and schedule are specific to this multiplier and modulus.

## Dead ends

A 56-product layout saves thirteen or more ancillas but takes eight layers. Parallel evaluation of the propagation terms accounts for the wider schedule here.

## Tools and compute

Local verification used Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. A single-thread replay took about 0.07 seconds on x86_64. This measures verification only. The original search time was not recorded for this entry. GPT-6 assisted through the OpenAI CLI.

## Reproduction

The task is `arithmetic.mod-mul-12b` in suite `0.18.0`. The gate sequence in `submissions/mod-mul-12b-split-sum-67-7-54/circuit.txt` fixes the physical order, including all control copies and inverses. The ASCII file has 26,443 bytes and SHA-256 `4274f030907fdb1ba67024b87341e4f47ef018c44b9e12556715a7eaef67e0df`. No random choices are required for replay.

```sh
uv run --frozen python cli/synth.py verify mod-mul-12b-split-sum-67-7-54 --json
```

### Product program

The following data give an independent way to recover the entire output function. Start a bit vector with the constant 1 in bit 0 and the 12 input bits in bits 1 through 12, least significant first. For each hexadecimal pair `a/b` in reading order, append `parity(v & a) AND parity(v & b)` to the high end of `v`. Masks always refer to the vector before that append. The final single masks specify output parities, least significant first. This representation suppresses wire reuse. The deposited gate order determines the space and depth figures.

Product pairs

```
a/102 a/402 102/402
4/800 800/60 24/44
10/200 90/1010 2000/402
20/10000 10000/40000 8d07/8702
10c0b/140b 4c04/4411 10029/1008
2007/2212 2529/82719 5870/81154
27ad49/20b598 c1496f/10519a 410043/13
c10065/80 c5016f/18b 20e965/28e101
200481e/3008109 1019909/200481e 841005b/c004408
4015429/841005b 1008073b/2028cc6c 4000000000/41c30ae2
200c100e6/820800000b 10000000000/200c100e6 80000231c/c0000010b
400c501ef/80000231c 80f1fcf6/d159fe 1000075cd9/1080d11df6
4000000000/4015429 100000000000/4200600400b 1008073b/200810002109
400000000000/20000000000 10000ce0d/800000d1d6f8 1000000000001/801100f176f2
2000000000000/841005b 4000000000/100000000000 400c501ef/4080600000003
400000000000/4080600000003 2028cc6c/800003000050b 10000000000000/4080600000003
40000000000000/1019909 1019909/20000001000a05 40000000000000/4000000000
4000000000/20000001000a05 40000000000000/2000000000000 40000000000000/80000000000000
40000000000000/100000000000000 1008073b/400200810002109 180000102020c409/1000075cd9
180000102020c409/1000000000001 180000102020c409/40000000000000 180000102020c409/2000000000000000
180000102020c409/8000000000000000 4015429/1000000200600400b 180000102020c409/20000000000000000
10000000000/1000000200600400b 180000102020c409/40000000000000000 100000000000/1000000200600400b
180000102020c409/80000000000000000
```

Output masks

```
18000010200779d0 200000000080f1fcf6 400000800100d197f3 80002000000101160f
100400000000300cd1d 2010000002006015023 c00000000000c41445a 30000000008208c100ef
c0000000080600c501ed 200000c0000231d 400200810080631 10000000003028ec6f
```

### Wire schedule and checks

Forward products per layer are `8 10 11 8 7 11 12`. Inverse counts at times 0 through 7 are `0 0 0 0 0 0 10 45`. The output wires in increasing bit significance are `59 34 40 41 44 45 50 58 68 56 57 29`. At each AND the target must be zero. At each inverse it must equal the product of the two current controls.

Serialize the 4,093 scored outputs in order of increasing input, two bytes per word, low byte first. The SHA-256 is `bacf0bdc36f832540561d5dd9a8dfc0cbfa68bc34dae43ec7f43def6ada32dd7`. An independent bit-parallel replay checked all 4,096 inputs for restoration of the input and erasure of every work wire.

## Results and tradeoffs

The verifier reports 67 ANDs, AND-depth 7 and 54 ancillas. All 4,093 scored residues are exact. The circuit has 78 wires and 2,728 operations, including 55 inverse ANDs.

Seven product layers require a substantial set of simultaneous controls in this construction. The space figure includes every temporary copy.
