# Four-sheet Pauli lookup with a single late comparison layer

## Approach

Use a uniform superposition on 21 wires. Eight address bits select a row, four bits choose a symmetry image and nine fair coins select between two endpoints. The 16 system wires carry the operation. The lookup rearranges four 64-row sheets subject to equality of their reduced endpoints. A change of ordering preserves the signed multiplicities while letting several columns share products.

Build the low part in layers of 6, 17 and 22 products and form the product of the two high bits in parallel. Another 26 mixed products finish the 72-product lookup. Two endpoint coordinates are invariant. Eleven products choose the rest, each using a correction that depends only on the address. Prepare 13 products before the threshold arrives. Nine disjoint coin indicators have multiplicities 1, 2, 4, ..., 256 and leave one word unused. Combine each indicator with the corresponding threshold bit in one layer of nine products and XOR the results. This realizes every count from 0 to 511.

Prepare disjoint coin indicators during lookup so that the threshold contributes just one late product layer. The position stage uses 17 forward products and 0 exchanges at four T gates each. Spin contributes 96 direct T gates and charge contributes 32. Every product is undone coherently.

This adapts the grouped sampler and spin construction of @Sasatds in `h8-grouped-153-20-201` and `h8-spinpartial-t1152-20-178`, and the shifted construction in `h8-majorana-1048-24-155` by @CYBELYSIA. The changes are in the table ordering, branching and workspace schedule.

## What was searched

Compare four position schedules at 960 T per use and three earlier comparison schedules. Each uses the same normalization and number shift. The table interpolation has rank 17 in 18 rows and 20 columns. A dependent row permits a solution with 26 mixed products. The final choice was checked against the Hamiltonian and error tolerance in the task. The normalization and the shift are specific to this H8 instance.

## Dead ends

With an earlier ordering the lookup needed 73 products. That extra product and its inverse cost eight T gates per use. Preserving a fixed order on the coin words also restricts the available comparisons.

## Tools and compute

Local verification used Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1, with mpmath 1.3.0 for the precision check. A single-thread replay took about 35.41 seconds on x86_64. This measures verification only. The original search time was not recorded for this entry. GPT-6 assisted through the OpenAI CLI.

## Reproduction

The task is `block-encoding.h8-chain-sto3g-16q-delta1e-2` in suite `0.18.0`. The gate sequence in `submissions/h8-four-sheets-1104-20-162/circuit.txt` fixes the physical order, including all control copies and inverses. The ASCII file has 139,471 bytes and SHA-256 `6bf47c423ddb73ed11d06cd8455dc304bb5f9fbf1779e30e5cee4e1a114d1035`. No random choices are required for replay.

```sh
uv run --frozen python cli/synth.py verify h8-four-sheets-1104-20-162 --json
```

Block wires 0 through 7 address the table, 8 through 11 carry the symmetry choices and 12 through 20 are the coin wires. Use system wires 21 through 36. Apply Hadamards to the block wires at both ends. The normalization is `11.058377655964977`. Use the following number-shift declaration, including the one-body matrix in orbital order.

```
{"f":[0.34772442272991677,3.6952373187088336e-05,0.0],"f_at_electrons":0.34802004171541345,"o":{"constant":0.5636627784024043,"one_body":[[-0.034128422930961154,0.000278363018959826,-7.059529228609164e-05,7.102529433544484e-05,-2.0818873607202593e-05,-3.347229137456193e-05,7.572338846514508e-06,-1.5008583868044923e-06],[0.000278363018959826,-0.0526941563129401,0.0014026208041474043,-0.00014557531420485238,0.0006420655182314366,-0.00017064901088533873,-4.418497172900306e-05,7.572338846514508e-06],[-7.059529228609164e-05,0.0014026208041474043,-0.12423434640400859,0.0014369675610684755,-0.0008106290109699401,0.00022092949907103986,-0.00017064901088533873,-3.347229137456193e-05],[7.102529433544484e-05,-0.00014557531420485238,0.0014369675610684755,-0.13696311606750358,0.001359064747934557,-0.0008106290109699401,0.0006420655182314366,-2.0818873607202593e-05],[-2.0818873607202593e-05,0.0006420655182314366,-0.0008106290109699401,0.001359064747934557,-0.13696311606750358,0.0014369675610684755,-0.00014557531420485238,7.102529433544484e-05],[-3.347229137456193e-05,-0.00017064901088533873,0.00022092949907103986,-0.0008106290109699401,0.0014369675610684755,-0.12423434640400859,0.0014026208041474043,-7.059529228609164e-05],[7.572338846514508e-06,-4.418497172900306e-05,-0.00017064901088533873,0.0006420655182314366,-0.00014557531420485238,0.0014026208041474043,-0.0526941563129401,0.000278363018959826],[-1.5008583868044923e-06,7.572338846514508e-06,-3.347229137456193e-05,-2.0818873607202593e-05,7.102529433544484e-05,-7.059529228609164e-05,0.000278363018959826,-0.034128422930961154]]}}
```

### Lookup and branch data

Use hexadecimal parity masks. Start the low vector with bit 0 equal to 1 followed by address bits 0 through 5 in increasing order. For each pair `a/b` in one layer form the product of the parities selected by `a` and `b`. Append the products in reading order, above the preceding bits. Read all masks of one layer on its incoming vector.

Layer 1

```
2/4 2/8
2/10 6/8
6/10 8/20
```

Layer 2

