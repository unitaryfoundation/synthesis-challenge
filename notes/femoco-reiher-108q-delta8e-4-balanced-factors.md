# Balanced reflected factors for `block-encoding.femoco-reiher-108q-delta8e-4`

The target is the Reiher FeMoco Hamiltonian on 54 spatial orbitals (108 spin orbitals). The objective is to minimize $\alpha\times T$ per use with at most 20,000 logical qubits and a full-space operator-norm tolerance of $\delta=0.0008$ Ha for the shifted Hamiltonian.

The construction starts from `baseline-be-femoco-reiher-108q-delta8e-4-df-reflected`. A rotation of the factors changes the sampling cost while preserving their Gram matrix. Once one row has been rounded, the error in that row also determines a useful direction for the next row.

## Shift on the electron sector

Let $N$ count electrons and let $E(X)=\sum_{pq\sigma}X_{pq}a^\dagger_{p\sigma}a_{q\sigma}$ for a real symmetric spatial matrix $X$. Write $f$ for the declared quadratic polynomial. The shift has the form

$$
S=f(N)+(N-54)(E(X)+\kappa).
$$

For $Nv=54v$, number conservation gives $NE(X)v=E(X)Nv$. Thus $Sv=f(54)v$. The eigenvalue and commutation hypotheses are explicit in the Lean theorem `sectorShiftInvariant` in `certificates/block-encoding`.
In particular, differences of expectations on this sector survive the shift. The verifier still tests the shifted operator on the entire Fock space.

For the fit, write $R$ for the symmetric two-body difference in the coordinates defined below and $u$ for the spatial identity. The initial least-squares choice is

$$
x=\frac{Ru}{54}-\frac{u(u^\top Ru)}{2\cdot54^2}.
$$

Subtracting $xu^\top+ux^\top$ leaves a matrix that annihilates $u$. With the table words fixed, refine the shift against the sum of the mixed-spin, symmetric and alternating sector estimates. Center the linear residual at a median eigenvalue and choose the scalar by the normalized trace.

The stored $54\times54$ matrix is symmetric entry for entry. The declared shift on the sector is $-35.36556683679524$ Ha.
Reading the binary64 inputs as rationals gives $\operatorname{tr}X+\kappa=-57/288230376151711744$ Ha and $f(54)$ minus the declared shift equal to $13/4503599627370496$ Ha. The sector identity uses the polynomial value.

## Normalization bounds

Let $B$ be the signal block. As a compression of a unitary, it has norm at most one. For normalized 54-electron states with unshifted energies $E_+$ and $E_-$, subtract the two expectation inequalities for the approximation by $\alpha B$. The common center cancels as in `twoStateBound` in `certificates/reflected-factors`, giving

$$
E_+-E_-\le 2\alpha+2\delta.
$$

Two Slater determinants give $\alpha\ge 36.68083517582$ Ha. The gap to the declared normalization is at most 19.50529058623 Ha. This argument allows every shift of the stated form and does not require either determinant to be an eigenstate.

For each spin take a real rank-27 projector. Subtract half the identity from each to obtain $A$ and $B'$ and put $L=A+B'$. With one- and two-electron integrals $h,g$, define

$$
C_{pq}=h_{pq}+\sum_r g_{pqrr}-\tfrac12\sum_r g_{prrq},\qquad
J(L,L)=\sum_{pqrs}g_{pqrs}L_{pq}L_{rs},\qquad
K(A,A)=\sum_{pqrs}g_{pqrs}A_{ps}A_{rq}.
$$

The energy relative to the normalized trace is

$$
\langle C,L\rangle+\tfrac12\bigl(J(L,L)-K(A,A)-K(B',B')\bigr).
$$

Start both spins in the top 27 eigenspace of $C$ for the high trial and the bottom 27 for the low trial. Update the occupied spaces from the corresponding extremes of the energy gradients. Use 25 updates for the high trial.
For the low trial use 80, mixing 8% of each new gradient into the preceding effective matrix, initially $C$. At update six perturb the two matrices symmetrically using successive lower triangles in row order from standard normal draws with NumPy `default_rng(117)`, scaled by $0.004$.
Refine the two projectors by L-BFGS in graph coordinates. For occupied and complementary frames $U,V$, vary $Z$ in the projector onto the columns of $U+VZ$.

