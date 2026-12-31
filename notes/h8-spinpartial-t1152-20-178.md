# H8 chain with two spatial readouts in a spin frame

## Approach

For block-encoding.h8-chain-sto3g-16q-delta1e-2 the circuit uses 132 forward ANDs and 132 inverse ANDs. The official resource figures are 1152 T gates per use, T-depth 20 and 178 logical qubits. Alpha is 11.0583792013965 and alpha times T is 12739.25284. The certified error is 0.00999907649354 Ha.

I constructed the real Pauli coefficients from the task integrals and grouped them into orbits. I used the convention (-1)^p X^x Z^z, with the X and Z masks represented as binary vectors. The four uniform symmetry bits choose the two independent spin-sector conjugations, spin exchange and spatial reversal. A linear program in a scalar offset, a particle-number shift and a reflection-symmetric one-body matrix minimizes the sum of absolute coefficients. I searched over integer weights with denominator 131072. The initial solution had 256 nonzero weights and used mass 81 for the identity. I set this mass to zero and refitted the free scalar. I translated the integer weights along three directions of the one-body shift, offsetting the shift coefficients to keep their residuals unchanged. The resulting changes in absolute mass were 6, 24 and 48. This left three units which I gave to three previously omitted orbits. The initial fit with alpha 11.058863984337679 gave 258 terms at coefficient L1 error 0.009830603 or less. With the new normalization, the verifier reports an operator error bound of 0.009999067772942013 Ha before the other contributions. Two disjoint pairs, with masses 457 + 55 and 495 + 17, each fit in one row. The other 254 rows use an alias assignment with the remaining 254 terms. Eight address bits and nine coin bits give 256 rows of mass 512. A row (b,d,k) returns d with probability k/512 and b otherwise.

For bit vector x write J(x) as the XOR of the lower-bit masks (2^i - 1) for its set bits i. Store endpoints of P = z XOR J(x) and Q = P XOR x. Each vector has one primary mode of spin 0 and optionally a second mode of spin t. The four spatial indices a,b,c,d occupy three bits each. Use a below four by reflection, a presence bit h and the relative spin t. Missing secondaries have zero indices. Their unused relative spin is a free bit. The pure secondary spin term is h(s XOR t), so the unused value cannot introduce an endpoint. Bit 17 of each lookup code is a sign. Bits 14 through 16 are zero.

The first-sector bit u exchanges a and b. To exchange c and d the needed control is w = u XOR t(u XOR d0), with d0 the other sector bit. In all 256 base entries c equals d. I use the predicate 1 XOR t XOR h of the alternative. If c and d differ then h is set, and the predicate equals the required t. If c equals d the exchange has no effect. This permits computing w before the comparison ends. The reflection below also acts on the dummy secondary indices. The decoder removes their indicators. Spin swap s changes their spins to s and s XOR t.

### Two successive spin frames

I need only two of the three spatial coordinates of each endpoint before starting its quadratic products. I renamed the reflection coin r so the actual reversal is R = r XOR u b2. This is a bijection on a fair bit for each fixed lookup and sector. The high primary bits now read r and b2 XOR r. For each branch I route only the middle primary bits during sampling, adding u(a1 XOR b1 XOR b2) to both. The low bits receive u(a0 XOR b0 XOR b2) after selection. Both low and middle bits also receive r.

Set D_i = c_i XOR d_i. I precompute w(D0 XOR D1) and w(D0 XOR D2) on the alternative, adding each to the respective bit of both secondary indices. On the base both vanish. The late common toggle w D0 XOR R corrects all three secondary bits together. The early changes come in symmetric pairs. They preserve the linear relations of masks 8192 and 4026, so eleven products still suffice for selection. The scope receives s, h, t, five primary bits, six secondary bits, r, u, w, in that order.

For a primary endpoint use the middle and high bits as x,y and the late low bit as z. For a secondary endpoint use middle XOR low and high XOR low as x,y. Both are unchanged by the common toggle. Now xy on all four endpoints can run alongside the three delayed products. In the next layer compute xz, yz and (xy)z for each endpoint. Decode equality by the inverse subset transform, restoring the original bit order. Missing secondary coordinates represent either 000 or 111, and I use h in place of the constant for their equality transform. One final shared product of (1 XOR h) and a corrected secondary low bit toggles both equality indicators zero and seven if the dummy value was 111. This removes every missing endpoint.

