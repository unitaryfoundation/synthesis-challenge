# Grouped dyadic cells with parity corrections and depth-30 summation

## Approach

The target is `(131072/pi) asin(exp(-z/8192))` in output units. Use 156 dyadic cells to follow its steep slope near zero and wider intervals in the tail. Group sibling cells in pairs or fours, so 41 indicators suffice. Within a cell approximate the loss from a fixed intercept using nine local bits and six parity corrections.

For any trial slope and curvature, each allowed output interval `[lo,hi]` constrains the intercept to `[8 lo + L, 8 hi + 7 + L]`, where `L` is the loss at that word. Intersect these intervals across the cell. Moving the correction for bits 0 and 4 up one binary place gives more useful common choices for the table. The output stage works with independent parities of the top five bits.

Related constructions in this repository include `arcsin-16b-parallel-sums` by @CYBELYSIA.

## What was searched

For each aligned interval compare a feasible group with the sum of its two child costs. Local bits are aligned by polynomial multiplication over the binary field, using five residue products of costs 5, 1, 3, 6 and 6. The serial upper sum removes the need for longer propagation products. This schedule uses 0 extra helper products for the group selection. The coefficients and schedule are specific to this task.

## Dead ends

A single layer for the five high parities required 174 products, depth 29 and 107 ancillas. A second layer permits a smaller coefficient space.

## Tools and compute

Local verification used Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. A single-thread replay took about 1.62 seconds on x86_64. This measures verification only. The original search time was not recorded for this entry. GPT-6 assisted through the OpenAI CLI.

## Reproduction

The task is `arithmetic.arcsin-16b` in suite `0.18.0`. The gate sequence in `submissions/arcsin-16b-grouped-cells-173-30-106/circuit.txt` fixes the physical order, including all control copies and inverses. The ASCII file has 494,154 bytes and SHA-256 `187adbb927044e3fcdcec82e03f88e2ff0a6c6cb99abcbc6525bb8858bcb3d96`. No random choices are required for replay.

```sh
uv run --frozen python cli/synth.py verify arcsin-16b-grouped-cells-173-30-106 --json
```

Each row below gives `h,t,c,A`. Advance a cursor from zero by `2^h` words per row. Inside the row, read the first nine bits `r0,...,r8` of the local `h`-bit offset from most significant to least significant, padding missing low bits with zero. Start `L` with the sum of `(2 (t >> i) + 1) ri` for `i = 0,...,8`. For each of `(0,1) (0,2) (0,3) (1,2) (0,4) (1,3)` add `(ri XOR rj) (2 (c >> (i+j+b)) + 1) 2^b`. Use `b=1` for `(0,4)` and zero elsewhere. Return `floor((A-L)/8)`.

The consecutive group sizes are `4 2 4 4 4 4 4 2 4 4 4 4 4 4 4 4 4 4 4 4 4 4 4 4 4 4 2 4 4 4 4 4 4 4 4 4 4 2 4 4 4`. The product counts for group selection, alignment, coefficient lookup, summation and high outputs are `37 21 30 80 5`. The incoming carry and eight propagate values arrive at layers `20 19 19 19 19 18 18 18 17`. The eight carry interval lengths are `1 1 1 1 1 1 1 1`. Compute parity masks 12 and 6 first. Combine both with bit 10 for the next control and compute masks 3, 19 and 27. Undo the parity basis by binary elimination.

Cell rows in increasing input order