For the error check round each symmetric projector to the $2^{-54}$ grid. For the resulting matrix $F$, rounding its eigenvalues at $1/2$ moves it by at most $2\lVert F^2-F\rVert_F$ in Frobenius norm. This follows from the scalar inequality $\min(|t|,|1-t|)\le 2|t^2-t|$.
Check the rank of the resulting projector by allowing $\sqrt{54}$ times this distance in the trace. For a summed distance bound $\rho$ over both spins, enlarge the energy interval by

$$
\rho\sum_{pq}|h_{pq}|+\rho(3+\rho)\sum_{pqrs}|g_{pqrs}|.
$$

Integer contractions with integrals on the $2^{-128}$ grid give $E_+\ge 56.674967788186$ Ha and $E_-\le -16.688302563460$ Ha relative to the same constant. Only these expectation enclosures enter the bound.

### Dual for fixed probabilities

A stronger test fixes the decoded probabilities and signs and uses ideal centered reflections. The phase-gradient error is checked separately.
Occupy the top 27 eigenvectors of $C$ with both spins and compare with the complementary closed shell. Complementation negates both centered projectors. All constant and quadratic terms agree. With eigenvalues in descending order the target half-difference is

$$
\Delta E=\sum_{j=1}^{27}\lambda_j(C)-\sum_{j=28}^{54}\lambda_j(C)\ge 19.4943326616619\ \mathrm{Ha}.
$$

Let $p_j$ be the outer mass of row $j$ and $z_j$ its conditional inactive fraction. The linear row contributes at most $\alpha p_0$. Write $-d_j,d_j$ for the first moments of the centered active observable on the two shells. Its norm is at most $1-z_j$ by the triangle inequality.
The second moments coincide under complementation, even when they differ from $d_j^2$. Expanding the ordinary response below gives half-difference $4z_j d_j$. Reversing the active sign on just one side makes the response even and its half-difference zero.

Let $\mathcal P$ contain the ordinary quadratic rows, including row 1. The integer tables give

$$
p_0=\frac{13846628469}{68719476736},\qquad
c=p_0+4\sum_{j\in\mathcal P}p_j z_j(1-z_j)=\frac{443184616426453222421615}{1208925819614629174706176}.
$$

There are 122 nonzero summands in the sum. The outer and conditional denominators before reduction are $2^{38}$ and $2^{22}$. On the common denominator $2^{82}$ the numerator of $c$ is $1772738465705812889686460$ (81 bits). The reduced numerator has 79 bits.
In the companion C99 check, the local operation $w+4pza$ acts on 16-bit digits of the integer counts with $w<2^{60}$. The place values multiply, so the sum of the weighted triple terms gives four times the product of the three represented values. Accumulating the results in multiple limbs keeps the full coefficient and the cross products for the final inequalities exact.

Give the upper and lower expectation tests equal dual weights $1/(2c)$. Their common center drops out, so $\alpha c\ge\Delta E-\delta$ and

$$
\alpha\ge\frac{19.4943326616619-\delta}{c}\ge 53.174758501787\ \mathrm{Ha}.
$$

The gap to the declared normalization is at most 3.011367260254 Ha. The gap uses the unrounded lower bound.
The Lean proofs `shellDifference`, `closedShellDual` and `decodedDual` in `certificates/reflected-factors` give the cancellation, the conditional inequality and its application to digit sums. The energy enclosures and the decoded table values are numerical inputs to those statements.

## Projection and compensated factor rounding

Represent each real symmetric spatial matrix by its lower triangle, multiplying off-diagonal entries by $\sqrt2$. This identifies the Frobenius inner product with the Euclidean product on 1,485 coordinates. Write $G$ for the two-electron form and $u$ for the vector of the identity. Then $u^\top u=54$.
The orthogonal projector $P=\mathrm{Id}-uu^\top/54$ removes every allowed two-body number shift, since

$$
P(G+xu^\top+ux^\top)P=PGP.
$$

