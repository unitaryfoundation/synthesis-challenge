# Signed interpolation with a cubic helper and a shared residual switch

## Approach

I obtained 43 ANDs at AND depth 11 with 17 clean auxiliary qubits. The address lookup takes 17 products in stages of sizes [3, 5, 9] before scheduling. The residual changes and the addition use the other 26 products.

Write J = floor(X / 1024) and r = floor(X / 16) mod 64. Use rows J = 16 through 63 with f_i the six bits of r, low bit first. Interpolate Z = 1023 - Y as the floor of (b + sum c_i f_i) / 4. For each J and r intersect the allowed integer intervals over the corresponding group of sixteen inputs, excluding X = 16384. Compute the bounds from the integer square root of floor(2^34 / X) and an exact equality test. A required integer interval [L,U] for Z allows any numerator in [4L,4U+3]. To add c_i, intersect each bit-zero numerator interval with its paired bit-one interval translated down by c_i. Recursing over the remaining dimensions gives the feasible intercepts.

### Six residual bits and two conditional substitutions

For ordinary rows take widths D = [1,2,3,4,5,6], W_i = 2^D_i - 1 and odd c_i. Set m_i = (W_i - c_i) / 2. Interpreting each mask as an integer, the identity

    sum_j 2^j (f_i XOR m_ij) = m_i + c_i f_i

turns the partial products into XORs. Store the adjusted intercept B = b - sum m_i modulo 2048. Each row of R in the generator contains B, the six m_i and an unused zero slot. Add B and the XOR words, take bits 2 through 10, complement them and append a high output bit of one.

I started with two exceptions to this template. For J = 16 use zero intercept and masks. In column 1 of the last word replace f_5 with f_0. The coefficients become [3,3,7,15,31,61]. For J = 17 suppress f_3 in column 0. With B = 117 and masks [0,0,0,0,2,4] this gives b = 123 and coefficients [1,3,7,14,27,55]. An indicator from the lookup and a single AND implement the substitution for row 16. The following relaxation handles the second exception.

### Sharing the second exception across rows

The indicator for J = 17 is late. I replaced f_3 by

    f_3 XOR [U AND (f_3 XOR H)]

before applying its bit-zero mask. This preserves f_3 where U is zero and uses H elsewhere. U is one at addresses 17, 24, 36, 45, 50, 52, 54, 59, 61, 63. The two masks in switch encode U and H in the existing lookup basis. For every address I first tested H = 0 and H = 1 separately against all residuals. I solved binary linear equations for U, requiring a one at 17 and a zero wherever neither replacement passed. For a chosen U I then solved for H with constraints only on active rows where one value was necessary. The result uses one residual product in place of the previous two-product early switch. The changed numerators were checked against the exact task intervals after full circuit construction.

### Computing the three highest variable bits together

I sum columns 0 through 6 with pairs and triples, passing majority carries to the next column. The identity maj(x,y,z) = z XOR ((x XOR z) AND (y XOR z)) costs one AND. Write c for the carry into column 7. The result bit there is B_7 XOR c. In a ripple adder the bit j above it would be B_j XOR c U_j with U_j equal to the product of B_7 through B_(j-1).

For each address I bound the sum forming c, starting with B modulo 128. For an ordinary word the bounds are m_i and W_i minus m_i. The residual switch can exceed those bounds by one when m_3 is odd. For modified rows, the interval can be checked directly by enumerating the 64 values of r with the substitutions applied. This partitions the addresses into rows where c is fixed at zero, fixed at one and possibly variable. Choose a table mask k agreeing with U_j only on the variable rows. Let E be the indicator of rows fixed at one. Find table forms h and v satisfying

    v XOR (h AND k) = B_j XOR (E AND (k XOR U_j)).

For a fixed k this is linear in h and v. Then the desired bit equals

    v XOR ((c XOR h) AND k).

