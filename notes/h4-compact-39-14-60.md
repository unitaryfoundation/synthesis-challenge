# Joint restrictions across the product layers of the H4 orbit lookup

## Result

The unmodified verifier accepted h4-compact-39-14-60 for block-encoding.h4-chain-sto3g-8q-delta1e-2. The circuit uses 39 forward ANDs, their 39 coherent inverses, 312 T gates per use, T-depth 14 and 60 logical qubits. Alpha is 3.451942126843040, so alpha times T is 1077.0059435750. The certified error is 0.00999980265054 Ha.

The starting point is our team's earlier private arbol45 construction for this instance. It uses the real Pauli convention (-1)^p X^x Z^z. The 13 uniform label bits are four address bits, a half selector h, four coin bits c0 through c3 and four symmetry bits u, d, s, r. All Boolean additions below are XORs.

## Alias table and interpolation

The following rows give A, B, C and k. Each signed representative is encoded as x + 256z + 65536p. For h equal to one, all 16 coin values select C. For h equal to zero, 16-k values select A and k values select B. This gives denominator 512 before averaging over the independent symmetries.

    69672 768 69672 12
    69632 1280 69632 2
    3594 2577 3594 2
    97348 71740 7188 2
    97348 32577 7188 4
    29008 66053 768 14
    29264 1797 2560 14
    1797 70189 1797 2
    1536 70144 3072 11
    3594 97601 3594 1
    70656 1536 3072 15
    768 69888 768 11
    97348 6178 7188 3
    7188 7719 7188 1
    28752 5160 28752 1
    3594 3087 3594 3

A direct four-address-bit table would require eleven products in addition to the affine signals. I searched for a representation in a subspace of the 16-bit binary truth vectors. Three parity checks have decimal masks 2400, 13731 and 53896, with row zero in the low bit. Their common kernel has dimension 13. I start with the constant and four address bits and use eight products in two layers to span this kernel.

For the mask bits I form the differences P = C + A and Q = B + A. I include the complement indicator [k > 8] as an additional coordinate in P. For each of these two tables I use an affine basis of its values. The control for P is h and the control for Q is the comparison flag. If a direction needs a coefficient e, I can replace e times its control by e times the control shifted by another address function w. The resulting correction e w is independent of the control. I solve a linear system for the syndromes of e w so that the corrected base table belongs to the kernel. A separate linear solve expresses the signed-representative phase using quadratic products of live signals across the three possible branches.

## Comparison and symmetries

Set m = min(k,16-k), with bits m0, m1 and m2. The truth vectors a = 19217 and b = 39321 are available after the first table layer. The five comparator products are

    t = m0 (m0 + c0)
    e = (1+h) c3
    g = c1 c2
    j = (t + c1 + a)(g + b)
    p = e (j + m2)

Adding (1+h)[k > 8] to p gives the flag. The correction for that indicator comes from the same first selection as P. The special coin tree works for the selected thresholds and row order. It need only have the specified number of outcomes on each row. Earlier row orders could satisfy the table checks while failing the early availability conditions on a and b. A ripple comparison took more serial steps.

The first two symmetry bits act on the two spin sectors, toggling Z by the relevant X-mask bits and correcting the phase. The last two bits exchange spins and reverse orbital order. Each uses its signed action on a real Pauli representative. The selected Pauli acts on the system with Z operations before X. Every product and temporary parity is uncomputed before the final Hadamards.

### Product allocation before the common-kernel reduction

The first layer uses four table products, three comparator products and the product sr of the two permutation bits. The second layer adds four table products and the middle comparator product. The third uses four first-selection products and the final comparator product. I compute six flag-dependent products in the fourth. In the fifth, five spin products run beside six operations for permuting the X mask. The sixth consists of ten products for the Z mask. The counts are eight for the table, five for comparison, ten for selection, five for spin and seventeen for permutations.

