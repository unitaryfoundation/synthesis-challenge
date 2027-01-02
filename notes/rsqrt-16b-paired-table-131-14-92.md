# Paired coefficient table and a depth-14 carry schedule

## Approach

On the 49,151 words with `16385 <= x <= 65535`, approximate `2^23 / sqrt(x)` to one output unit. Write `65535-x = 512 J + 256 s + r`. Pair the two 256-word cells at each `J`. The two halves share all functions of the seven-bit row address. A coefficient bit can use the form `L XOR ((s XOR H) AND K)`, where `L,H,K` are parities of the row features.

This choice uses 46 pure columns, including eight affine columns, and 16 mixed products. The lookup therefore takes 38 + 16 = 54 products. Column compression and carry propagation take 71. The upper output logic takes six more. In the adder, store the propagate value for each selected interval and its carry at a fixed incoming bit. Either incoming carry then requires only a linear correction and one product.

Related constructions in this repository include `rsqrt-16b-paired-curvature` by @CYBELYSIA.

## What was searched

Among 62 candidate triples of quadratic parts, the restricted search retained three sets of six after 5,227,199 subset extensions. Use indices 3, 8, 30, 47, 49 and 59, counted from zero. The low-degree rank test leaves room for 15 first-layer products. Compare six carry schedules on the resulting table, with zero to five prefix shortcuts. The coefficients and schedule are specific to this task.

## Dead ends

Changing only the cleanup order in the 139-product paired circuit reduces the ancilla count from 103 to 101 but retains the 60-product lookup. Replacing the lookup saves six products.

## Tools and compute

Local verification used Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. A single-thread replay took about 1.34 seconds on x86_64. This measures verification only. The original search time was not recorded for this entry. GPT-6 assisted through the OpenAI CLI.

## Reproduction

The task is `arithmetic.rsqrt-16b` in suite `0.18.0`. The gate sequence in `submissions/rsqrt-16b-paired-table-131-14-92/circuit.txt` fixes the physical order, including all control copies and inverses. The ASCII file has 248,408 bytes and SHA-256 `6b1f157ebabf0c83f7971b848072e90290842058e2050b170c5ee9ee6ae6503f`. No random choices are required for replay.

```sh
uv run --frozen python cli/synth.py verify rsqrt-16b-paired-table-131-14-92 --json
```

Read each row as `B0,t0,B1,t1` and choose `B,t` by `s`. Put `S = B+6`. For `i = 0,...,7` the masks in order are `15 30 63 127 255 511 1023 2046`. Form `q = (t >> (7-i)) & mask`. Add `mask-q` for a set bit of `r` and `q` for a clear bit. For `J >= 76` subtract `4 (r7 XOR r6) + 2 (r7 XOR r5)` where `ri` denotes bit `i`. Return `floor(S/8)`.

The carry parent overrides, in order, are 6 from 4, 9 from 7, 9 from 6, 12 from 10. Zero-based product coordinates retained in the synthesis ordering are `83 93 108 111 117 120 121 123 124 125 126 127 128 129 130`.

The 96 coefficient rows in increasing address order are

```
260366,896,260879,894 261396,894,261918,892 262442,892,262970,892
263498,890,264034,888 264571,890,265111,888 265656,888,266200,886
266752,886,267305,884 267862,884,268423,882 268986,882,269556,880
270124,880,270702,878 271282,878,271862,878 272445,876,273038,876
273632,874,274226,874 274827,872,275436,872 276044,870,276657,868
277272,868,277896,868 278520,866,279152,864 279785,866,280423,862
281064,862,281715,860 282366,860,283021,860 283680,858,284347,856
285016,856,285692,854 286372,854,287052,852 287745,850,288440,848
289136,848,289840,846 290550,844,291264,844 291988,842,292708,842
293440,838,294176,838 294920,836,295662,836 296416,834,297176,832
297940,830,298708,830 299484,828,300270,828 301056,826,301852,824
302650,822,303457,820 304272,820,305095,818 305920,816,306752,814
307596,812,308441,812 309292,808,310158,806 311024,806,311900,804
312782,800,313674,798 314572,798,315478,794 316392,794,317315,792
318242,790,319182,788 320128,786,321082,782 322044,780,323016,780
323996,776,324987,774 325984,772,326992,770 328011,766,329037,766
330074,764,331120,760 332176,758,333242,754 334315,752,335405,750
336504,748,337609,746 338728,742,339859,738 341000,736,342156,734
343320,732,344496,728 345684,726,346885,720 348100,718,349326,716
350564,712,351820,708 353082,704,354364,702 355658,698,356966,696
358288,692,359624,686 360978,682,362344,678 363727,674,365126,672
366542,668,367972,662 369422,658,370886,656 372367,650,373869,644
375388,642,376926,636 378482,630,380058,626 381654,622,383266,616
384906,612,386564,606 388240,602,389940,594 391664,590,393412,584
395179,578,396974,570 398792,566,400634,558 402502,554,404398,544
406319,540,408267,532 410248,524,412256,518 414290,510,416356,502
418453,494,420582,486 422745,478,424942,470 427169,462,429437,452
431736,442,434076,434 436450,424,438866,414 441324,404,443822,394
446363,382,448946,372 451575,360,454252,348 456977,336,459752,324
462576,310,465454,298 468384,284,471371,270 474416,254,477520,238
480684,224,483914,208 487210,190,490570,174 494006,156,497510,138
501092,118,504750,98 508492,78,512317,56 516228,34,520230,10
```

### Wire schedule and checks

Forward products per layer are `15 7 17 19 16 16 11 5 6 5 2 2 4 6`. Inverse counts at times 0 through 14 are `0 0 0 0 0 0 0 3 4 2 4 3 2 22 76`. The output wires in increasing bit significance are `116 98 103 119 107 120 123 118 55 115 121 72 79 80 81 16`. At each AND the target must be zero. At each inverse it must equal the product of the two current controls.

Serialize the 49,151 scored outputs in order of increasing input, two bytes per word, low byte first. The SHA-256 is `1807fd0330560f94338d24c5529e2f44e2501337480d31801ba8833822a6da5a`. An independent bit-parallel replay checked all 65,536 inputs for restoration of the input and erasure of every work wire. For output `y`, the minima of `2^46 - x (y-1)^2` and `x (y+1)^2 - 2^46` on the scored domain are respectively 196,612 and 2,232,711. Both are positive.

## Results and tradeoffs

The verifier reports 131 ANDs, AND-depth 14 and 92 ancillas. The largest absolute error is `0.9999542213043817` output units at input 65,532, within the one-unit tolerance. The circuit has 124 wires and 22,067 operations, including 116 inverse ANDs.

The earlier paired circuit used 139 products at depth 13 with 103 ancillas. This layout saves 8 products and 11 ancillas at a cost of 1 additional layers.