For the presence correction I omit w D0 from the corrected low bit, since D0 vanishes whenever h is clear. This gives another independent control in the widest layer. I moved a few temporary copies of the second lookup layer onto wires reused as targets two layers later. I also moved the opening rotation ahead of the decoder products. The controlled phase uses a scalar identity, so it can be applied after opening and before the first readout.

Let A and B be the Majorana operators on the two spins at one spatial site in one endpoint family. All sixteen planes are disjoint. A fixed Clifford maps them to pairs of axes on the sixteen qubits, including their Jordan-Wigner prefixes. The program permutes adjacent axes with Sdg for an on-site pair or an XX rotation obtained by conjugating a ZZ rotation with Hadamards on both qubits for a link. It records both signs.

Write U(f) = exp(pi f A B / 4). Opening U(f), applying A and closing the frame gives U(f)† A U(f), equal to A or B for f = 0 or 1. I open at s, apply the primary indicators, change to s' = s XOR t, apply the secondary indicators and close. In this frame the word Tdg, CNOT from s, T, CNOT from s implements exp(i pi s Z / 4). The middle word is a conjugate of the same word for t by X controlled on s. Its coefficient is (1 - 2s)t = s' - s even when both bits are set. The closing word is the inverse at s'. Reverse the T signs if the plane orientation is negative. These three words telescope exactly. Copies allow separate control uses to overlap. This requires six T gates per plane, with no AND needed for the spin choice.

### Sign fit and normalization

In real XZ notation the odd Majorana has a factor i. One is present for the primary pair and h more for the secondary pair. For the indicator 1 XOR h, I apply controlled Z, X and Y in time order on a system qubit. Their product Y X Z is minus i times the identity. The remaining sign is therefore h in binary. I also accounted for frame signs and the Z dot X sign as each new factor multiplies from the left. I evaluated the remaining phase on all reachable low codes and control settings and solved it by binary elimination in the pair products of live signals and one offset per low code. Eighty offsets were needed in the chosen solution. I absorbed these offsets into the two branch signs, refitted the base sign and conditional sign and implemented the remaining quadratic form with Z and CZ.

The H8 team fitted the normalization and number shift at fixed weights. All 18 earlier circuits had the same signed histogram of 2,320 cells over 2^21 labels. This one passed the official operator bound including word and rotation errors. A partial rotation design needed 1,208 T at depth 22 with 194 qubits.

### Lookup and scheduling

I partitioned the table into 64 quartets using six low and two high address bits. For each column, isolate its pure low and pure high parts, leaving three rows of high-slice contrasts. A rank-two term AX XOR BY is one product (A XOR Y)(B XOR X) plus the pure terms AB and XY, where A,B are high and X,Y low. I arranged the quartets so sixteen mixed directions have rank two in a starting basis. I omitted three low directions using a common orthogonal complement of the factors and pure corrections. A constrained assignment found at trial 1817126 of seed 36 and a low-bit permutation found with seed 44 left 12, 35, 7 low products by layer. One more product handles the high part.

I searched the first two threshold bits and the spin predicate jointly. I split the first threshold contrast into two mixed products of available quadratics and high bits so its low correction is ready at layer two. In layer three the second bit and the predicate each use two mixed products, sharing one. I fitted the first split and the three pairs of factors by solving binary linear systems for membership in the low spaces and checking all 256 addresses. Three more products handle two early priority differences. The last 18 mixed products complete the lookup. The resulting 26 mixed products and 55 pure products produce all required columns as XORs. One extra product gives w. The generator stores the factor masks as layers, the readouts in D and the predicate in spin.

### Comparison and cost

Lookup uses 82 products including w. Sampling uses 15 products. Early routing takes 4, selection takes 11 and decoding takes 20 in stages of 7 and 13. The 132 ANDs and their inverses cost 1056 T. The three spin words on each of sixteen planes add 96 T for a total of 1152.

