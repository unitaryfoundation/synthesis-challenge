# Gray-coded row differences with balanced threshold trees

## Approach

View the function as a 256 by 256 array, with the upper byte choosing a row and the lower byte choosing a column. Use even rounding at positive inputs. The low bit then isolates zero. Gray coding the other 15 bits makes nearby columns differ in relatively few places.

Write each Gray bit as its final column value XOR the thresholds `[column < j]` at the jumps between columns `j-1` and `j`. Identical jump expressions can share a product after combining the corresponding row selectors by XOR. Build the two banks of byte thresholds in parallel before that final layer.

## What was searched

The construction fixes the byte split and checks all 65,536 samples. Intern identical unordered pairs of controls and prune products outside the outputs. The four forward layers contain 8, 36, 448, 1177 products, respectively. The coefficients and schedule are specific to this task.

## Dead ends

The high workspace cost comes from giving each product two private control copies and its own target. Reusing the same controls within a layer can serialize that layer under the wire timing rule.

## Tools and compute

Local verification used Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. A single-thread replay took about 1.82 seconds on x86_64. This measures verification only. The original search time was not recorded for this entry. GPT-6 assisted through the OpenAI CLI.

## Reproduction

The task is `arithmetic.arcsin-16b` in suite `0.18.0`. The gate sequence in `submissions/arcsin-16b-gray-rows-1669-4-5007/circuit.txt` fixes the physical order, including all control copies and inverses. The ASCII file has 1,102,376 bytes and SHA-256 `123d39f6138d5f0f3856fb6e996320ee4e4cbd170d15c808b5a4e1291598d1fe`. No random choices are required for replay.

```sh
uv run --frozen python cli/synth.py verify arcsin-16b-gray-rows-1669-4-5007 --json
```

Set `y(0) = 65535`. For a positive word `z` form `v = (131072/pi) asin(exp(-z/8192))` and set `y = (floor(v)+1) & ~1`. Form `g = y XOR ((y >> 1) & ~1)`. For a two-bit word with low bit `x` and high bit `b` the thresholds at 1, 2 and 3 are `1 XOR x XOR b XOR xb`, `1 XOR b` and `1 XOR xb`. Double the width twice. For threshold `i*side+j` combine `[high < i] XOR ([high = i] AND [low < j])`. For the last high index obtain the product by XORing the low threshold with all earlier products for that low index.

Enumerate rows, then bits, in increasing order. Move any constant part of a jump expression into the row constant. Group by the pair (bit, remaining expression) and XOR the row selectors before multiplying. Discard unused products. In each forward layer prepare both controls of every product before applying the ANDs. Copy the sixteen Gray results into wires 16 through 31 and XOR bit `j+1` into bit `j` from 14 down to 1. Reverse the preparation with each AND replaced by its inverse.

### Wire schedule and checks

Forward products per layer are `8 36 448 1177`. Inverse counts at times 0 through 4 are `0 0 0 0 1669`. The output wires in increasing bit significance are `16 17 18 19 20 21 22 23 24 25 26 27 28 29 30 31`. At each AND the target must be zero. At each inverse it must equal the product of the two current controls.

Serialize the 65,536 scored outputs in order of increasing input, two bytes per word, low byte first. The SHA-256 is `c31ab804e0b6dd721087884aca5a46757285835b269e9aacf9536dba45e05845`. An independent bit-parallel replay checked all 65,536 inputs for restoration of the input and erasure of every work wire. The zero input returns 65,535. Among positive inputs, 32,833 outputs use the lower allowed integer and 32,702 use the upper one.

## Results and tradeoffs

The verifier reports 1,669 ANDs, AND-depth 4 and 5,007 ancillas. The largest absolute error is `1.0` output units at input 0, within the one-unit tolerance. The circuit has 5,039 wires and 79,494 operations, including 1,669 inverse ANDs.

Four layers replace the 15 layers of the 204-product parallel-sums entry. This extreme point spends 5,007 ancillas and 1,669 forward products to do so.
