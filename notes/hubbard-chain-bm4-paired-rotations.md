# Hubbard chain: BM4 with paired rotations

The circuit of hubbard-chain-o4-paired-rotations with the splitting of Blanes and Moan (BM4, coefficients as printed in arXiv:2211.02691) in place of Ostmeyer's O4. The grouping, the pairing of equal rotations and the layout are unchanged.

**Why instance_specific.** BM4 was kept because of how it did on these tasks: both formulas were tuned with pairing on the scored members and BM4 is filed for its figures there. A choice on Hubbard chains with other U had favoured O4. BM4 needs fewer T gates than O4 up to 8 qubits and more at 10 qubits, so neither entry replaces the other. Only the steps and one precision per member are otherwise tuned.

**Rebuild.** [paired_rotations.py](https://github.com/unitaryfoundation/synthesis-challenge/blob/e3b94aaace98ca14a9635b8207122a5d93406648/spikes/paired_rotations.py): `build` takes recipe lines that name the formula, the steps and the precision of each member:

```
RECIPE {"member": "4q", "formula": "BM4", "steps": 2, "precision": 9.399028232593047e-05}
RECIPE {"member": "6q", "formula": "BM4", "steps": 2, "precision": 4.875541418898996e-05}
RECIPE {"member": "8q", "formula": "BM4", "steps": 2, "precision": 5.259532212685082e-05}
RECIPE {"member": "10q", "formula": "BM4", "steps": 3, "precision": 1.7551914395430476e-05}
```