Only two bits are compared exactly in the marked region. Let Y be the result, of probability (K mod 4)/4. From the other seven independent fair bits, walk from the top threshold bit K8 to K2 and return its value at the first zero. When there is no zero, return Y. This gives probability K/512. Write P_i for the AND of the first i bits. To compute the answer in one product layer once the prefixes are available, begin with K8 and XOR each P_i times the XOR of successive return values, including Y at the end. I computed only P1, P2, P3, P5 and P7. Let D1 through D7 denote the successive XORs starting at the top. P3 D3 XOR P4 D4 is P3 times (D3 XOR b4 D4), where b4 is the fourth upper coin bit. Use the same rule for P5 and P6. The readouts at indices 40 and 38 are D4 = K5 XOR K4 and D6 = K3 XOR K2. Expose both in layer three. Compute b4 D4 and b6 D6 alongside P7 in layer four. The five outer products are in layer five. The two-bit comparison and six prefix ANDs bring the total to 15. The marked comparison saves one label bit, reducing the enumerated width to 20.



## What was searched

I tested the 20 combinations of 224, 232, 240, 248 and 256 retained orbits with 17 through 20 sampling bits. I then varied the alias capacities, the two projections, the ordering and orientation of the four-row groups, the mixed-product basis, comparison trees and layer schedules. The constrained 17-bit run used random.Random(29). Trial 4 used a second seed of 8 for three orientation passes. The initial layout used seed 56 and the final low-coordinate assignment used seed 44. The numerical fit and Boolean structure depend on this task, so this is instance_specific. No optimality claim is made.

## Dead ends

Earlier designs took 250 products with full masks and 183 with indices. The 256-term fit missed the error limit at 0.01008 Ha. Without projection constraints, 258 terms took 167 products and 243 qubits at depth 36.

Omitting the comparison marker completely would enumerate 21 bits and exceeds this task's cap of 20. The previous fully marked comparison also restricted the reuse of copies. Testing intermediate seeds and isolating a smaller exact comparison improved the tradeoff. The scope and lookup are undone in reverse with every inverse AND counted.

## Tools and compute

Salvador Torres Gomis (@Sasatds) provided the task and prior private H4 work with Reto, including the symmetry conventions. OpenAI GPT-6.3 Astra (gpt-6.3-astra) with Codex developed the construction, search and generator. The orbit idea is due to @CYBELYSIA in submissions/h4-chain-pauli-orbits/ and submissions/h8-chain-pauli-orbits/. The latter's note also motivated compact endpoint indices and rank-two mixed tables. The cited material, task data, baseline recipes and official validator are from Unitary Foundation, Synthesis Challenge, c8b43601b9950216fc59bb3be1073ff06f495fcb, Apache-2.0. The normalization, weights and shift come from our earlier H8 work. No competitor's table or gate sequence was used in this synthesis.

I used low-priority CPU runs on Windows with one thread per process, Python 3.13.7, NumPy 2.4.6 and SciPy 1.17.1. The generator uses only the standard library.