The $uu^\top$ direction is included by taking $x$ proportional to $u$. The Lean lemmas `projectionFormula` and `numberShiftInvisible` in `certificates/reflected-factors` prove the formula with the denominator cleared. The sector identity in `certificates/block-encoding` accounts for the action of the same shift on states.

Retain 1,100 positive spectral directions of $PGP$ and scale each eigenvector by the square root of its eigenvalue. Stack them as rows. Mixing rows by an orthogonal matrix preserves their Gram matrix, but changes the spectra of the individual spatial factors.
Mix the first 439 rows using the Cayley map $(\mathrm{Id}-K)(\mathrm{Id}+K)^{-1}$ for skew $K$. A limited-memory quasi-Newton fit prices the median-centered spectra and the remaining linear term together.

For a pair of rows $A,B$ choose $c^2+s^2=1$ with $s>0$. Here $c$ is a rotation cosine. Set

$$
X=cA+sB,\qquad Y=cB-sA.
$$

Quantize $X$ and decode the stored basis, circuit angles and conditional probabilities. If the reconstructed row is $X+E$, use the partner target $\widetilde Y=Y+(c/s)E$. The pair $s(X+E),s\widetilde Y$ is the rotation of $sA,sB+E$. Thus

$$
\begin{aligned}
s^2(X+E)^\top(X+E)+(sY+cE)^\top(sY+cE)
&=s^2(A^\top A+B^\top B)\\
&\quad+s(B^\top E+E^\top B)+E^\top E.
\end{aligned}
$$

The $A^\top E+E^\top A$ term cancels exactly. The remaining cross term involves $B$ and scales as $1/s$ after division. This favors a small partner but penalizes very small $s$.
For $(c,s)=(3/5,4/5)$, $A=1$, $B=0$ and $E=1/5$, leaving $Y$ unchanged would increase the sum of squares by $7/25$, including a linear contribution of $6/25$. The identity and example are `compensatedGram` and `uncompensatedExample` in `certificates/reflected-factors`.

After each batch subtract the Gram matrix of the decoded rows and refit the residual, aligning the new factors to the corrected targets by an orthogonal fit. Three batches fixed 438, 221 and 2 rows in turn. The last fit supplied the remaining 439.
The cancellation precedes rounding the partner. The final error bound includes that rounding and outer sampling.

Row 0 absorbs the remaining one-body term. Rows 1 and 2 have equal outer mass $\frac{1511585}{274877906944}$, identical signed conditional masses and identical decoded circuit angles. Their inactive fraction is $z=1/2$. Write $-D$ for the active contribution to the conditional average and $Z=z\,\mathrm{Id}$.
On row 2 the active sign reverses on one side. The same-label product then averages to $2Z-\mathrm{Id}$. The two responses are

$$
R_+=2(Z-D)^2-\mathrm{Id},\qquad
R_-=2(Z-D)(Z+D)-(2Z-\mathrm{Id}).
$$

The squares in $D$ cancel. By `reflectedPair` and `balancedPair` in `certificates/reflected-factors`,

$$
R_++R_-=(4z^2-2z)\mathrm{Id}-4zD=-2D\quad\text{at }z=1/2.
$$

This supplies a linear correction before multiplying by the common weight. Of the other 1,100 quadratic rows, 121 have positive inactive mass.

Each basis uses $54\cdot53/2=1{,}431$ Givens rotations. Nearest rounding on the 48-bit storage grid changes one angle by at most $\pi/2^{48}$ radians. A change of $\theta$ perturbs a plane rotation by $2|\sin(\theta/2)|\le|\theta|$ in operator norm.
Telescoping the product of orthogonal matrices bounds the basis perturbation from storage alone by $1431\pi/2^{48}$. This precision fits the 16 MiB limit. The decoded 20-bit angles determine the circuit lookup width.

## Fixed-table and rank bounds

Use the Hilbert–Schmidt inner product normalized by the full Fock dimension. The matrix-unit excitations for each spin, centered by half the single-particle trace, are orthogonal with norm $1/2$. Products between spins have norm $1/4$. Projection onto their span is contractive, as is compression by $P$ on the two matrix indices. The normalized Hilbert–Schmidt norm of the error is bounded by its operator norm.
Consequently the mixed-spin coefficient matrix $\widehat G$ of any such approximation satisfies

