A submission pull request adds one new `submissions/<id>/` holding `submission.json` and its artifact file(s)
(plus optionally `notes/<id>.md`), and changes nothing else. Replace every `<...>` placeholder below:
the prose check refuses a description that still carries one, and any path it cites must exist in
this repository, and it may name no private repository.

**Task or family:** `<task or family id>`

**Artifact kind:** `<circuit.txt | synthesis-formula 1/2 | block-encoding recipe | circuit.<member>.txt (family) | synthesis-arithmetic 1 | blob-pinned artifact>`

**Method:** <what you did, in a sentence or two>

**Local check:** `make preflight AUTHOR=<your-github-login>` passed, and the verifier reports
<T-count / T-depth / ancillas; α × T / T-depth / logical qubits; or AND-count / AND-depth / ancillas>.

**AI assistance:** <none, or the model and tool, also recorded in provenance.agent_model and provenance.agent_harness>