I solve for all three positions in the stored lookup span. They cost one AND each and run in the same layer. The same equations apply to a binary linear combination of target bits. If a separate target is inconvenient, I select a basis of combinations, invert it by XOR and account for output complementation. Triples in tails specify k, h and v in the basis consisting of the constant, six input bits and successive lookup products. All other gate masks follow the same little-endian convention.

Within each layer a reversible binary change of basis exposes disjoint controls. Gaussian elimination on the result bits picks products to keep as output wires. Separate liveness analysis accounts for every forward use, inverse use and final XOR. It clears other products with AND_UNC once they are dead. All gates are defined on every input, and outside the accuracy domain the same cleanup still runs. No condition on the numerical output is needed there.

### Scheduling in the quotient by the output bits

I used binary elimination to put the nine nonconstant outputs into reduced form, each with a distinct pivot product. I scheduled inverse operations using the quotient by the output span. In that quotient each pivot equals its remaining terms. I substituted those expressions into the controls of subsequent operations to determine when each nonpivot could be erased. The inverse dependencies must be acyclic. I also waited until every pivot that needed that nonpivot existed. I then copied the nonpivot into the corresponding pivot wires with CNOT before AND_UNC. A future use of an erased value is canceled by the contributions now held by the pivots. Linear input terms and the inverse row operations finish the outputs.

The order array lists the positions combined in each column, starting with incoming carries and then the original summands. After each reduction the selected entries are removed and their parity is appended. The timing array gives the layer of each original forward product.

## What was searched

I first constrained the mask words to agree on their overlapping upper bits up to fixed row offsets. Starting with an admissible mask pattern minimizing deviations from the upper bits of its last word, I allowed alternatives with the same deviations. I omitted the three highest intercept bits, which are handled by the parallel carry method. I explored linear parity checks on the augmented row words, including the affine bits and two indicators, keeping checks that preserve at least one choice in each row. After two independent checks I obtained 111 distinct sets and 57634 complete assignments with the 13 required directions beyond the seven affine functions.

The search for a smaller multiplication basis used the projection modulo all address monomials of degree at most three. Four assignments had five independent directions available in degree three, 221 had four and 9638 had three. I used the larger low-degree spaces to seed closure. For a quadratic q that is a product of two affine forms I tested products qv with a linear v. If qv is in the sum of the target and quadratic spaces, changing q to q XOR u adds the quadratic uv. I enumerated quadratic helpers to cover the required residue. For each extended space and trial control a, I reduced all products ab modulo that space. The kernel in b gives exactly those products that stay inside. Independent products extend the available basis in stages. The generator's stage entries are the two binary control masks in the current basis, which starts with one and six address bits in increasing weight.

One trial with three helpers reached only 22 of 23 directions after seven layers with up to 3000 probes per layer. Extending the search to 38000 closed the space in six layers. I also solved the three carry equations in the smaller space. The numerical arrays record a successful fit so replay does not rely on the search order.

I explored additional quadratic helpers to shorten the lookup. The scheduled pivot order was adjusted for the number of helpers. For each candidate I simulated all 3072 address and residual classes as bit vectors. The interval bounds for each class cover every scored value in it.

The new search started with ten triples of quadratic helpers from the earlier partial closures. For a selected triple I formed candidate products of the available address functions, reducing each product modulo the target and the three helpers. Products with the same nonzero residue differ by a vector in that space. Thus one helper can admit several new products in the same layer. I gave priority to collisions in this quotient and also tried depth-one quadratic extensions. I kept cases reaching dimension 15 after two layers and considered the availability of the lowest column after three. Twenty resulting circuits had the complete low column and the first indicator in time, an admissible shared switch, and a successful high carry fit.

In the selected circuit the first layer has three products. The next layer includes products with mask pairs (22,204) and (104,434). Both are cubic and both have the same nonzero residue. The next three products in that layer already belong to the space before this extension. A final nine products complete the address table. The forward cost is 17 for lookup, 2 for the residual changes and 24 for addition including the high outputs. The shared switch masks are 4096 and 8216. In the previous three-stage table a fifth quadratic helper gave an extra AND.

