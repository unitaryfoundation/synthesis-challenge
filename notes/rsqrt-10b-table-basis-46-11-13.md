# Reversible table basis change with three recomputed products

## Approach

The input has 16 bits. On `16385 <= x <= 65535` the target in output units is `2^17 / sqrt(x)`. This circuit adapts `rsqrt-cubic-switch-43-11-17` by @Sasatds. Preserve its output on every scored word. The upper six input bits give a 64-row table, of which rows 16 through 63 determine the answer. The first three stages form 3, 5 and 9 products. Two conditional substitutions, 21 products for column reduction and three upper outputs complete the initial 43.

The space saving comes from choosing the table values on the other 16 addresses. After layer 5 the later operations need only a subspace of the table. The functional selecting coordinates 7, 14 and 15 vanishes on that subspace. Change basis before erasing one direction, then switch to a second product basis for cleanup. The reverse identities must hold on all 64 addresses, including the 16 unconstrained rows.

## What was searched

For the chosen discarded direction, 632 early choices and 80 completions give 50,560 maps. Exactly one reaches rank five for the last group of inverse products in this restricted search. The remaining 16 table products admit a construction in groups of 3, 4, 4 and 5, to be undone in reverse order. The coefficients and schedule are specific to this task.

## Dead ends

Toggling the low bit of the first row mask leaves the scored rows unchanged but prevents the reverse construction from spanning the required 23 dimensions.

## Tools and compute

Local verification used Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. A single-thread replay took about 0.72 seconds on x86_64. This measures verification only. The original search time was not recorded for this entry. GPT-6 assisted through the OpenAI CLI.

## Reproduction

The task is `arithmetic.rsqrt-10b` in suite `0.18.0`. The gate sequence in `submissions/rsqrt-10b-table-basis-46-11-13/circuit.txt` fixes the physical order, including all control copies and inverses. The ASCII file has 27,900 bytes and SHA-256 `97857c2280b78feab83dd53473b5d655cdb63d57fd8482241972a0b2e23bcb85`. No random choices are required for replay.

```sh
uv run --frozen python cli/synth.py verify rsqrt-10b-table-basis-46-11-13 --json
```

With address bits `x0,...,x5` from low to high, replace `x0 AND x5` by `((x0 XOR x4) AND x5) XOR 1 XOR x4 XOR x5`. The difference is supported on rows 0 through 15. XOR the following unsigned 16-bit masks into the nine third-stage truth columns in order, using row 0 as bit 0. The ordered masks are `39525 101 0 0 0 0 62870 0 42098`. The corresponding forward directions are `1 2 4 8 16 32 128 269 490`.

Recomputed product indices in the synthesis ordering are `[[1,40],[2,41],[3,42]]`.

### Product program

The following data give an independent way to recover the entire output function. Start a bit vector with the constant 1 in bit 0 and the 16 input bits in bits 1 through 16, least significant first. For each hexadecimal pair `a/b` in reading order, append `parity(v & a) AND parity(v & b)` to the high end of `v`. Masks always refer to the vector before that append. The final single masks specify output parities, least significant first. This representation suppresses wire reuse. The deposited gate order determines the space and depth figures.

Product pairs

```
2800/4000 1000/a000 8800/10000
5800/33000 1a000/6c800 14800/46800
2e800/8c801 42000/9c001 9c801/20a000
212000/83a800 eb001/a75800 3d0001/839800
6e1001/1938000 6b7801/1364800 f60800/169d801
8cd801/1441000 865800/1069000 806100/400000
420/7e7e800 28228a0/421e0c1 3cb3182e1/1d3e184e1
3732ba6e0/610765fe1 10028228c0/34a718040 421e181/aa71b01
334cd24821/1344f77b40 49d3e182e1/715c277d40 29348f3a880/4c21cf1e6a1
10000000300/6d156806461 378f60c01/7d224d17561 6a3c981/7d22cf441e0
4001bdca6080/1bdca6100 288370d33840/300372511200 4001bdca6180/2822c00
388374f2d841/4001b9eb8781 520037670f201/6000006a3ca01 8001bdca6200/fda39a00
800146ca3601/7a00236190801 2c800146ca3001/3080014069f800 3c800178899201/3c800146ca3601
608002a3322200/bc8002a591ea01 1000/a000 8800/10000
5800/33000 3000003af82c800/e0000006a8a5801 f000003e3185800/60000005c937800
5000003a5982000/4000000dd6d8001
```

Output masks

```
7d22a5788e0 7882cbba95c0 7a00230bac401 3c800178899600
dc0003e5f81000 1000003362f3001 5a0000002e49c000 7a0000002c480000
1e0000006a8b5800 1
```

### Wire schedule and checks

Forward products per layer are `3 5 10 4 4 4 4 3 2 4 3`. Inverse counts at times 0 through 11 are `0 0 0 3 0 4 4 3 2 4 3 14`. The output wires in increasing bit significance are `38 17 19 31 35 18 33 37 28 16`. At each AND the target must be zero. At each inverse it must equal the product of the two current controls.

Serialize the 49,151 scored outputs in order of increasing input, two bytes per word, low byte first. The SHA-256 is `61edda2962a307eb4e117142bf8d26dddada96aecb5f9f486c9ccfa9331d8e2f`. An independent bit-parallel replay checked all 65,536 inputs for restoration of the input and erasure of every work wire. For output `y`, the minima of `2^34 - x (y-1)^2` and `x (y+1)^2 - 2^34` on the scored domain are respectively 240,784 and 56,816. Both are positive.

## Results and tradeoffs

The verifier reports 46 ANDs, AND-depth 11 and 13 ancillas. The largest absolute error is `0.9990988102742404` output units at input 57,840, within the one-unit tolerance. The circuit has 39 wires and 2,576 operations, including 37 inverse ANDs.

The reference uses 43 products, depth 11 and 17 ancillas. The new basis frees one wire and 3 additional product evaluations bring the total to 13 ancillas at the same depth.