```
0,0,4,524287 0,1,0,519074 0,5,0,516917 0,7,2,515252
1,589,24,513858 1,488,18,511513 1,426,20,509541 1,384,14,507803
1,361,2,506233 1,331,10,504782 2,617,16,503440 2,550,22,500981
2,508,8,498747 2,475,8,496709 3,871,24,494814 3,786,18,491337
3,724,12,488198 3,671,6,485304 4,1228,30,482619 4,1111,26,477724
4,1017,22,473290 4,947,16,469230 4,888,16,465447 4,842,10,461899
4,797,10,458539 4,758,6,455344 5,1430,28,452305 5,1328,18,446588
5,1246,18,441283 5,1176,12,436305 5,1114,14,431602 5,1062,12,427140
5,1019,8,422892 5,979,10,418823 5,941,12,414912 5,911,8,411149
6,1731,30,407509 6,1630,24,400585 6,1544,18,394063 6,1470,18,387888
6,1404,14,382009 6,1345,12,376390 6,1291,12,371010 6,1247,14,365844
6,1202,10,360861 6,1163,10,356051 6,1127,6,351399 6,1092,6,346891
6,1060,6,342523 6,1032,4,338278 6,1005,6,334152 6,980,4,330139
7,1887,20,326216 7,1799,20,318672 7,1723,16,311474 7,1651,18,304583
7,1586,12,297972 7,1528,14,291624 7,1474,12,285516 7,1424,10,279622
7,1377,10,273928 7,1332,14,268424 7,1290,8,263091 7,1252,8,257928
7,1215,6,252914 7,1181,4,248052 7,1149,4,243329 7,1116,10,238739
7,1087,6,234265 7,1060,6,229918 7,1033,8,225683 7,1007,8,221550
8,1940,20,217512 8,1851,22,209749 8,1767,20,202346 8,1689,18,195277
8,1617,16,188523 8,1550,12,182052 8,1486,16,175859 8,1425,12,169911
8,1369,14,164208 8,1316,12,158729 8,1266,10,153460 8,1218,10,148396
8,1173,10,143518 8,1131,12,138828 8,1090,10,134309 8,1051,4,129942
8,1014,8,125745 8,979,8,121695 8,943,6,117777 8,911,6,114003
8,879,6,110360 8,849,4,106842 8,820,4,103442 8,793,6,100162
8,766,6,96986 8,741,8,93927 8,716,4,90958 8,693,4,88092
9,1318,20,85316 9,1233,20,80041 9,1155,16,75107 9,1081,16,70485
9,1013,16,66155 9,950,14,62097 9,891,14,58296 9,836,12,54736
9,784,12,51394 9,734,12,48251 9,689,10,45310 9,647,8,42551
9,608,10,39965 9,569,10,37528 9,534,8,35246 9,502,8,33105
9,471,6,31090 9,443,8,29206 9,415,6,27428 9,391,4,25766
9,366,6,24202 9,345,6,22736 9,323,2,21353 9,303,4,20056
9,285,4,18842 9,267,4,17701 9,252,4,16630 9,236,0,15618
9,222,0,14671 9,208,0,13783 9,197,2,12951 9,184,4,12167
9,172,2,11425 9,163,0,10736 10,295,8,10081 10,261,8,8901
10,231,6,7851 10,204,4,6932 10,179,6,6116 10,159,4,5398
10,139,4,4764 10,123,2,4202 11,204,12,3707 11,159,10,2888
11,124,6,2248 11,96,6,1755 11,74,4,1366 11,58,0,1063
11,44,0,828 11,35,0,648 11,28,2,509 11,21,0,396
11,16,0,312 11,13,2,245 11,9,0,190 11,7,0,150
```

### Wire schedule and checks

Forward products per layer are `2 2 3 2 2 2 2 1 2 2 3 10 21 4 30 6 9 10 10 9 8 7 6 5 4 3 2 1 2 3`. Inverse counts at times 0 through 30 are `0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 6 4 8 8 9 9 8 6 5 4 3 0 87`. The output wires in increasing bit significance are `132 137 131 130 120 116 113 115 107 104 74 106 105 128 109 108`. At each AND the target must be zero. At each inverse it must equal the product of the two current controls.

Serialize the 65,536 scored outputs in order of increasing input, two bytes per word, low byte first. The SHA-256 is `279bfa9f208f99344bcfed407e898416682d14057843ac5c419ad7616550b14a`. An independent bit-parallel replay checked all 65,536 inputs for restoration of the input and erasure of every work wire. The zero input returns 65,535. Among positive inputs, 33,754 outputs use the lower allowed integer and 31,781 use the upper one.

## Results and tradeoffs

The verifier reports 173 ANDs, AND-depth 30 and 106 ancillas. The largest absolute error is `1.0` output units at input 0, within the one-unit tolerance. The circuit has 138 wires and 42,587 operations, including 157 inverse ANDs.

Compared with 204 products, depth 15 and 172 ancillas in the parallel-sums circuit, this saves 31 products and 66 ancillas for 15 additional layers.