To combine the two permutations, write their binary linear actions as I + sA and I + rB. Their product is I + sA + rB + sr BA. The Y-coordinate pairs used by the spin swap require three independent parities of adjacent X bits. Orbital reflection adds two independent X parities and one mixed term with sr. In the Z mask, four adjacent-pair parity products and four reflected-pair parity products use s and r, with two correction products using sr. Shifting the spin work earlier did not give a simpler circuit for this particular table.

### Reducing products across layers

I represented every signal by a truth vector on the 8,192 combinations of the 13 label bits. Each layer has the linear span of the constant, the original inputs and the products so far. For each layer I looked for alternative products of two parities of the preceding space, requiring the product to lie in the old span at the end of the layer.

I tried first factors of weight one and two, the original factors, their pairwise sums and all single-bit shifts of the originals. I solved for the second factor by elimination in the quotient by the layer's output space. I sampled 8,192 choices with Python Random seed 47 when more than 13 free bits remained. This gave 12, 895, 3,675, 21,750, 48,635 and 55,325 product candidates after collapsing duplicate constraints in each layer.

In the first four layers I kept the common kernel with hexadecimal normals d1a and 3090000. The restriction with normal 3090000 also covers the first two products of layer five. In this convention each bit corresponds to a product of the starting circuit in order of creation, starting with the low bit. Each retained product and its inputs must lie in the kernel. I used 22 products over those layers, including the early permutation-bit product.

Holding the allocation of directions to the last two layers fixed limited an earlier construction to 41 products. I combined the last 11 and 10 product coordinates into a 21-dimensional space, working modulo all the earlier directions. The sixteen required masks project to a space of dimension eleven, so there are ten bits of freedom in the normal of any admissible hyperplane. Each candidate product is specified by its two input projections and its result projection. I retained 6,227 distinct possibilities after identifying equivalent pairs of input constraints.

For each trial intersection of hyperplanes I collected all compatible products whose inputs are available before the last two layers. This gives a new first span inside the 21 coordinates. It can include products previously assigned to the final layer. I collected all remaining compatible products with both inputs in this span, and required the combined span to contain the mask projections. Under this test 108 individual normals, 228 two-dimensional normal spaces and two three-dimensional spaces survived. The resulting circuit used 40 products. The key to further progress was that the penultimate layer could already supply 15 independent directions in the 21-coordinate space. Previously I had only searched products with access to the first 11 of those directions.

I built a basis containing all 15 directions and repeated the factor search for the final layer in the larger space. I sampled first factors of weights one and two, combinations and single-bit shifts of the earlier factors, and combinations of symmetry controls. For each first factor I solved for the second by linear elimination and worked with the projection onto the 21 coordinates. I sampled up to 4,096 combinations when the projection exceeded twelve dimensions, using Python Random seed 69. The extended bank retained 31,287 projected possibilities. This time 121 individual normals, 903 two-dimensional, 540 three-dimensional and two four-dimensional spaces passed the spanning test. I used the upper normals 209888, 329472, 622592, 1177600 in decimal. They leave 10 products for the penultimate layer and 7 for the last.

I chose independent controls greedily in up to 15 trials per layer using Python Random seed 72. I then solved for the entire phase as a quadratic polynomial in all retained signals. All sixteen Pauli masks and the sign agreed with the original on each of the 8,192 combinations of the label bits.

I revisited the earlier bank of compatible penultimate products before collapsing duplicate projection constraints. Products with the same projection can use different controls. The 39-product circuit at this point used 63 qubits.

### Deferring three products and reusing clean wires

I kept the combined space of both final layers and sought a smaller penultimate space. I tested restrictions ensuring that (1) its surviving products span it and (2) available final products with inputs in this space still span all seven final directions modulo the original penultimate space. In the 63-qubit basis this left 22 individual normals, 26 two-dimensional spaces and one three-dimensional space. I deferred the three directions selected by normals 32, 65 and 257. I used the same greedy rank search with seed 82 on these two layers. Both layers now have full control rank, with fourteen controls on seven products followed by twenty on ten products.

