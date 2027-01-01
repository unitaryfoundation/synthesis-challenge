# H4 with centered Majorana rotations and a 19-product lookup

## Approach

Prepare 13 uniform label bits with Hadamards. Using a centered global spin-and-number frame on the eight system wires, pair commuting Majorana planes so that common rotation angles cancel before controlled application and terminal products share control copies across only 40 logical qubits in total. An XAG selector with 19 forward AND gadgets (`38` total including uncomputation) and 62 direct T gates realizes the signed three-way endpoint lookup in T-depth 14 and 214 T gates per use (`alpha = 3.4519411683649017`, `alpha * T = 738.715410030089`, shift `0.3239020459111168`).

The parallel-orbit formulation and electron-number shift build on @CYBELYSIA's `h4-chain-pauli-orbits` and `h4-translated-cosets`. The signed 13-bit sample distribution (8,192 labels across 142 distinct signed keys) comes from @Sasatds's `h4-reto-44`, and the shallow 14-layer target comparison follows @Sasatds's `h4-compact-39-14-60`, both in this repository under Apache-2.0. This adaptation replaces the Pauli endpoint table with centered spin/charge Majorana plane rotations, a 19-AND XAG selector, and narrower wire reuse (40 vs. 60 logical qubits).

## What was searched

I evaluated centered Majorana plane factorizations with 18, 19 and 20 forward AND products across qubit budgets from 39 to 44 against the pinned verifier (`0.18.0`) and checked all 8,192 label actions after undoing the global spin and particle-number rotations against the exact signed histogram of `h4-reto-44` (`SHA-256: 168d51268131d1f57c0d094c0b4aedc7f09bbca5b858adc47aed6cb1a24284d9`).

## Dead ends

An 18-product variant (`206 T`, `alpha * T = 711.09988`, 39–41 qubits) lowers normalized T cost further, but its T-depth rises to 16 and therefore does not weakly dominate `h4-compact-39-14-60` on T-depth. A 20-product variant (`222 T`, T-depth 12, 42–44 qubits) costs `766.33094`. The 19-product `214-14-40` point matches T-depth 14 while cutting normalized T cost by 31.4% and width by 20 qubits.

## Tools and compute

Generation and verification ran locally on CPUs using Python 3.13, NumPy, SciPy and mpmath. The model was GPT-6 with OpenAI CLI. Single-circuit verification used about 1.0 CPU seconds on a shared host. Total development compute was not recorded.

## Reproduction

Verify against `block-encoding.h4-chain-sto3g-8q-delta1e-2` in suite `0.18.0`. Take `alpha = 3.4519411683649017` and `shift_at_electrons = 0.3239020459111168` as declared in `submissions/h4-majorana-214-14-40/circuit.txt` (`SHA-256: 6d194d50c639fe0040abb1298fbdae3c17052b620ddbe2fddc62dc720322d5ae`). The deterministic selector XAG and terminal pin assignment require no search at reconstruction time:

```json
{"permutation":[0,13,7,6,9,5,14,3,15,11,1,12,10,2,4,8],"address_basis":[65535,1974,13260,18798,39762,564,6416,2062,658,72,4352,32],"factors":[[2,24],[14,16],[8,20],[2,196],[6,208],[4,64],[48,110]],"first":24879,"second":6416,"selection":[[606,8196],[6554,11204],[7410,10088],[5394,11016],[6378,152964],[12706,129668],[12626,141128]],"selection_levels":[1,1,1,1,2,2,2],"selector_xag":{"n":13,"task":"local.xag","nodes":[[2,24,0],[14,16,0],[8,20,0],[2,98308,0],[6,98320,0],[4,32768,0],[16400,49166,0],[64,128,0],[256,512,0],[2113555,4227136,0],[9601036,393741,0],[33,18645022,0],[294942,33554436,0],[1245242,35094532,0],[1687602,34521096,0],[655410,34996232,0],[1163306,604700708,0],[33767458,504692772,0],[33718322,571375624,0]],"outputs":[8523071492,7046692902,1879719976,7013957693,6643875884,102006811,524288,0,101711876,4228923392,6846742574,6543294515,4900995075,102531099,2585641010,0]},"terminal_pins":[29,36,32,35,23,33,28,27,34,22,21,26,4,1,2,3],"reflection_parity":1684440875009,"centered_planes":[8,0,7]}
```

## Results and tradeoffs

The eight-qubit H4 block encoding uses 214 T per use, normalization `3.4519411683649017`, normalized cost `738.715410030089`, T-depth 14 and 40 logical qubits (1,273 operations; 1,635 expanded gates). Its certified error bound is `0.009999986815379754` (`mpmath` recheck `0.009999986815379728`, zero leakage) against `0.01`. Relative to `h4-compact-39-14-60` (`1077.00594`, T-depth 14, 60 qubits), it preserves T-depth 14 while reducing normalized T cost by 31.41% and logical qubits by 20.