## Dead ends

For the starting 42-product and 43-product circuits I tried replacing each product separately by a linear combination of independent earlier or parallel signals, only requiring the replacement on inputs where the wrong bit would violate an interval. Neither circuit admitted a replacement. I also attempted to replace three guard carries by affine residual forms and up to two fixed majorities. No choice in that family fitted the ordinary rows. These searches give no global lower bound.

## Tools and compute

OpenAI GPT-6.3 Astra with Codex developed the construction and generator for Salvador Torres Gomis (@Sasatds). The task, validator and reference metadata are from Unitary Foundation, Synthesis Challenge, commit c8b43601b9950216fc59bb3be1073ff06f495fcb, Apache-2.0. I used submissions/baseline-arith-rsqrt-10b-ahammad-shift-searched/ as the cost and memory reference, and submissions/baseline-arith-rsqrt-10b-lookup/ as the depth reference. The fits, product choices and gate sequences are our own. I did not reuse another participant's tables or gates. The paired-address lookup in exploratory versions was inspired by @CYBELYSIA's rank-two lookup idea in notes/h8-chain-pauli-orbits.md in the same Apache-2.0 project.

The search used a Windows CPU at low priority, Python 3.13.7 and NumPy 2.4.6. The official environment also had SciPy 1.17.1. The earlier interpolation experiments used less than one CPU hour in the initial runs. The added search used small CPU batches on a single thread, together under one additional hour. I used no GPU. Reproduction requires only Python's standard library.