The first layer has fourteen controls of rank eleven. I put its three temporary parities on clean wires allocated to the final layer's product targets and undid the copies immediately after the first product layer. Several intervening layers avoid an additional T-depth dependency. In the generator, borrow specifies the number of late product wires used this way at each step. The final circuit uses 13 label wires, eight system wires and 39 product wires. It needs no additional scratch qubits.

The forward product layers in the emitted circuit contain 7, 5, 4, 6, 7, 10 ANDs. Their simultaneous control ranks, with constants removed, are 11, 10, 8, 12, 14, 20. I use reversible linear changes of basis and temporary parity copies to put the controls on distinct wires for each layer.

## Phase and scaling refinement

In the starting construction I expressed each wire as an affine function of label bits and existing product outputs. I expanded all address and symmetry phases into a single binary quadratic form and canceled duplicate terms. The final implementation places all Z and CZ operations on existing wires after the forward products.

For the same 22 signed orbit masses summing in absolute value to 512, I minimized the scaling variable over the eight shift coordinates and orbit scale. I started with coordinate-wise bounds and appended constraints from the extremal eigenvectors of violated symmetry sectors. I used the HiGHS linear solver in SciPy, a spectral tolerance target of 0.0099998 Ha and at most 150 cut rounds. Only the certified verifier error is reported above. The previous scaling value was 3.453383773620739.

## Attribution and compute

Salvador Torres Gomis (@Sasatds) and Reto provided our earlier private H4 work, problem settings and starting orbit masses. OpenAI GPT-6.3 Astra (gpt-6.3-astra) with Codex developed the table search, tree construction, circuit optimization, scaling refinement, generator and tests in this collaboration. The idea of orbit sampling comes from @CYBELYSIA in submissions/h4-chain-pauli-orbits/ and notes/h4-chain-pauli-orbits.md in the Unitary Foundation Synthesis Challenge repository, original revision c8b43601b9950216fc59bb3be1073ff06f495fcb, Apache-2.0. No other participant's table or gate sequence was used. I used short low-priority CPU runs on Windows with Python 3.13.7, NumPy, SciPy and no GPU. I checked this circuit against the unmodified official 0.18.0 verifier.