This continues our earlier submissions/h8-lift-155-30-192/ (#598, @Sasatds, Apache-2.0). The lookup also builds on my #637 (Apache-2.0). I checked the circuit at b45af82ba23a3aa023cbd30c553638cf08e2e977.

## Reproduction

Save this program as generar.py. Run python generar.py h8-spinpartial-t1152-20-178 circuit.txt with an unused destination. The compressed inputs are numeric tables, shift coefficients and factor masks. The program rebuilds the circuit and checks its SHA-256 digest. The official verification command is python verify/verify.py followed by the path of the new entry from the challenge root.

~~~python
"""Build a fitted H8 block encoding. The compressed inputs are numeric tables only."""
import base64,hashlib,json,sys,zlib
from pathlib import Path
def bit(i):return 1<<i
def ids(x):
 while x:
  t=x&-x;yield t.bit_length()-1;x^=t
def xs(it):
 h=0
 for t in it:h^=t
 return h
def pick(L,m):return xs(L[i]for i in ids(m))
def cols(vals,n):
 return [sum(int(v>>j&1)<<i for i,v in enumerate(vals)) for j in range(n)]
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
 def __contains__(self,v):return not self.reduce(v)[0]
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
C=bit(2200)
mask63=bit(63)-1
def inverse(ops):
 names={'AND':'AND_UNC','AND_UNC':'AND'}
 return [(names.get(o[0],o[0]),*o[1:]) for o in reversed(ops)]
def expose2(seq,scratch,banned=0):
 L=seq.copy();held=0;gates=[];p=[]
 for j,x in enumerate(L):
  use=x&~(C|held|banned)
  if use:q=(use&-use).bit_length()-1
  else:q=scratch;scratch+=1
  held|=bit(q);p.append(q);diff=x&~bit(q)
  if diff&C:gates.append(('X',q))
  gates.extend(('CNOT',i,q) for i in ids(diff&~C))
  for k in range(j+1,len(L)):
   if L[k]&bit(q):L[k]^=diff
 return gates,p,scratch
def adapt(v,ops):
 for g,*q in ops:
  if v&bit(q[-1]):v^=bit(q[0]) if g=='CNOT' else C
 return v
expose=expose2
class Plan:
 def __init__(self,n):
  self.n=n;self.d=n;self.body=[];self.ops=[];self.layers=[]
 def raw(self,steps):
  self.body.extend(steps);self.ops.extend(steps)
 def take(self,k):
  q=list(range(self.n,self.n+k));self.n+=k;self.d=max(self.d,self.n);return q
 def layer(self,pairs):
  if not pairs:return []
  q=self.take(len(pairs))
  ops,p,end=expose([x for pair in pairs for x in pair],self.n)
  self.d=max(self.d,end)
  self.raw(ops+[('AND',p[2*i],p[2*i+1],w)for i,w in enumerate(q)]+ops[::-1])
  self.layers.append((len(q),self.n,end))
  return list(map(bit,q))
 def phase(self,*l):
  if 0 in l:return
  g,m,d=expose(list(l),self.n);self.d=max(self.d,d)
  self.ops.extend(g+[('Z' if len(l)==1 else 'CZ',*m)]+g[::-1])
 def decode(self,D,values,n):
  a=values.copy();k=1
  while k<len(a):
   for j in range(len(a)):
    if j&k:a[j]^=a[j^k]
   k*=2
  return [pick(D,m)for m in cols(a,n)]
 def select(self,V,system):
  b=Span(V)
  g,m,d=expose(b.g,self.n);self.d=max(self.d,d)
  self.raw(g)
  for i,v in enumerate(V):
   for j in ids(b(v)):self.ops.append(('CZ' if i<16 else 'CNOT',m[j],system[i%16]))
class Slim(Plan):
 def __init__(self,n,tail=350,banned=0):
  super().__init__(n);self.tail=tail;self.banned=banned
 def layer(self,pairs):
  out=[]
  while pairs:
   # Reserve controls that are not independent from scratch above n.
   for k in range(len(pairs),0,-1):
    g,w,e=expose2([x for pair in pairs[:k]for x in pair],1100,self.banned)
    if self.n+k+(e-1100)<=self.tail:break
   else:raise ValueError((self.n,self.tail,len(pairs)))
   q=self.take(k);shift=self.tail-e
   def mv(i):
    a=i+shift if i>=1100 else i
    return a-19 if self.n==87 and 119<=a<=128 else a
   ops=[(x,*map(mv,y)) for x,*y in g]
   self.raw(ops+[('AND',mv(w[2*i]),mv(w[2*i+1]),v)for i,v in enumerate(q)]+ops[::-1])
   self.layers.append((len(q),self.n,e-1100))
   out.extend(map(bit,q));pairs=pairs[k:]
  return out
 def phase(self,*l):
  if 0 in l:return
  g,m,d=expose2(list(l),self.n,self.banned);self.d=max(self.d,d)
  self.ops.extend(g+[('Z' if len(l)==1 else 'CZ',*m)]+g[::-1])
class Early(Slim):
 def phase(self,*l):
  if 0 in l:return
  if len(l)==2 and l[0].bit_count()==1 and self.banned&l[0]:
   g,m,d=expose2([l[1]],self.n,self.banned);self.d=max(self.d,d)
   self.ops.extend(g+[('CZ',l[0].bit_length()-1,*m)]+g[::-1])
  else:super().phase(*l)
def lut58(p,addr,tab):
 a,b,c,m=tab['layers'];n=7+len(a)+len(b)+len(c)
 R=[C]+addr[:6];G=[];copy=[]
 top=p.n+1+len(a)+len(b)+len(c)+len(m)+1
 def fresh(u):
  v=adapt(u,G)
  for _,j,k in copy:
   if v&bit(j):v^=bit(j)^bit(k)
  return v
 def decode(row):
  return [(fresh(pick(R,x)),fresh(pick(R,y)))for x,y in row]
 X=p.layer(decode(a)+[(addr[6],addr[7])])
 R.extend(X[:-1]);j=len(R)
 R.extend([0]*(n-j)+addr[6:]+[X[-1]])
 v=p.layer(decode(b+m[:2]))
 R[j:j+len(b)]=v[:-2];R.extend(v[-2:])
 def emit(i,w):
  z=pick(R,tab['D'][i]);q=w.bit_length()-1
  assert z&w and not any(z&bit(v)for _,v,k in copy)
  g=[('CNOT',k,q)for k in ids((z^w)&~C)]+([('X',q)]if z&C else [])
  p.raw(g);G.extend(g)
  j=[35,36,38,40].index(i)
  op=('CNOT',q,top+39+j)
  p.raw([op]);copy.append(op)
 emit(35,v[-2])
 y=p.layer(decode(c+m[2:8]))
 R[n-len(c):n]=y[:-6];R.extend(y[-6:])
 emit(36,y[-6]);emit(40,y[-4]);emit(38,y[-3])
 vctrl=fresh(pick(R,tab['spin']))
 v=p.layer(decode(m[8:])+[(vctrl,bit(8)^bit(9))])
 p.spin=v.pop()^bit(8);R.extend(v)
 assert top==p.n
 for a,b in tab['sign']:
  for j in ids(b):
   if a==j==0:p.ops.extend([('X',0),('Z',0)]*2)
   elif not a or not j or a==j:p.phase(R[a or j])
   else:p.phase(R[a],R[j])
 p.signals=[adapt(x,G)for x in R]
 return [pick(p.signals,v)for v in tab['D']]
def pair49(start,coin,limit,groups):
 B=list(map(bit,limit));A=[bit(c)^C for c in coin]
 z=0;p=Plan(start)
 for i in range(2):z^=p.layer([(A[i]^z,B[i]^z)])[0]
 w=p.n-1
 p.raw([('CNOT',i,w) for i in ids(z^bit(w))])
 mark=('COMPARE',tuple(coin[:2][::-1]),tuple(limit[:2][::-1]),w)
 q=Slim(p.n,start+50,bit(w));z=bit(w)
 Y=list(map(bit,coin[::-1][:7]))
 a,b,e=q.layer([(Y[0],Y[1]),(Y[3],Y[4]),(Y[5],Y[6])])
 f=q.layer([(a,Y[2])])[0]
 g=q.layer([(f,b)])[0]
 h,x,y=q.layer([(g,e),(Y[3],B[5]),(Y[5],B[3])])
 D=[B[8]^B[7],B[7]^B[6],B[6]^B[5]^B[4]^x,B[4]^B[3]^B[2]^y,B[2]^z]
 T=q.layer(list(zip([Y[0],a,f,g,h],D)))
 flag=T[-1].bit_length()-1
 q.raw([('CNOT',i,flag)for i in ids(B[8]^xs(T[:-1]))])
 q.layers=p.layers+q.layers
 return [mark]+p.ops+[('ENDCOMPARE',)]+q.ops,inverse(q.ops)+[mark]+inverse(p.ops)+[('ENDCOMPARE',)],flag,q
def perm70(pairs,system):
 n=len(system)
 desired=[2*q+i for i,a,b,f,g in pairs for q in (a,b)]
 assert len(set(desired))==len(desired)
 order=list(range(2*n));sign=[0]*(2*n);gates=[]
 for k,w in enumerate(desired):
  j=order.index(w)
  while j>k:
   t=j-1;u=system[t>>1]
   if t&1:
    v=system[(t>>1)+1]
    gates += [('H',u),('H',v),('CNOT',u,v),('Sdg',v),('CNOT',u,v),('H',u),('H',v)]
   else:gates.append(('Sdg',u))
   order[t],order[t+1]=order[t+1],order[t]
   sign[t],sign[t+1]=sign[t+1],sign[t]^1
   j-=1
 return gates,sign
def inv70(gates):
 inv={'T':'Tdg','Tdg':'T','S':'Sdg','Sdg':'S','BEGIN':'END','END':'BEGIN'}
 return [(inv.get(g,g),*v)for g,*v in reversed(gates)]
def evol79(system,frames,s,t,w,y,u):
 gates,sign=perm70(frames,system)
 A=[];B=[];D=[]
 for j,q in enumerate(system):
  a,b=('T','Tdg')if sign[2*j]^sign[2*j+1]else ('Tdg','T')
  A += [('BEGIN',),(a,q),('CNOT',s,q),(b,q),('CNOT',u,q),('END',)]
  B += [('BEGIN',),('CNOT',s,q),(a,q),('CNOT',t,q),(b,q),('CNOT',w,q),('END',)]
  D += [('BEGIN',),('CNOT',w,q),(a,q),('CNOT',y,q),(b,q),('END',)]
 return gates+A,B,D+inv70(gates)
def emit92(scope,M,d,system):
 X=[C]+list(map(bit,M))
 s=X[1].bit_length()-1
 assert X[1]==bit(s)
 t,w,y,u,o=range(scope.n+sum(map(len,d['layers'])),scope.n+sum(map(len,d['layers']))+5)
 assert o+2<scope.tail
 t,w,y,u,o=[(t,w,y,u,o)[j]for j in (1, 2, 0, 3, 4)]
 def linear(m,j):return [('CNOT',k,j)for k in ids(m&~C)]+([('X',j)]if m&C else [])
 q=system[0]
 a=linear(X[2]^C,o)
 phase=a+[('CZ',o,q),('CNOT',o,q),('Sdg',q),('CNOT',o,q),('S',q)]+a[::-1]
 dup=linear(X[3]^X[1],y)+linear(X[3]^X[1],w)+linear(X[3],t)+[('X',o)]
 kick=linear(X[1],u)
 A,B,D=evol79(system,d['frames'],s,t,w,y,u)
 def acts(rows):
  ops=[]
  for j,x in enumerate(rows):
   z=pick(X,x)
   for i in range(j+1):
    g='CNOT' if i==j else 'CZ'
    if z&C:ops.append((g,o,system[i]))
    ops.extend((g,h,system[i])for h in ids(z&~C))
  return ops
 v=d['reads']
 scope.ops+=kick+A+kick[::-1]
 for row in d['layers']:X.extend(scope.layer([(pick(X,a),pick(X,b))for a,b in row]))
 scope.ops+=phase+dup+acts(v[0]+v[1])+B+acts(v[2]+v[3])+D
 scope.n+=5
 for i,x in enumerate(d['phase']):
  if x:scope.phase(X[i],pick(X,x))
 scope.ops+=dup[::-1]
def make11(z,tab,nq,groups,split=0,cmpfunc=pair49):
 mu=z['t']-8
 m=mu+12;addr=list(map(bit,range(8)));coin=list(range(12,m));system=list(range(m,m+16))
 p=Early(m+16,nq)
 D=lut58(p,addr,tab)
 basis=Span([v&~C for v in D[:14]+D[17:31]])
 g,regs,top=expose2(D[35:]+basis.g,p.n)
 lim=regs[:9]
 early=lim[:2]+[lim[3],lim[5]]
 copy=[('CNOT',w,top+39+j)for j,w in enumerate(early)]
 assert top==p.n
 def cp(o):
  if o[0]=='CNOT' and o[1] in early:return ('CNOT',top+39+early.index(o[1]),o[2])
  return o
 p.raw([cp(o)for o in g]);D=[adapt(v,g) for v in D]
 cmp,uncmp,flag,cp=cmpfunc(top,coin,lim,groups)
 r=Early(cp.d,nq,bit(flag)|xs(map(bit,lim)))
 r.raw(copy)
 ctrl=bit(flag)
 sy=[bit(8),adapt(p.spin,g),bit(10),bit(11)]
 A=[C]+D[:2]+D[3:14]+sy
 B=[C]+[x^y for x,y in zip(D[:2]+D[3:14],D[17:19]+D[20:31])]+sy
 P=[]
 for T in (A,B):
  P.extend((pick(T,a),pick(T,b))for a,b in split['prep'])
 Q=iter(r.layer([(a,b)for a,b in P if a and b]))
 val=[next(Q)if a and b else 0 for a,b in P]
 A+=val[:len(P)//2];B+=val[len(P)//2:]
 diff=[a^b for a,b in zip(A,B)]
 diff=[pick(diff,v)for v in split['inp']]
 R=Span([v&~C for v in diff])
 prod=r.layer([(ctrl,x)for x in R.g])
 sel=[pick(prod,R(v&~C))^(ctrl if v&C else 0)for v in diff]
 r.phase(ctrl,D[34])
 for i,v in split['phases']:
  r.phase(pick(sel,i)if i else ctrl,adapt(pick(p.signals,v),g))
 inp=[pick(A,v)^w for v,w in zip(split['inp'],sel)]
 gs,M,scratch=expose2(inp,r.n,r.banned)
 r.raw(gs)
 scope=Early(scratch,nq)
 emit92(scope,M,split,system)
 H=[('H',i) for i in range(m)]
 ops=H+p.ops+cmp+r.ops+[('SCOPE',tuple(M))]+scope.ops+inverse(scope.body)+[('ENDSCOPE',)]+inverse(r.body)+uncmp+inverse(p.body)+H
 n=1+max(q for op in ops if op[0] not in ("SCOPE","COMPARE") for q in op[1:]);assert n<=nq
 circ=dict(n=n,block=list(range(m)),system=system,pg=[],ops=ops)
 return circ,[p,cp,r,scope]
def declare(q,alpha,t):
 mat=[[0.0]*8 for _ in range(8)]
 k=2
 for i in range(8):
  for j in range(i,8-i):
   mat[i][j]=mat[j][i]=mat[7-j][7-i]=mat[7-i][7-j]=q[k]
   k+=1
 assert k==22
 return dict(alpha=alpha,family='parallel-orbits',parameters=dict(coin_bits=t-8),shift=dict(f=[q[0],0.0,0.0],f_at_electrons=q[0],o=dict(constant=q[1],one_body=mat)))
def render(c,decl):
 text=['synthesis-block-encoding 1','task block-encoding.h8-chain-sto3g-16q-delta1e-2','qubits '+str(c['n']),
       'declare '+json.dumps(decl,sort_keys=True,separators=(',',':'))]
 def emit(label,words):
  text.append(' '.join([label]+list(map(str,words))))
 for field in ('block','system','pg'):emit(field,c[field])
 for name,*qs in c['ops']:
  if name=='COMPARE':emit(name,[*qs[0],'/',*qs[1],'/',qs[2]])
  elif name=='SCOPE':emit(name,qs[0])
  else:emit('ANDDG' if name=='AND_UNC' else name,qs)
 return ('\n'.join(text)+'\n').encode('ascii')

DATA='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'
def build(sid):
 if sid!='h8-spinpartial-t1152-20-178':raise ValueError(sid)
 z,tab,nq,groups,split=json.loads(zlib.decompress(base64.b64decode(DATA)))
 c,_=make11(z,tab,nq,groups,split)
 body=render(c,declare(**z))
 if hashlib.sha256(body).hexdigest()!='e8b02a0a9bbc3eb46eba306c884387a197163fdf5e0a2463068617ba7c130f6c':raise ValueError("unexpected artifact hash")
 return body
if __name__=="__main__":
 sid=sys.argv[1]if len(sys.argv)>1 else 'h8-spinpartial-t1152-20-178'
 circuit=build(sid)
 if len(sys.argv)>2:
  with Path(sys.argv[2]).open("xb")as f:f.write(circuit)
 else:sys.stdout.buffer.write(circuit)
~~~

## Results and tradeoffs

Local replay including #615 and #637 gives significant_record. Every wire participates in a gate.