$$
\lVert PGP-P\widehat G P\rVert_F\le 4\delta=0.0032\ \mathrm{Ha}.
$$

In the ideal reflection model each quadratic label contributes at most one signed outer product. With $p$ positive products, adding any negative ones leaves at most $p$ positive eigenvalues. By Hoffman–Wielandt the Frobenius error is at least the Euclidean norm of the positive eigenvalue tail of $PGP$ after $p$.
At $p=399$ that tail is at least 0.003221372161076581 Ha. Thus at least 400 positive terms are necessary. The 1,100 retained after cancellation are 700 above this count.

For the spectral enclosures set $S=2^{54}$ and round the integrals to this grid. Subtract the two diagonal means of the symmetric two-body matrix and add the grand diagonal mean at their intersection. Scale off-diagonal coordinates using the lower grid neighbor of $\sqrt2$ for a single factor and 2 for a pair. Allow $16/S$ per projected entry and $109/S$ per entry of $C$.
For either stored matrix $M$ of dimension $n$, round an orthonormal eigensystem $V,\Lambda$ to the grid. If $\gamma=\lVert V^\top V-\mathrm{Id}\rVert_F<1/2$, the polar factor is within $\gamma$ of $V$. With entry allowance $\epsilon$, a bound on the Euclidean error in the ordered eigenvalues is

$$
\lVert MV-V\Lambda\rVert_F+\bigl(\lVert M\rVert_F+\max_j|\Lambda_{jj}|\bigr)\gamma+n\epsilon.
$$

Integer products bound this expression by $3.19\times10^{-12}$ for $PGP$ and $4.70\times10^{-13}$ for $C$. Subtract the first error from the tail and $\sqrt{54}$ times the second from the difference of the two eigenvalue sums, retaining the unrounded bounds in the calculation.

For the fixed SelectSwap tables the address widths are $(11,17,17)$, the lengths $(2048,70592,70582)$ and the word widths $(38,22,1062)$ in outer, inner and angular order. For $k$ address bits enumerate every split $0\le s<k$ and both choices of retaining or releasing the swap register.
With word width $w$, a lookup leaves $w2^s$ live bits plus $w(2^s-1)$ if retained. All three are live just after the angle lookup. Adding the 189 fixed qubits rules out 22,909 of 25,432 combinations before temporary allocations.
Replay the builder's allocations and releases for the remaining 2,523 cases. Of the original 25,432, exactly 2,513 fit in 20,000 logical qubits. Add the lookup and erasure costs with multiplicities $(1,2,2)$ to the fixed 129,744 T gates. Retaining all three registers at splits $(3,6,3)$ uniquely attains 594,976 T gates per use. The next distinct cost is 597,104. The global minimum over encodings remains open.

## Search and dead ends

The search varied the number of factors, both angle precisions, both coin widths, pairings, the relative weights of linear and quadratic contributions and the number shift. A greedy pairing schedule used a local estimate with exponent 1.7 and a sine cap of $0.64$. The final screen compared 29 decoded recipes. The last shift adjustment moved the sector estimate from approximately 0.000752661107 to 0.000747803307 Ha. These estimates guided the search.
Changing an even number of column signs preserves the projectors and the orientation. Choosing signs subject to this parity constraint reduced the count of set bits in one copy of the angle table from 34,672,187 to 33,964,591. Grouping nearby rows by Hamming distance kept the first three labels fixed. The builder charges a fixed lookup cost for these lengths and widths, so no T savings are attributed to the shorter path.

At 1,024 bases the address widths fall to $(10,16,16)$. For 1,021 quadratic directions a continuous fit reduced a three-sector estimate from $0.00115362$ to $0.00101545$ Ha. The staged bound with 48 stored bits and 21 circuit bits was $0.0013301482735155804$ Ha.
At 1,097 bases with 20 circuit bits the bound was $0.0008194874968981535$ Ha. At 1,109 bases with 19 bits it was $0.001115416767295865$ Ha. Neither met the tolerance. Other factorizations at these widths remain possible.

The two tolerances shared several CPU-hours of fitting and screening. Ten completed numerical runs on a shared T4 took about 16 minutes in total. The numerical work used Python 3.12.3, NumPy 2.4.6, SciPy 1.17.1, PyTorch, Qiskit 2.6.3 and C99.