```
30/9ee 36/390
20/ad0 62/1058
6a/1ca4 68/1c02
7c/12fa 52/d20
56/1658 58/15f6
40/cb6 c0/1fb2
cc/1cfa c8/1216
1b8/fe0 30e/1c34
c14/1378
```

Layer 3

```
2/d5040 2/261c20
2/51ac00 2/827c40
2/20111000 4/bd000
4/12b160 4/834040
8/2850 8/390a00
8/116c8c0 10/d4a0
10/23188 20/20702
20/44082 20/984614
40/10022bc 40/80055b0
40/10006738 40/20002414
2000/c214 2000/15346
```

Append address bits 6 and 7 and their product, then append the mixed products below. The resulting vector `v` has 81 coordinates.

```
4fdd18465f0a44/6f8508fd9e2128 46facd1d8ef460/6b934d50603cf2
41e8717004a117/64451ab618444f 4811450b368526/559b4b84a1d876
4225b2d43aaf12/52d342e777efba 4ae885b0a7016a/376faadeffce6d
443feb1737602c/313de5841c3eaa 464e706bef5a6e/3b9ad15b1f5d50
44a3157cd89cc4/3030d4602c03ef 60a1310b089818/5d70a310b905ab
6c68959af0bec7/5b49aaf3c1ef99 6f52ce8c339573/579d23b5c774ef
6961c040044add/54973bfdea1703 6422f1162e6815/5d224e91a73ab4
684a6c438d11e3/58904838f40adf 6f1f1a05546bf1/557dc647f60c80
6ce3935311f2f4/51036446f006ef 64b82294dd25a4/56ea2a42a72234
6b9b68f3e98ebe/5d3fe63d210bc7 650888a7092dae/5596e342aaed9c
6780f855352bf7/13b5d8d25d2549 64a127eef59c63/1a8d9962d2699c
24f5b9a2b1f017/51cb143226c3f7 2cdf20331cab4f/545c6f74ebb909
2078773e9d8050/50bda283f3f6bb 2264c7fa1e7b34/51a0948dcfcbff
```

Read the nine threshold bits, least significant first, as the following parities of `v`.

```
1b688995b55973bbb5e05 1b0fa8a52e00c347c6ddc 8c59d98db3e3686493d0
180000003da2829f4548a 1dfbf4a8816172d137e0d 1e50a200ce77d5c302330
6a4000f50d303e04840 48d000429b806eebd9c 4940004875421682903
```

For each of 256 addresses, the flag selects the second endpoint on exactly that many of the 512 coin words. To check the decoder, form a 13-bit vector from the following base masks. Leave the first two bits unchanged. For `i = 0,...,10` toggle bit `i+2` by `(flag XOR parity(v & p[i])) AND parity(v & d[i])`.

Base masks

```
45c0002158227f7f984 c149005de0f6b3f57cb7 45c0001c8e0cb7e4cd2
0 45c0001c8e0cb7e4cd2 45c0006585c55507a9e
45c0001c8e0cb7e4cd2 45c000a3e54ef61464b 45c00063fdb02db477a
45c000418cb1bdc724d 8dc74ffeee134 c2f7b8c7c72b5
6dd8e609502f5
```

Masks `p`

```
0 5f423fa5ebff8 f6a5d2640f308
72f7178c593b4 67eb83f2b4d2 fa967b31b7894
929604c1182c8 cb3829f5fa4b8 fe581c83b8242
fa96f1573598b c3033ef0586b5
```

Masks `d`

```
1d05736b88e426af8ef91 1884c12a6ced57d 1d6f236e77e38ab0daced
56856e0580e9278ecf34 1d38736b7c7899e0f6727 19c61d63ebf2eb06db838
52b95e20d36f3e670ece 1fcaf9a0bf051b0e3721c 1b0b3f5ee985b4c237372
182202556a4a579bd481d 149000631396bd4daee
```

Use the following output parities on that 13-bit vector in order to get `u0,...,u12`.

```
4b0 166c 169d
1518 b8c 1e3c
1178 f38 1e78
1170 f2c 1000
2
```

The decoder takes symmetry bit 10, `u11,u12`, then `u0` through `u10`, followed by bits 11, 8 and 9. The physical wires in this order are `10 141 104 139 138 136 137 140 135 134 131 133 132 94 11 8 9`. The phase gates and the ordered decoder words are explicit in the circuit. Preserve the order of the Z and X actions when reconstructing a sign.

As a check, undo the common basis conjugation and tally all 2,097,152 labels as signed Pauli words. The 2,320 distinct keys match the grouped circuit. Pack `x | (z << 16) | (sign << 32)` for `(-1)^sign X^x Z^z`. Serialize each key and its multiplicity as two little-endian unsigned 64-bit integers in ascending key order. The SHA-256 is `932598e4a0dced28418ad60d9435e8ace978e8de4854e7a0124670506f7567f3`. This check is in the common basis. The physical error and leakage come from the task verifier.

## Results and tradeoffs

The verifier reports 1,104 T per use, alpha times T `12208.448932185`, T-depth 20 and 162 logical qubits. The certified error is `0.009999894222864346` at tolerance `0.01`. The high-precision bound is `0.00999989422286433` and the reported leakage is `0.0`. Each of 122 ANDs and its inverse costs eight T gates together. Adding 128 direct T gates gives 1,104 T per use. The expanded circuit contains 15,986 gates.

At depth 20 this saves 48 T gates per use and 16 logical qubits against the 1,152 T spin-partial circuit. The precomputed indicators cost nine more forward products than a two-layer finish.
