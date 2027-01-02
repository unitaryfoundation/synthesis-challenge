# Grouped dyadic cells with parity corrections and depth-29 summation

## Approach

The target is `(131072/pi) asin(exp(-z/8192))` in output units. Use 156 dyadic cells to follow its steep slope near zero and wider intervals in the tail. Group sibling cells in pairs or fours, so 41 indicators suffice. Within a cell approximate the loss from a fixed intercept using nine local bits and six parity corrections.

For any trial slope and curvature, each allowed output interval `[lo,hi]` constrains the intercept to `[8 lo + L, 8 hi + 7 + L]`, where `L` is the loss at that word. Intersect these intervals across the cell. Moving the correction for bits 0 and 4 up one binary place gives more useful common choices for the table. The output stage works with independent parities of the top five bits.

Related constructions in this repository include `arcsin-16b-parallel-sums` by @CYBELYSIA.

## What was searched

For each aligned interval compare a feasible group with the sum of its two child costs. Local bits are aligned by polynomial multiplication over the binary field, using five residue products of costs 5, 1, 3, 6 and 6. The serial upper sum removes the need for longer propagation products. This schedule uses 0 extra helper products for the group selection. The coefficients and schedule are specific to this task.

## Dead ends

Requiring all the intermediate masks of the earlier rounding scheme cost 178 products at depth 29 or 200 at depth 15. Only the output parities need to be invertible.

## Tools and compute

Local verification used Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. A single-thread replay took about 1.55 seconds on x86_64. This measures verification only. The original search time was not recorded for this entry. GPT-6 assisted through the OpenAI CLI.

## Reproduction

The task is `arithmetic.arcsin-16b` in suite `0.18.0`. The gate sequence in `submissions/arcsin-16b-grouped-cells-174-29-107/circuit.txt` fixes the physical order, including all control copies and inverses. The ASCII file has 507,626 bytes and SHA-256 `158df5f5cfcd1e02c3ad479ceb457aae705d887cffecfcdfdc1c192c5700934a`. No random choices are required for replay.

```sh
uv run --frozen python cli/synth.py verify arcsin-16b-grouped-cells-174-29-107 --json
```

Each row below gives `h,t,c,A`. Advance a cursor from zero by `2^h` words per row. Inside the row, read the first nine bits `r0,...,r8` of the local `h`-bit offset from most significant to least significant, padding missing low bits with zero. Start `L` with the sum of `(2 (t >> i) + 1) ri` for `i = 0,...,8`. For each of `(0,1) (0,2) (0,3) (1,2) (0,4) (1,3)` add `(ri XOR rj) (2 (c >> (i+j+b)) + 1) 2^b`. Use `b=1` for `(0,4)` and zero elsewhere. Return `floor((A-L)/8)`.

The consecutive group sizes are `4 2 4 4 4 4 4 2 4 4 4 4 4 4 4 4 4 4 4 4 4 4 4 4 4 4 2 4 4 4 4 4 4 4 4 4 4 2 4 4 4`. The product counts for group selection, alignment, coefficient lookup, summation and high outputs are `37 21 31 80 5`. The incoming carry and eight propagate values arrive at layers `20 19 19 19 19 18 18 18 17`. The eight carry interval lengths are `1 1 1 1 1 1 1 1`. Use bit 10 to recover the five high parities with masks 6, 12, 21, 29 and 7 in a single stage. Undo the parity basis by binary elimination.

Cell rows in increasing input order

