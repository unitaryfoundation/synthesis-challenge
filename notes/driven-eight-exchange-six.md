# Six exchange sweeps for the driven eight-site chain

## Approach

I integrated the driven dynamics separately in the nine excitation sectors, retaining the supplied frequencies. One sweep applies eight local Z phases, ZZ phases and odd, even, odd exchange layers. Independent bonds can run at once. The fit keeps each accumulated generator angle fixed. Synthesis then replaces the rotations by Clifford and T words.

## What was searched

The reference integrator used 16 steps with degree 24. I screened two proposals and kept one finalist. The selected schedule has six sweeps, 225 rotations, a balanced layout and a word budget of 2.4040776813247452e-5. The sector fit ran 40 iterations. The dense verifier checks the final circuit against the task propagator.

## Dead ends

The initial Frobenius residual of 0.399654 fell to 0.002395. The latter is a fitting objective. The score uses the operator error of the compiled circuit.

## Tools and compute

I used GPT-6 with the OpenAI CLI and verified the circuit data on x86_64 with Python 3.12.3, NumPy 2.4.6 and SciPy 1.17.1. The local verification of these artifact bytes took about 8.55 CPU seconds. This is a verification time only.

## Reproduction

Use suite 0.18.0 and task or family `lattice-evolution.driven-heisenberg-chain-8q-t8-eps1e-3`.

The artifact lists the final Clifford and T words as data. Start with the header register size, then take the records in file order. Expand each numbered wire word left to right on that wire. Keep every two-wire record at its indicated position and respect its argument order. The compact records determine the complete gate list, including basis changes and phase corrections.
The integer schedule uses the columns `Z0, Z1, Z2, Z3, Z4, Z5, Z6, Z7, ZZ, odd, even, odd`. The compiled gate words set all phase and sign conventions.

- `1959572, 214982, -1154525, -1902657, -1629487, 553258, 2444275, 1358971, 1773734, 1821813, 4931746, 3114126`
- `713914, -3444741, -4846706, -234973, 3837283, 567105, -3408629, -329628, 6825048, 3549681, 5445811, 1892470`
- `-4441417, 920368, 4480128, 598644, -2451323, 610257, 3190221, 644671, 6285880, 4383706, 14153151, 9736762`
- `-223822, -77005, 220466, -57796, -211834, -72822, 3316, 170924, -643127, -10358335, -19857516, -9417421`
- `-975474, 6021, 733562, -151883, -940017, -157705, 503993, -414655, -865715, 8647510, 14009109, 5308370`
- `4786633, 1764110, -3525560, 68940, 2562673, -746516, -1907540, 43966, 9031649, 3776675, 6317699, 2544643`
- `1272339, -2636496, 78019, 2186000, -1177353, -1169020, 1966567, 370588, 2592531`


All choices required for evaluation are fixed in the artifact. The envelope records the SHA-256 of each file. Run `uv run --frozen python verify/verify.py submissions/driven-eight-exchange-six/` from the repository root.

## Results and tradeoffs

The circuit uses 10,704 T, 1,550 layers and 0 auxiliary qubits. Its measured or bounded error is 0.0006796347256735925 for a target of 0.001. `driven-heisenberg-chain-8q-cfqm4-gauss-s2` uses 35,168 T, 11,000 layers and 0 auxiliary qubits.