This continues our earlier submissions/h4-reto-44/ (#580, @Sasatds, Apache-2.0). I checked the final circuit with the unchanged verifier at b45af82ba23a3aa023cbd30c553638cf08e2e977.

## Reproduction

Save this program as generar.py. Run python generar.py h4-compact-39-14-60 circuit.txt with an unused destination. It needs only standard Python. The compressed JSON contains the selected products L, the 16 Pauli masks V, the phase pairs v and the declaration. Bit zero denotes the constant. Bits 1 through 13 are the labels and subsequent bits are product outputs in order of creation. The program regenerates the circuit from these settings and checks SHA-256 684eb56aa5deef6d677abe0bdd50287c808675a6c84b81b067c2da681d2dd2c3.

~~~python
"""Layered Boolean circuits for the H4 chain. Standard Python only."""
import base64,json,sys,hashlib,zlib
from functools import reduce
from operator import xor
from pathlib import Path
def bit(i):return 1<<i
def ids(x):
 while x:
  t=x&-x;yield t.bit_length()-1;x^=t
def xs(it):return reduce(xor,it,0)
def pick(L,m):return xs(L[i] for i in ids(m))
class Span:
 def __init__(self,l=()):
  self.b={};self.g=[]
  for x in l:self.add(x)
 def red(self,x):
  m=0
  while x:
   k=x.bit_length()
   if k not in self.b:break
   y,j=self.b[k];x^=y;m^=j
  return x,m
 def add(self,x):
  y,m=self.red(x)
  if not y:return False
  self.b[y.bit_length()]=y,m^(1<<len(self.g))
  self.g.append(x)
  return True
 def __contains__(self,x):return not self.red(x)[0]
 def __call__(self,x):
  y,m=self.red(x)
  if y:raise ValueError((hex(x),hex(y),len(self.g)))
  return m
 def lin(self):return (pick(self.g,m) for m in range(1<<len(self.g)))
def inverse(raw):
 for op,*q in reversed(raw):
  yield ('AND_UNC'if op=='AND'else op,*q)
def circuit(L,V,pairs,width=None,legacy=False,N=13,reuse=False,borrow=None):
 nf=(N+8)+sum(map(len,L));copies=0;C=bit(2001)
 raw=[];ops=[]
 def keep(M):
  raw.extend(M);ops.extend(M)
 def expose(A,pos=None):
  nonlocal copies
  mask=0;phys=[];M=[];free=width-1 if width else (pos if reuse and pos else nf)
  for j,z in enumerate(A):
   av=z&~(mask|C)
   if av:q=(av&-av).bit_length()-1
   else:q=free;free+=(-1 if width else 1)
   phys.append(q);mask|=bit(q);delta=z&~bit(q)
   for i in ids(delta):M.append(('X',q)if i==2001 else ('CNOT',i,q))
   for k in range(j+1,len(A)):
    if A[k]&bit(q):A[k]^=delta
  copies=max(copies,free-nf)
  return phys,M
 wires=[C,*[bit(i)for i in range(N)]]
 now=(N+8)
 for step,layer in enumerate(L):
  pv=[pick(wires,v)for p in layer for v in p]
  Q,M=expose(pv,nf-(borrow[step] if borrow else 0))
  keep(M)
  for j in range(len(layer)):
   keep([('AND',Q[j*2],Q[j*2+1],now)])
   wires.append(bit(now));now+=1
  keep(M[::-1])
  
 assert now==nf
 for i,j in pairs:
  x,y=(wires[k].bit_length()-1 for k in (i,j))
  if x==y==2001:ops.extend([('X',0),('Z',0)]*2)
  elif x==y or 2001 in (x,y):ops.append(('Z',min(x,y)))
  else:ops.append(('CZ',x,y))
 xz=[pick(wires,w)for w in V]
 idx=list(range(8,16))+list(range(8)) if legacy else range(16)
 B=Span(xz[i] for i in idx);m=[B(z)for z in xz]
 q,M=expose(B.g.copy());keep(M)
 ops.append(('SCOPE',tuple(q)))
 for k in list(range(8,16))+list(range(8)):
  for j in ids(m[k]):ops.append(('CZ'if k>=8 else 'CNOT',q[j],N+k%8))
 ops.append(('ENDSCOPE',))
 H=[('H',i)for i in range(N)]
 c=dict(n=width or nf+copies,block=list(range(N)),system=list(range(N,(N+8))),pg=[],ops=H+ops+list(inverse(raw))+H)
 return c

def render(c,decl):
 text=['synthesis-block-encoding 1','task block-encoding.h4-chain-sto3g-8q-delta1e-2','qubits '+str(c['n']),
       'declare '+json.dumps(decl,sort_keys=True,separators=(',',':'))]
 def emit(label,words):
  text.append(' '.join([label]+list(map(str,words))))
 for field in ('block','system','pg'):emit(field,c[field])
 for name,*qs in c['ops']:
  if name=='SCOPE':emit(name,qs[0])
  else:emit('ANDDG' if name=='AND_UNC' else name,qs)
 return ('\n'.join(text)+'\n').encode('ascii')
def parameters(sid):
 return json.loads(zlib.decompress(base64.b64decode(SETTINGS[sid])))
def build(sid):
 q,d=parameters(sid)
 c=circuit(q['L'],q['V'],q['v'],q.get('width'),q.get('legacy',False),q.get('N',13),q.get('reuse',False),q.get('borrow'))
 raw=render(c,d)
 assert hashlib.sha256(raw).hexdigest()==HASH[sid]
 return raw
SETTINGS={'h4-compact-39-14-60': 'eNp1VstuGzkQ/Jc5Mwb7yaa+IdjjXgTDkLMyYsCxAlnZRWD437eapHwwHBhGzTT73T1F7V+3r9tuv98TR2Hz27InLRSJXloFau1egjrjWbgY5QOUE7iw3gL3UgtVDYv0wF6E2zAmaxxNi1mrU+AlZV3HC2mrCEwuvQ4/xioQ9O5knCpNtNYGh4IMjVLEVCW9FWriDdmNkOzmRclqDe4zJ6+tmWf2ogikkppi3IkELk0aidhIq6s0rqlZpUZMn0KiLFq8mam5pWJGrJqKrBUBNBW7te6to0x1HOoqhuC0VesIWRDVFSmSjL6RuBo6C+/awsW6e50N6zhEQ1Af12qoW6vNeYQiN6MoGtVNGUbprFnvZuYMC2tB4ayjUZBW9ug5WjVmQY9GEcQcUTIfdJDTy0h3SMMr15AxL0ndZmEYD3qBQaGA6MHIdRx6cyUJzVFgchYtusZ1aUgZ48NRoJDsXaYv5kHVFLkiCLwSIYUsA8pIgLE9hGdX9FeyvQSjUYcI9qAFwy9m15RGJx02mH54wVOLStq5csvsgpS4i0t2Bn1xIwxKM1pId6RVBEOEsDcm2KAP21/bjqRsf+OzkJxYa4ytrE0M2oLohAVRdEhQhDRt5Bij9KwFGo5hhho2C+jQcEwULaqEPlILmBhhnyqzGYJCA7U09cwiumWNWNYaVQI7p6iheO60I3Hu2LJewtBrbEh2Bn3qpRlWnRhtUoYnzdWRiBokNfcL32nIGA/2mBGFsdQSDgE+W3wZubtYvQqpEzJ1mKD/2etGmJD23MHt3+QKKjn6WnI2MMvBlj6e+6CEsXsyQSdQIZpnNIUJfQLOeAp5CiexkEwvCTYBmja2d6EshNyX3KdRG1/SRJl0dmU1WsgLC62s+wyUQHXh9b1N7GVwEtWFvDAWUuFZ2CDHPOaZ58RFmmkuS12W3vVd17suPV9yX34GlrHdedyWelvHbUZfhU6MiTidQxqQp30Zj/rrwut7LMQHMmNNlIXYAZrmE2Uh5Kv0d5wkshB+dOnpslulyhqtrNFOLJOzJ/D1tS7khfqutkY7MNXniGUOT9ZMJ8bCJUflE9vCJZdlTvlBDG+qI9aAPgFOJ/rCmIi2TtSFS1+WXK7e7N2rL3c+cxsoVzkui6So8/HXy3HbXc6/jmW7P53Pp/+SrUq9/t2+ldft4fDj8en3ttt+Hs6Hp6fj05fT+f7x8rKVIflxvBzPL9vudft2eny+Gyc7fSvb4enn98O2kxuwWFdQ1Lh4wBJle/n++HBJkwfEqzfCuBhAiGDZ1kDDpd7U/EeKD3eHy93x6fjtcj49w/EnyttpBn9+uRyeL6mSFxc4EMRKjnvboPJ8vLs//fM7eecLPAf4DXc50rEeuO0zGugYnAvSVFzYYPWSiqBbR5TmHRcEgwSXNK/QbiBAwSU07tU/eABnN1WuuLSQt4FToUiEewM/JvADIX8xyOeh4PTzFP7g4dNQH3N6d/qhgvLHUJ/25WMDb2/f3t5u/wfCjkmQ'}
HASH={'h4-compact-39-14-60': '684eb56aa5deef6d677abe0bdd50287c808675a6c84b81b067c2da681d2dd2c3'}
if __name__=='__main__':
 sid=sys.argv[1] if len(sys.argv)>1 else next(iter(HASH))
 circuit_bytes=build(sid)
 if len(sys.argv)>2:
  with Path(sys.argv[2]).open('xb') as f:f.write(circuit_bytes)
 else:sys.stdout.buffer.write(circuit_bytes)

~~~