```
0,5,2,524283 0,7,4,519082 0,7,4,516922 0,1,4,515263
1,607,6,513859 1,488,28,511526 1,422,28,509545 1,384,20,507804
1,340,24,506226 1,329,12,504777 2,613,22,503438 2,552,10,500968
2,510,14,498759 2,470,12,496707 3,868,26,494805 3,785,24,491343
3,723,4,488185 3,670,16,485315 4,1228,30,482618 4,1107,24,477718
4,1017,18,473289 4,947,16,469229 4,887,12,465435 4,838,8,461889
4,796,14,458541 4,762,4,455350 5,1431,28,452305 5,1329,18,446590
5,1244,16,441279 5,1175,16,436304 5,1116,10,431601 5,1065,12,427146
5,1018,10,422891 5,978,8,418822 5,941,4,414906 5,909,6,411145
6,1731,30,407509 6,1630,24,400585 6,1544,18,394063 6,1470,18,387888
6,1404,18,382013 6,1344,12,376392 6,1292,12,371014 6,1245,10,365838
6,1202,10,360859 6,1161,8,356050 6,1126,8,351400 6,1092,10,346899
6,1062,4,342526 6,1031,4,338279 6,1005,6,334156 6,977,4,330135
7,1887,20,326216 7,1799,20,318672 7,1723,16,311474 7,1651,18,304583
7,1587,14,297974 7,1529,12,291626 7,1475,14,285518 7,1423,10,279617
7,1376,8,273926 7,1332,14,268424 7,1290,8,263089 7,1252,8,257930
7,1215,6,252913 7,1180,6,248050 7,1148,6,243329 7,1117,4,238733
7,1088,8,234274 7,1058,4,229914 7,1032,4,225678 7,1008,8,221555
8,1940,20,217512 8,1851,22,209749 8,1767,20,202346 8,1689,18,195277
8,1617,16,188521 8,1548,18,182054 8,1486,16,175859 8,1425,12,169911
8,1369,12,164206 8,1316,14,158731 8,1267,10,153461 8,1219,10,148397
8,1174,10,143521 8,1131,8,138825 8,1089,10,134306 8,1051,8,129947
8,1013,4,125738 8,977,6,121689 8,943,6,117776 8,911,6,114004
8,879,6,110359 8,849,4,106841 8,821,6,103445 8,792,4,100160
8,767,4,96987 8,742,4,93925 8,717,6,90959 8,692,6,88093
9,1318,20,85316 9,1233,20,80041 9,1155,18,75107 9,1081,18,70485
9,1013,18,66155 9,950,12,62097 9,891,14,58296 9,836,12,54736
9,784,12,51394 9,734,12,48251 9,689,10,45310 9,647,8,42551
9,609,8,39966 9,569,10,37528 9,534,8,35246 9,502,8,33105
9,471,6,31090 9,443,8,29206 9,415,6,27428 9,391,4,25766
9,366,6,24202 9,345,6,22736 9,323,2,21353 9,303,4,20058
9,285,4,18842 9,267,4,17701 9,252,4,16630 9,236,0,15618
9,221,4,14671 9,208,0,13783 9,197,2,12951 9,184,4,12167
9,172,2,11427 9,162,2,10735 10,295,8,10081 10,261,8,8901
10,231,6,7851 10,204,4,6932 10,179,6,6116 10,159,4,5398
10,139,4,4764 10,123,6,4206 11,204,12,3708 11,158,8,2886
11,124,6,2248 11,96,6,1755 11,74,4,1366 11,58,0,1063
11,44,2,828 11,34,0,649 11,28,0,509 11,21,2,396
11,16,0,312 11,13,2,245 11,9,0,190 11,7,0,150
```

### Wire schedule and checks

Forward products per layer are `2 2 3 2 2 2 2 1 2 2 3 10 21 4 31 6 9 10 10 9 8 7 6 5 4 3 2 1 5`. Inverse counts at times 0 through 29 are `0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 6 4 8 8 9 9 8 6 5 4 3 88`. The output wires in increasing bit significance are `133 138 132 131 121 117 114 116 108 105 106 107 74 129 110 109`. At each AND the target must be zero. At each inverse it must equal the product of the two current controls.

Serialize the 65,536 scored outputs in order of increasing input, two bytes per word, low byte first. The SHA-256 is `202ed1364c2944c4001fe47a0da42c010b4678828245863e138d60d720b29b07`. An independent bit-parallel replay checked all 65,536 inputs for restoration of the input and erasure of every work wire. The zero input returns 65,535. Among positive inputs, 33,206 outputs use the lower allowed integer and 32,329 use the upper one.

## Results and tradeoffs

The verifier reports 174 ANDs, AND-depth 29 and 107 ancillas. The largest absolute error is `1.0` output units at input 0, within the one-unit tolerance. The circuit has 139 wires and 43,608 operations, including 158 inverse ANDs.

Compared with 204 products, depth 15 and 172 ancillas in the parallel-sums circuit, this saves 30 products and 65 ancillas for 14 additional layers.
