# H8 with nine lookup wires returned to the workspace

## Approach

This circuit derives directly from [PR 734 by @CYBELYSIA](https://github.com/unitaryfoundation/synthesis-challenge/pull/734), [revision edafa1e4bef3410e11d784923200ff9767b830a5](https://github.com/CYBELYSIA/synthesis-challenge/commit/edafa1e4bef3410e11d784923200ff9767b830a5), under Apache-2.0. The four sheets, signed sampling distribution, shift, comparator, endpoint controls and decoder are inherited. That source credits h8-majorana-1048-24-155 by @CYBELYSIA and h8-grouped-153-20-201 and h8-spinpartial-t1152-20-178 by @Sasatds. The reuse of clean wires extends the technique of h8-reclaim-1112-24-147.

The new part is the reversible storage of the four address parities needed after the lookup. Products on wires 51, 53, 54, 55, 57, 58, 59, 61 and 62 can be erased once we retain their contributions to those parities. The four surviving carriers on wires 44, 46, 56 and 60 receive nine CNOTs. For each released wire, the XOR of the incidence vectors of its destination carriers equals its own incidence vector against the four controls 117 to 120. This preserves the conditional phase for both branches of every address. The corresponding CZ gates on the erased wires drop out.

I expose the 18 factors of these nine products using a rank-14 linear transformation and four temporary copies. Nine inverse ANDs clear the wires. Seven become endpoint targets and two provide decoder workspace. The original two workspace lines 129 and 130 now map to 122 and 123, with their previous occupants moved to 58 and 59. The comparator and the ordered decoder actions are unchanged up to wire renaming. I restore the nine products and reverse the parity transfers before reversing the original lookup.

## What was searched

I checked binary truth tables on all 256 addresses. I considered a serial allocation, four control placement schedules on a release from the second layer and a release from the second and third layers. The second-layer screen considered the 24310 subsets of nine from seventeen products. The two-layer screen tested 1098 subsets after removing products with conflicting dependencies. The filters used linear independence, exact membership of the four parity contributions, scratch count and expanded T-depth. No random seed was used.

## Dead ends

The first serial placement had estimated depth 43. A scratch allocation ending seven operations too early left a target dirty and was discarded. Releasing nine second-layer products in parallel reached verified depth 32. The last two products in the chosen set supply extra independent controls, so the release needs four temporary copies instead of six. This keeps two wires free of earlier T layers.

## Tools and compute

GPT-6 in Codex with Python 3.12.14, NumPy 2.4.6, SciPy 1.17.1 and mpmath 1.3.0. Single-thread CPU checks. One complete check of the selected circuit took about 18 seconds. Development and verification of related public entries took several minutes. This is an instance-specific design.

## Results and tradeoffs

The circuit uses 124 logical qubits including the 16 system wires, 105 forward ANDs, their inverses and 192 direct T gates. It costs 1032 T per use at T-depth 28. Alpha 11.058377655964977 gives alpha times T 11412.245740955856. The certified error is 0.009999907877482863 Ha including rounding and the leakage is zero. Against PR 734 the trade is nine fewer logical qubits for 72 more T gates and two additional T layers.

## Reproduction

Fetch the cited revision of CYBELYSIA/synthesis-challenge. Use its four-sheet source under the submission id h8-four-sheets-960-26-133. The program below takes the original circuit as its only file argument and writes the regenerated ASCII circuit to standard output. It checks the exact input and output hashes. The program records every additional operation of the release and derives the reverse operation list. The seven-line header carries the original declaration without any parameter changes.

```python
"""Rebuild the 124-wire allocation from the Apache-2.0 circuit by @CYBELYSIA, PR 734."""
from pathlib import Path
import sys,hashlib
sha=lambda x:hashlib.sha256(x).hexdigest()
data=Path(sys.argv[1]).read_bytes()
assert sha(data)=='6caa883d3aaf9c45a3ce999df3b2848cc17ae626c7c9a19c3b5fa0e5aedd9bc6'
lines=data.decode('ascii').splitlines()
header=lines[:7]
header[2]='qubits 124'
o=lines[7:]
def inverse(seq):
 r=[]
 for line in reversed(seq):
  g,*v=line.split()
  assert g in ('AND','ANDDG','X','CNOT')
  r.append(' '.join([{'AND':'ANDDG','ANDDG':'AND'}.get(g,g),*v]))
 return r
def sub(seq,mp):
 return [' '.join(str(mp.get(int(i),i))if i.isdigit()else i for i in s.split())for s in seq]
p=sub(o[21:832],{i:i-28 for i in range(111,133)})+sub(o[832:4833],{132:118})
free={51,53,54,55,57,58,59,61,62}
m={124:51,125:53,126:54,127:55,128:57,129:122,130:123,131:61,132:62,122:58,123:59}
center=sub([x for x in o[4869:6940]if not(x.startswith('CZ ')and int(x.split()[1])in free)],m)
release="""CNOT 51 56
CNOT 51 60
CNOT 53 56
CNOT 54 56
CNOT 55 44
CNOT 55 46
CNOT 57 60
CNOT 59 44
CNOT 59 60
CNOT 3 0
CNOT 5 0
CNOT 38 4
CNOT 40 4
CNOT 41 4
CNOT 3 2
CNOT 5 2
CNOT 0 1
CNOT 4 1
CNOT 37 1
CNOT 41 1
CNOT 42 1
CNOT 1 38
CNOT 5 38
CNOT 41 38
CNOT 42 38
CNOT 5 37
CNOT 0 39
CNOT 4 39
CNOT 37 39
CNOT 42 39
CNOT 2 3
CNOT 5 3
CNOT 37 3
CNOT 0 41
CNOT 1 41
CNOT 39 41
CNOT 42 41
CNOT 0 40
CNOT 1 40
CNOT 2 40
CNOT 4 40
CNOT 37 40
CNOT 39 40
CNOT 41 40
CNOT 42 40
CNOT 0 42
CNOT 39 42
CNOT 2 118
CNOT 38 118
CNOT 42 118
CNOT 2 119
CNOT 3 119
CNOT 5 119
CNOT 38 119
CNOT 39 119
CNOT 42 119
CNOT 0 120
CNOT 2 120
CNOT 3 120
CNOT 37 120
CNOT 0 45
CNOT 5 45
CNOT 39 45
CNOT 42 45
CNOT 47 45
CNOT 49 45
CNOT 50 45
CNOT 0 121
CNOT 2 121
CNOT 3 121
CNOT 37 121
CNOT 4 48
CNOT 5 48
CNOT 38 48
CNOT 41 48
CNOT 42 48
CNOT 49 48
CNOT 52 48
ANDDG 0 4 51
ANDDG 2 1 53
ANDDG 5 38 54
ANDDG 37 39 55
ANDDG 3 41 57
ANDDG 40 42 58
ANDDG 118 119 59
ANDDG 120 45 61
ANDDG 121 48 62
CNOT 52 48
CNOT 49 48
CNOT 42 48
CNOT 41 48
CNOT 38 48
CNOT 5 48
CNOT 4 48
CNOT 37 121
CNOT 3 121
CNOT 2 121
CNOT 0 121
CNOT 50 45
CNOT 49 45
CNOT 47 45
CNOT 42 45
CNOT 39 45
CNOT 5 45
CNOT 0 45
CNOT 37 120
CNOT 3 120
CNOT 2 120
CNOT 0 120
CNOT 42 119
CNOT 39 119
CNOT 38 119
CNOT 5 119
CNOT 3 119
CNOT 2 119
CNOT 42 118
CNOT 38 118
CNOT 2 118
CNOT 39 42
CNOT 0 42
CNOT 42 40
CNOT 41 40
CNOT 39 40
CNOT 37 40
CNOT 4 40
CNOT 2 40
CNOT 1 40
CNOT 0 40
CNOT 42 41
CNOT 39 41
CNOT 1 41
CNOT 0 41
CNOT 37 3
CNOT 5 3
CNOT 2 3
CNOT 42 39
CNOT 37 39
CNOT 4 39
CNOT 0 39
CNOT 5 37
CNOT 42 38
CNOT 41 38
CNOT 5 38
CNOT 1 38
CNOT 42 1
CNOT 41 1
CNOT 37 1
CNOT 4 1
CNOT 0 1
CNOT 5 2
CNOT 3 2
CNOT 41 4
CNOT 40 4
CNOT 38 4
CNOT 5 0
CNOT 3 0""".splitlines()
a=header+o[:21]+p+o[4833:4869]+release+center+inverse(release)+inverse(p)+o[-21:]
output=('\n'.join(a)+'\n').encode('ascii')
assert sha(output)=='36e45bea6f15ce91bb248714191b4e7812699b30bc6d1af4e7991acd2e3791ef'
sys.stdout.buffer.write(output)
```