## Baseline comparison

The entries give $\alpha\times T$ per use, T-depth and logical qubits in that order. Products are rounded to two decimal places. The product falls by 89.16% relative to the reflected baseline.

- `baseline-be-femoco-reiher-108q-delta8e-4-df-reflected` — 308,522,518.51, 418,400, 15,083.
- This circuit — 33,429,396.36, 170,574, 19,563.

## Reproduction

Use Synthesis Challenge at `ed62c1d6737f665c1ef747982ed690aae0989df9`, suite 0.18.0. The entry is `submissions/femoco-reiher-108q-delta8e-4-balanced-factors/submission.json`. Its `artifact.sha256` pins the 12,995,262-byte ASCII recipe to `4a8889269bf4663990fe1e0a4a02ac0ba7a55a7c8b7695021df162842d59d304`. The single gzip member has 9,742,611 bytes and SHA-256 `927ea24ba3f39787f627e00ca023940965a4f907276f4ebb8bafc2768fda9ee7`.

1. Use `reflected-df-one-orbital-1` with 1,103 bases, 54 orbitals and $\alpha=56.18612576204157$ Ha. Follow the stored row order starting at zero. The outer alias table has 2048 bins and 27 coin bits. Each conditional table has 64 bins and 16 coin bits. A coin value below the keep threshold selects the original address. Otherwise take the alternative. The active, coefficient-sign and factor-sign arrays fix the responses.
2. Read each basis angle as $2\pi v/2^{48}$ in the plane order of `verify/be_recipe.py`. Its column decoder produces 53 words per orbital, with circuit angles $-4\pi v/2^{20}$. Use the three retained lookups described above.
3. Read the phase-gradient words in order. The first three are `HZ`, `Hs` and `Ht`. From zero-based index 3 through 19 use H followed by the stored synthesis of $R_z(-\pi/2^j)$, designed with `gridsynth_rz` at $10^{-14}$. Lowercase s and t are inverse gates. The declaration supplies every scalar and all 2,916 entries of the shift matrix.
4. The search used NumPy `default_rng` seeds 36004, 437103, 46806 and 995514 for equivalent angle charts, orbital reindexing, conditional alias choices and row-order repairs, respectively. All choices are fixed in the artifact. Rebuilding this single block encoding uses no randomness or time stepping.

For an offline check in the locked environment, set `SYNTH_BLOB_CACHE` to a directory containing the compressed artifact named by its compressed digest followed by `.txt.gz` and the pinned task data `6f86e9065822e9199d7b0ee6e15853db3458c11a3f7e23d87dd36c937ced0107.npz`. From the repository root run

```sh
export SYNTH_BLOB_OFFLINE=1
entry=submissions/femoco-reiher-108q-delta8e-4-balanced-factors/submission.json
uv run --frozen --no-dev --python 3.12 python -B verify/verify.py "$(dirname "$entry")"
```

The expected built gate-stream SHA-256 is `ae15263008586e0db4f505fa2a3bee6eafa2648a0a0d4e014499992a77cb8736`.

## Verification

The circuit uses 594,976 T gates per use at T-depth 170,574 on 19,563 logical qubits (108 system qubits and 19,455 ancillas). At $\alpha=56.18612576204157$ Ha the verifier reports $\alpha\times T=33429396.361396447$ in binary64 arithmetic. Phase-gradient preparation and its inverse cost 4,844 additional T gates. The expanded circuit contains 140,581,625 gates.

The unmodified verifier certifies a full-space operator-norm error of at most 0.0007535575479928342 Ha and separately bounds leakage by $1.5216372211611321\times 10^{-12}$ Ha. Rounded upward to 12 decimal places the bound is $0.000753557548\le 0.0008$ Ha. The 128-bit recheck with mpmath 1.3.0 passes at 0.0007535575479928034 Ha.

The number-sector identity, the factor identities and the conditional dual bound are proved in `github.com/copull-ai/proofs @ d259f5f6559ee3c3d094f243cd442639eeca72f8` (`certificates/block-encoding` and `certificates/reflected-factors`).