This continues our earlier submissions/rsqrt-pivot-43-13-19/ (#599, @Sasatds, Apache-2.0). I checked the final circuit with the unchanged verifier at 3e7250c8159d6050ba6a8659879378fcbc19c30e. The model was GPT-6.3 Astra (gpt-6.3-astra) via Codex.

## Reproduction

Task arithmetic.rsqrt-10b. Save the Python block as generar.py. Run python generar.py rsqrt-cubic-switch-43-11-17 circuit.txt with an unused output path. The data below specify every fitted choice, so regeneration does not require the search. The generator verifies SHA-256 before writing.

~~~python
"""Construct signed interpolation circuits for arithmetic.rsqrt-10b with no external modules."""
import hashlib,sys
from pathlib import Path
from functools import reduce
from operator import xor
def bit(i):return 1<<i
def ids(x):
 while x:
  t=x&-x;yield t.bit_length()-1;x^=t
def pick(L,m):
 t=0
 for i in ids(m):t^=L[i]
 return t
def tr(tv,n=12):
 return [sum((v>>j&1)<<i for i,v in enumerate(tv)) for j in range(n)]
class Span:
 def __init__(self,l=()):
  self.b={};self.g=[]
  for t in l:self.add(t)
 def reduce(self,v):
  c=0
  while v:
   p=v.bit_length()
   if p not in self.b:break
   x,y=self.b[p];v^=x;c^=y
  return v,c
 def __call__(self,v):
  x,t=self.reduce(v)
  if x:raise ValueError(v)
  return t
 def add(self,v):
  x,t=self.reduce(v)
  if x:
   self.b[x.bit_length()]=x,t^(1<<len(self.g))
   self.g.append(v)
   return True
  return False
def xs(it):return reduce(xor,it,0)
C=bit(512)
class Graph:
 def __init__(self):
  self.dep=[0]*16;self.prod=[];self.tally=[];self.out=[]
 def lvl(self,k):
  return max((self.dep[i]for i in ids(k&~C)),default=0)
 def mark(self,label):
  self.tally.append((label,len(self.prod),max(self.dep)))
 def mul(self,x,y):
  if x==0 or y==0 or x^y==C:return 0
  if x==y or y==C:return x
  if x==C:return y
  self.prod.append((x,y))
  self.dep.append(1+max(self.lvl(x),self.lvl(y)))
  return bit(len(self.dep)-1)
 def add3(self,x,y,z):
  return x^y^z,z^self.mul(x^z,y^z)
def emit(ops):
 n=max(q for op in ops for q in op[1:])+1
 head=['synthesis-arithmetic 1','task arithmetic.rsqrt-10b',f'qubits {n}','input 0..15','output 16..25','ops']
 return '\n'.join(head+[' '.join(map(str,op))for op in ops])+'\n'
def initXY(R,w=34):
 k=(len(R)//3).bit_length()+1
 X=[bit(len(R))-1]+tr(range(1<<(k-2),bit(k)),k)
 Y=tr(R,w)
 return X,Y
def enc(R,D,g=2):
 bits=[]
 for v in R:
  h=v[0];j=9+g
  for x,d in zip(v[1:],D+[1]):
   assert 0<=x<1<<d,(x,d)
   h|=x<<j;j+=d
  bits.append(h)
 return bits,j
def ladder(pairs,targets,scratch,erase=False):
 factors=[v for p in pairs for v in p]
 piv=0;prep=[];chosen=[]
 borrow=iter(scratch)
 for j,f in enumerate(factors):
  m=f&~(C|piv)
  if m:t=(m&-m).bit_length()-1
  else:t=next(borrow)
  piv|=bit(t);chosen.append(t)
  d=f&~bit(t)
  prep.extend(('CNOT',i,t)for i in ids(d&~C))
  if d&C:prep.append(('X',t))
  for k in range(j+1,len(factors)):
   if factors[k]&bit(t):factors[k]^=d
 ops=prep+[('AND_UNC'if erase else'AND',chosen[2*i],chosen[2*i+1],q)for i,q in enumerate(targets)]+prep[::-1]
 return ops
def toggle(t,v):
 assert not v&bit(t)
 return [('CNOT',i,t)for i in ids(v&~C)]+([('X',t)]if v&C else [])
def order13(g,L,orders):
 prev=[];bits=[]
 for col,row in enumerate(L[:-1]):
  R=prev+row;prev=[]
  for step in orders[col]:
   items=[R[j]for j in step]
   if len(items)==2:x,y=items;c=g.mul(x,y);s=x^y
   else:s,c=g.add3(*items)
   prev.append(c)
   R=[x for j,x in enumerate(R)if j not in step]+[s]
  assert len(R)==1
  bits.extend(R)
 bits.append(xs(L[-1]+prev))
 g.out=[u^C for u in bits[2:]]+[C]
def splitout(Y,order=None):
 s=Y.copy();K={};restore=[]
 todo=set(range(len(Y)))
 if order is None:
  order=sorted(ids(reduce(int.__or__,Y)&~C),reverse=True)
 for q in order:
  if q<16:continue
  targets=[i for i in sorted(todo)if s[i]>>q&1]
  if not targets:continue
  j=targets[0];K[q]=j;todo.remove(j)
  for k in range(len(s)):
   if k!=j and s[k]>>q&1:
    s[k]^=s[j];restore.append((j,k))
 if any(1 for j in todo if (s[j]&~C)>>16):return
 return K,s,restore,sorted(todo)
def norm12(g,P,Y):
 Q=[bit(i)if i not in P else Y[P[i]]^bit(i)for i in range(len(g.dep))]
 def norm(v):
  return pick(Q,v&~C)^(v&C)
 return [norm(a)|norm(b)for a,b in g.prod]
def schedule12(g,K,show=False):
 P,Y,restore,unused=K
 D=norm12(g,P,Y);n=len(g.dep)
 last=g.dep.copy()
 incoming=[0]*n
 deps=[]
 for j,t in enumerate(D,16):
  v=[i for i in ids(t&~C)if i>=16]
  for i in v:
   last[i]=max(last[i],g.dep[j])
   if j not in P:incoming[i]+=1
  deps.append(v)
 todo=[i for i in range(16,n)if i not in P and not incoming[i]]
 order=[]
 while todo:
  j=todo.pop();order.append(j)
  for i in deps[j-16]:
   last[i]=max(last[i],last[j])
   incoming[i]-=1
   if not incoming[i]:todo.append(i)
 if len(order)+len(P)!=n-16:return
 # If q_i is deleted before pivot k is born, record its contribution on the old
 # wire until k arrives. For now, keep i live through the last relevant pivot.
 h=[[]for i in range(n)]
 for k,j in P.items():
  for i in ids((Y[j]^bit(k))&~C):
   if i>=16:h[i].append(k);last[i]=max(last[i],g.dep[k])
 for j in order:
  for i in deps[j-16]:last[i]=max(last[i],last[j])
 if show:
  print('ends',list(zip(range(16,n),last[16:])))
  print('piv',P)
 return last,order,h
def mask7(t):
 return (C if t&1 else 0)|((t>>1)<<10)
def stream12(g,selection=None):
 K=splitout(g.out,selection)
 P,Y,restore,unused=K
 last,order,H=schedule12(g,K)
 free=set(range(16,250));outmap={};wire=list(map(bit,range(16)))+[0]*len(g.prod)
 ops=[]
 def phys(v):return pick(wire,v&~C)^(v&C)
 for n in range(1,max(g.dep)+1):
  B=[i for i in range(16,len(last))if g.dep[i]==n];t=sorted(free)[:len(B)]
  free.difference_update(t)
  v=[tuple(map(phys,g.prod[i-16]))for i in B]
  ops.extend(ladder(v,t,sorted(free)))
  for i,q in zip(B,t):wire[i]=bit(q)
  for i in order:
   if last[i]!=n:continue
   q=wire[i].bit_length()-1
   for k in H[i]:
    assert wire[k]
    ops.append(('CNOT',q,wire[k].bit_length()-1))
   ops.extend(ladder([tuple(map(phys,g.prod[i-16]))],[q],[],True))
   free.add(q);wire[i]=0
 for k,i in P.items():
  q=wire[k].bit_length()-1
  outmap[i]=q
  ops.extend(toggle(q,Y[i]&(65535|C)))
 for i in unused:
  q=min(free);free.remove(q);ops.extend(toggle(q,phys(Y[i])))
  outmap[i]=q
 for u,v in reversed(restore):ops.append(('CNOT',outmap[u],outmap[v]))
 H={v:16+k for k,v in outmap.items()};rest=iter(range(26,500))
 for i in range(16,max(max(x[1:]) for x in ops)+1):
  if i not in H:H[i]=next(rest)
 return emit([(g,*(H.get(i,i)for i in h))for g,*h in ops])
HASH={}
DATA={}
def enc34(p):
 V,w=enc(p['R'],p['D'])
 X,Y=initXY(V,w)
 return X,Y[:8]+[0]*3+Y[11:]+[1,2]
def prefix34(g,p):
 X,Y=enc34(p);s=Span(X)
 vals=[C]+[bit(i)for i in range(10,16)]
 for st in p['stages']:
  for a,b in st:
   assert s.add(pick(s.g,a)&pick(s.g,b))
   vals.append(g.mul(pick(vals,a),pick(vals,b)))
 z=[pick(vals,s(x))for x in Y]
 L=[[v] for v in z[:11]]
 t=g.mul(bit(4)^bit(9),z[-2])
 u=g.mul(bit(7),z[-1]);k=11
 for i,d in enumerate(p['D']):
  for j in range(d):
   x=bit(4+i)
   if (i,j)==(5,1):x^=t
   if (i,j)==(3,0):x^=u
   L[j].append(x^z[k]);k+=1
 return L
def make34(p):
 g=Graph()
 L=prefix34(g,p)
 order13(g,L[:8],p['order'])
 c=g.out[5]^C^L[7][0]
 g.out[6:6]=[g.mul(c^mask7(b),mask7(a))^mask7(v)^C for a,b,v in p['tails']]
 if 'timing'in p:g.dep[16:]=p['timing']
 return g
def make08(p):
 g=make34(p)
 tail=g.out[6:9]
 g.out[6:9]=[pick(tail,t)^(0 if t.bit_count()&1 else C)for t in p['combos']]
 return g
def render08(p):return stream12(make08(p),p.get('selection'))
def prefixU(g,p):
 X,Y=enc34(p);s=Span(X)
 vals=[C]+[bit(i)for i in range(10,16)]
 for st in p['stages']:
  for a,b in st:
   assert s.add(pick(s.g,a)&pick(s.g,b))
   vals.append(g.mul(pick(vals,a),pick(vals,b)))
 z=[pick(vals,s(x))for x in Y]
 L=[[v] for v in z[:11]]
 t=g.mul(bit(4)^bit(9),z[-2])
 r,h=p['switch']
 u=g.mul(bit(7)^mask7(h),mask7(r));k=11
 for i,d in enumerate(p['D']):
  for j in range(d):
   x=bit(4+i)
   if (i,j)==(5,1):x^=t
   if (i,j)==(3,0):x^=u
   L[j].append(x^z[k]);k+=1
 return L
def makeU(p):
 g=Graph()
 L=prefixU(g,p)
 order13(g,L[:8],p['order'])
 c=g.out[5]^C^L[7][0]
 high=[g.mul(c^mask7(b),mask7(a))^mask7(v)^C for a,b,v in p['tails']]
 g.out[6:6]=[pick(high,t)^(0 if t.bit_count()&1 else C)for t in p['combos']]
 if 'timing'in p:g.dep[16:]=p['timing']
 return g
def renderU(p):return stream12(makeU(p),p.get('selection'))

HASH.update({'rsqrt-cubic-switch-43-11-17': '18e246ac9b35c609f67e1df2e9d5b3c2a9840805dd8f23bbc07a4e8b1594baea'})
DATA.update({'rsqrt-cubic-switch-43-11-17': {'D': [1, 2, 3, 4, 5, 6], 'R': [[0, 0, 0, 0, 0, 0, 0, 0], [117, 0, 0, 0, 0, 2, 4, 0], [224, 0, 0, 0, 1, 3, 6, 0], [323, 0, 0, 1, 2, 4, 8, 0], [414, 0, 0, 1, 2, 5, 10, 0], [500, 0, 0, 1, 2, 5, 11, 0], [580, 0, 0, 1, 3, 6, 12, 0], [653, 0, 0, 1, 3, 6, 13, 0], [724, 0, 0, 1, 3, 7, 14, 0], [788, 0, 1, 2, 4, 8, 16, 0], [851, 0, 1, 2, 4, 8, 16, 0], [910, 0, 1, 2, 4, 8, 17, 0], [964, 0, 1, 2, 4, 9, 19, 0], [1018, 0, 1, 2, 4, 9, 19, 0], [1066, 0, 1, 2, 4, 9, 19, 0], [1115, 0, 1, 2, 5, 10, 20, 0], [1160, 0, 1, 2, 5, 10, 21, 0], [1204, 0, 1, 2, 5, 10, 21, 0], [1244, 0, 1, 2, 5, 10, 21, 0], [1283, 0, 1, 2, 5, 11, 22, 0], [1321, 0, 1, 2, 5, 11, 23, 0], [1358, 0, 1, 2, 5, 11, 22, 0], [1392, 0, 1, 2, 5, 11, 23, 0], [1426, 0, 1, 2, 5, 11, 23, 0], [1459, 0, 1, 3, 6, 12, 24, 0], [1490, 0, 1, 3, 6, 12, 24, 0], [1521, 0, 1, 3, 6, 12, 24, 0], [1550, 0, 1, 3, 6, 12, 25, 0], [1577, 0, 1, 3, 6, 12, 24, 0], [1605, 0, 1, 3, 6, 12, 24, 0], [1631, 0, 1, 3, 6, 12, 24, 0], [1656, 0, 1, 3, 6, 13, 26, 0], [1682, 0, 1, 3, 6, 12, 25, 0], [1704, 0, 1, 3, 6, 13, 26, 0], [1727, 0, 1, 3, 6, 13, 26, 0], [1751, 0, 1, 3, 6, 13, 27, 0], [1771, 0, 1, 3, 6, 13, 26, 0], [1794, 0, 1, 3, 6, 13, 27, 0], [1813, 0, 1, 3, 6, 13, 27, 0], [1835, 0, 1, 3, 6, 13, 27, 0], [1855, 0, 1, 3, 6, 13, 27, 0], [1873, 0, 1, 3, 6, 13, 27, 0], [1892, 0, 1, 3, 6, 13, 27, 0], [1909, 0, 1, 3, 6, 13, 27, 0], [1928, 0, 1, 3, 6, 13, 27, 0], [1945, 0, 1, 3, 6, 13, 27, 0], [1960, 0, 1, 3, 7, 14, 28, 0], [1977, 0, 1, 3, 7, 14, 28, 0]], 'stages': [[(16, 10), (40, 4), (64, 2)], [(22, 204), (104, 434), (82, 282), (186, 594), (264, 528)], [(18, 4160), (18, 17162), (972, 10710), (3872, 8422), (7140, 25824), (6846, 19858), (14106, 21980), (15746, 23062), (10382, 20966)]], 'order': [[[0, 1, 6], [2, 4, 3], [0, 1, 2]], [[0, 3, 4], [2, 4, 3], [2, 4, 3], [1, 2, 0]], [[2, 3, 0], [0, 6, 4], [3, 4, 0], [1, 2, 0]], [[3, 5, 4], [0, 1, 2], [2, 1], [1, 2, 0]], [[1, 2, 3], [0, 1, 2], [0, 1, 2]], [[0, 1, 2], [0, 1, 2]], [[0, 1, 2]]], 'switch': [4096, 8216], 'tails': [[57583, 10861914, 2264969], [1082806, 9299315, 4568710], [569157, 14273614, 4474631]], 'combos': [1, 2, 4], 'selection': [58, 57, 56, 55, 37, 41, 42, 47, 50, 44, 43, 51, 45, 40, 49, 53, 48, 46, 52, 39, 38, 36, 54, 35, 34, 33, 32, 31, 30, 29, 28, 27, 26, 25, 24, 23, 22, 21, 20, 19, 18, 17, 16], 'timing': [1, 1, 1, 2, 2, 2, 2, 2, 3, 3, 3, 3, 3, 3, 3, 3, 3, 4, 3, 4, 4, 4, 5, 5, 5, 5, 6, 6, 6, 6, 7, 7, 7, 7, 8, 8, 8, 9, 9, 10, 11, 11, 11]}})
def build(name):
 p=DATA[name]
 raw=renderU(p).encode('ascii')
 if hashlib.sha256(raw).hexdigest()!=HASH[name]:raise ValueError(name)
 return raw
if __name__=='__main__':
 sid=sys.argv[1] if len(sys.argv)>1 else next(iter(HASH))
 circuit=build(sid)
 if len(sys.argv)>2:
  with Path(sys.argv[2]).open('xb') as f:f.write(circuit)
 else:sys.stdout.buffer.write(circuit)
~~~

## Result

The unmodified Synthesis Challenge verifier at revision 3e7250c8159d6050ba6a8659879378fcbc19c30e checked all 65536 inputs for cleanup and all 49151 scored inputs for accuracy. The maximum absolute error was 0.99909881027424 at X = 57840. The tolerance is 1.
