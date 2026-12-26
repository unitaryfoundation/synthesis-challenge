"""Generate the molecular Hamiltonians of the Synthesis Challenge as Pauli-term data.

Run once, with the pinned PySCF and OpenFermion versions of the `generate`
extra in pyproject.toml (uv run --extra generate suite/generate/make_hamiltonians.py);
the output under suite/hamiltonians/ is committed. The
verifier never imports PySCF or OpenFermion: it reads only the committed data.

For every molecule this pins the geometry, basis, frozen core, the exact active
orbital indices, the Jordan-Wigner qubit ordering, the coefficient truncation
threshold and the identity-term handling. The target of the task is the
truncated Hamiltonian written here, not the untruncated one.

Cross-checks, all required to pass before anything is written:
  - the qubit Hamiltonian's lowest eigenvalue in the active electron-number
    sector equals PySCF's CASCI energy (|delta| < 1e-8 Ha);
  - for LiH, the two pi orbitals in the active space are degenerate (< 1e-8 Ha),
    so cylindrical symmetry is preserved;
  - for N2 and BeH2, the active orbitals have the pinned irreps in the pinned order, and
    no two of them are degenerate but BeH2's pi pair, which is whole and in the active space;
  - for N2, the tapered spectrum is that of the untapered sector.

    python make_hamiltonians.py [NAME ...]     default: every molecule

A molecule may pin more than its geometry, so that its data does not depend on
which solution or which phases a solver happens to return. N2 and BeH2 do:

  - Occupation. `irrep_nelec` fixes the electrons of the RHF determinant in each
    irrep of D2h. Stretched N2 has several RHF solutions, and PySCF's default run
    stops at a saddle point.
  - Orbital order. Active orbitals are in order of RHF energy, and their irreps
    must come out as `active_irreps`. The energies of a degenerate pair do not order
    it, so `pi_pair` is put in the order of its irreps there: x before y.
  - Orbital phases. An orbital's sign is free, and flipping it flips the sign of
    some Pauli terms. `phase_ao` names one atomic orbital for each active
    orbital, whose coefficient is made positive.
  - Tapering, for N2 only. `taper` removes the last orbital's two qubits. The parity of the
    spin-up electrons is conserved, so Z on the last spin-up qubit equals that
    parity times Z on every other spin-up qubit; the same holds for spin down.
  - Rounding. Coefficients are rounded to `decimals` places. Runs from different
    starting guesses agree to better than 1e-12, and a coefficient within 1e-12 of
    a rounding boundary is refused, so a rerun gives the same digits.
"""

import argparse
import pathlib
from importlib.metadata import version

import numpy as np
import openfermion as of
from pyscf import ao2mo, gto, mcscf, scf

from build_suite import dumps_canonical

HERE = pathlib.Path(__file__).parent.resolve()
OUT = HERE.parent / "hamiltonians"

# Terms with |coefficient| below this are dropped. It removes numerical noise
# only; dropping physically small terms is left to submitters.
TRUNCATION = 1e-10

# Qubit ordering: OpenFermion's interleaved spin orbitals under Jordan-Wigner,
# qubit 2p = active spatial orbital p spin up, qubit 2p+1 = spin down.
# Pauli strings are big-endian: character i acts on qubit i, and qubit 0 is the
# most significant bit, matching build_suite.pauli_matrix and
# openfermion.get_sparse_operator.
QUBIT_ORDERING = "openfermion-interleaved-jw (qubit 2p = orbital p up, 2p+1 = orbital p down)"

MOLECULES = {
    "h4_chain_sto3g_jw": {
        "description": "Linear H4 chain, equal spacing, STO-3G, all orbitals active, Jordan-Wigner.",
        "atom": [("H", (0.0, 0.0, 0.0)), ("H", (0.0, 0.0, 1.0)),
                 ("H", (0.0, 0.0, 2.0)), ("H", (0.0, 0.0, 3.0))],
        "unit": "Angstrom",
        "basis": "sto-3g",
        "charge": 0,
        "spin": 0,
        "frozen_core": [],
        "active": [0, 1, 2, 3],
        "active_electrons": 4,
        "pi_pair": None,
    },
    "lih_sto3g_fc_2e4o_jw": {
        "description": ("LiH at 1.595 A, STO-3G, Li 1s frozen, (2e, 4o) active space "
                        "{2sigma, 3sigma, 1pi_x, 1pi_y} (4sigma* dropped), Jordan-Wigner."),
        "atom": [("Li", (0.0, 0.0, 0.0)), ("H", (0.0, 0.0, 1.595))],
        "unit": "Angstrom",
        "basis": "sto-3g",
        "charge": 0,
        "spin": 0,
        "frozen_core": [0],
        "active": [1, 2, 3, 4],
        "active_electrons": 2,
        "pi_pair": [3, 4],
    },
    "n2_stretched_sto3g_6e6o_jw_tapered": {
        "description": ("N2 stretched to 2.0 A, STO-3G, 1s and 2s orbitals frozen, (6e, 6o) active space of all the 2p "
                        "orbitals, Jordan-Wigner with the two spin parities tapered: 12 spin orbitals on 10 qubits."),
        "atom": [("N", (0.0, 0.0, 0.0)), ("N", (0.0, 0.0, 2.0))],
        "unit": "Angstrom",
        "basis": "sto-3g",
        "charge": 0,
        "spin": 0,
        "frozen_core": [0, 1, 2, 3],
        "active": [4, 5, 6, 7, 8, 9],
        "active_electrons": 6,
        "pi_pair": None,
        "symmetry": "D2h",
        # Electrons of the RHF determinant in each irrep: the pi and pi* orbitals along x are filled, those along y empty.
        "irrep_nelec": {"Ag": 6, "B1u": 4, "B3u": 2, "B2g": 2, "B2u": 0, "B3g": 0},
        "active_irreps": ["B3u", "B2g", "Ag", "B2u", "B1u", "B3g"],
        "phase_ao": ["0 N 2px", "0 N 2px", "0 N 2pz", "0 N 2py", "0 N 2pz", "0 N 2py"],
        "taper": True,
        "decimals": 9,
        "reference_note": ("RHF with the occupation above, stable among solutions that keep D2h. PySCF's default run stops at a "
                           "saddle point 179 mHa higher. A solution 17 mHa lower breaks D2h and is not used."),
    },
    "beh2_stretched_sto3g_fc_4e5o_jw": {
        "description": ("Linear BeH2 with both bonds stretched to 2.0 A, STO-3G, Be 1s frozen, (4e, 5o) active space: every "
                        "valence orbital but the highest, with the degenerate pi pair whole, Jordan-Wigner."),
        "atom": [("H", (0.0, 0.0, -2.0)), ("Be", (0.0, 0.0, 0.0)), ("H", (0.0, 0.0, 2.0))],
        "unit": "Angstrom",
        "basis": "sto-3g",
        "charge": 0,
        "spin": 0,
        "frozen_core": [0],
        "active": [1, 2, 3, 4, 5],
        "active_electrons": 4,
        "pi_pair": [4, 5],
        "symmetry": "D2h",
        "irrep_nelec": {"Ag": 4, "B1u": 2, "B2u": 0, "B3u": 0},
        "active_irreps": ["Ag", "B1u", "Ag", "B3u", "B2u"],
        "phase_ao": ["1 Be 2s", "1 Be 2pz", "1 Be 2s", "1 Be 2px", "1 Be 2py"],
        "decimals": 9,
        "reference_note": ("RHF with the occupation above, the lowest of the closed-shell D2h occupations scanned and stable "
                           "against real RHF rotations. It is unstable towards UHF, as stretched bonds are."),
    },
}


def taper_spin_parities(terms, n_qubits, electrons):
    """Remove the last orbital's two qubits from Pauli terms that conserve both spin parities.

    With s = (-1)^(electrons of one spin), Z on that spin's last qubit equals s times Z on its other qubits. X or Y
    on the last qubit is left out: which value that qubit has is implied by the others. Y = i X Z there, so its Z
    is replaced in the same way.
    """
    last = {0: n_qubits - 2, 1: n_qubits - 1}
    s = -1 if (electrons // 2) % 2 else 1
    product = {("I", "Z"): ("Z", 1), ("Z", "Z"): ("I", 1), ("X", "Z"): ("Y", -1j), ("Y", "Z"): ("X", 1j)}  # letter times Z
    out = {}
    for pauli, c in terms:
        factor, chars = 1, list(pauli)
        for spin, q in last.items():
            if sum(chars[k] in "XY" for k in range(spin, n_qubits, 2)) % 2:
                raise RuntimeError(f"{pauli} changes a spin parity")
            if chars[q] in "ZY":
                factor *= s * (1j if chars[q] == "Y" else 1)
                for k in range(spin, q, 2):
                    chars[k], phase = product[chars[k], "Z"]
                    factor *= phase
        if abs(complex(factor).imag) > 0:
            raise RuntimeError(f"{pauli}: complex coefficient after tapering")
        key = "".join(chars[:n_qubits - 2])
        out[key] = out.get(key, 0.0) + complex(factor).real * c
    return out


def rounded(terms, decimals):
    """Coefficients rounded to `decimals` places, refusing one that noise of 1e-12 could round either way."""
    for p, c in terms.items():
        scaled = abs(c) * 10 ** decimals
        if abs(scaled - np.floor(scaled) - 0.5) < 1e-12 * 10 ** decimals:
            raise RuntimeError(f"{p}: {c!r} is too close to a rounding boundary")
    return {p: round(c, decimals) for p, c in terms.items()}


def order_pi_pair(spec, mf, mo_irreps):
    """Put a degenerate pair in the order of its pinned irreps: its energies differ by noise only, which may swap it."""
    pair = spec["pi_pair"]
    want = [spec["active_irreps"][spec["active"].index(i)] for i in pair]
    if [mo_irreps[i] for i in pair] == want[::-1]:
        mf.mo_coeff[:, pair], mf.mo_energy[pair] = mf.mo_coeff[:, pair[::-1]], mf.mo_energy[pair[::-1]]
        for i, irrep in zip(pair, want):
            mo_irreps[i] = irrep


def pin_orbitals(name, spec, mol, mf, mo_irreps):
    """Check the active orbitals' irreps and gaps, and fix the sign of each. Returns the coefficients."""
    active = spec["active"]
    if [mo_irreps[i] for i in active] != spec["active_irreps"]:
        raise RuntimeError(f"{name}: active irreps {[mo_irreps[i] for i in active]} != {spec['active_irreps']}")
    # Between neighbours from the last frozen orbital to the first one left out, except inside the degenerate pair.
    levels = [*spec["frozen_core"][-1:], *active, *range(active[-1] + 1, len(mf.mo_energy))[:1]]
    gaps = np.array([mf.mo_energy[b] - mf.mo_energy[a] for a, b in zip(levels, levels[1:]) if [a, b] != spec["pi_pair"]])
    if gaps.min() < 1e-3:
        raise RuntimeError(f"{name}: active orbitals are degenerate or out of order (gaps {gaps})")
    C, labels = mf.mo_coeff.copy(), [label.strip() for label in mol.ao_labels()]
    for i, ao in zip(active, spec["phase_ao"]):
        c = C[labels.index(ao), i]
        if abs(c) < 0.1:
            raise RuntimeError(f"{name}: {ao} is too small in orbital {i} to fix its phase")
        C[:, i] *= np.sign(c)
    return C


def dense(terms, n_qubits):
    return sum(c * of.get_sparse_operator(of.QubitOperator(
        " ".join(f"{ch}{i}" for i, ch in enumerate(p) if ch != "I")), n_qubits=n_qubits) for p, c in terms).toarray()


def pinned_record(name, spec, mf, mo_irreps, kept, dropped, untapered, n_qubits, e_casci):
    """The data of a molecule with pinned orbitals, after checking it against CASCI and, if tapered, the full Hamiltonian."""
    taper, electrons = spec.get("taper"), spec["active_electrons"]
    n_full = n_qubits + (2 if taper else 0)
    H = dense(kept, n_qubits)
    evals = np.linalg.eigvalsh(H)
    bits = (np.arange(1 << n_full)[:, None] >> np.arange(n_full)[::-1]) & 1  # column q is qubit q
    up, down = bits[:, 0::2].sum(axis=1), bits[:, 1::2].sum(axis=1)
    half = electrons // 2
    sector = np.where((up % 2 == half % 2) & (down % 2 == half % 2))[0] if taper else np.arange(1 << n_full)
    # Dropping the last two qubits keeps the order of the sector's states, so the matrices are equal, not only similar,
    # up to the rounding of each coefficient.
    tolerance = 1e-10 + 0.5 * len(kept) * 10.0 ** -spec["decimals"]
    if taper:
        full = dense(untapered.items(), n_full)[np.ix_(sector, sector)]
        if np.abs(full - H).max() > tolerance:
            raise RuntimeError(f"{name}: the tapered Hamiltonian is not the untapered one on its sector "
                               f"({np.abs(full - H).max():.1e})")
    fixed = np.where((up[sector] == half) & (down[sector] == half))[0]
    block = H[np.ix_(fixed, fixed)]
    e_sector = float(np.linalg.eigvalsh(block)[0])
    if abs(e_sector - e_casci) > tolerance:
        raise RuntimeError(f"{name}: sector ground energy {e_sector} != CASCI {e_casci}")
    reference = int("1" * electrons + "0" * (n_qubits - electrons), 2)
    if abs(H[reference, reference].real - mf.e_tot) > tolerance:
        raise RuntimeError(f"{name}: the reference determinant's energy is not the RHF energy")
    active, digits = spec["active"], 8  # figures for reference, with fewer places than the noise and the rounding
    return {
        "model": name,
        "description": spec["description"],
        "generator": {"script": "make_hamiltonians.py", "pyscf": version("pyscf"), "openfermion": version("openfermion"),
                      "numpy": version("numpy")},
        "geometry": {"unit": spec["unit"], "atoms": [[a, list(xyz)] for a, xyz in spec["atom"]]},
        "basis": spec["basis"],
        "charge": spec["charge"],
        "spin": spec["spin"],
        "reference": "RHF",
        "reference_occupation": spec["irrep_nelec"],
        "reference_note": spec["reference_note"],
        "point_group": spec["symmetry"],
        "frozen_core_orbitals": spec["frozen_core"],
        "active_orbitals": active,
        "active_orbital_irreps": [mo_irreps[i] for i in active],
        "active_orbital_energies": [round(float(mf.mo_energy[i]), digits) for i in active],
        "active_orbital_phases": [f"the coefficient of {ao} is positive" for ao in spec["phase_ao"]],
        "active_electrons": electrons,
        "qubit_ordering": QUBIT_ORDERING + (", for the first five active orbitals" if taper else ""),
        **({"tapering": {
            "removed": f"qubits {n_full - 2} and {n_full - 1}, the last active orbital with spin up and spin down",
            "sector": f"an odd number of electrons of each spin, as in the reference with {half} of each",
            "rule": ("the last orbital holds a spin-up electron exactly when the number of spin-up electrons in the "
                     "others is even, and likewise for spin down"),
        }} if taper else {}),
        "coefficient_decimals": spec["decimals"],
        "truncation_threshold": TRUNCATION,
        "terms_dropped_by_truncation": dropped,
        "identity_term": "kept: nuclear repulsion and frozen-core energy are included in the all-I coefficient",
        "num_qubits": n_qubits,
        "hf_energy": round(float(mf.e_tot), digits),
        "casci_energy": round(e_casci, digits),
        "sector_ground_energy": round(e_sector, digits),
        "full_spectrum_min": round(float(evals[0]), digits),
        "full_spectrum_max": round(float(evals[-1]), digits),
        "terms": [[p, c] for p, c in kept],
    }


def build(name, spec):
    mol = gto.M(atom=spec["atom"], unit=spec["unit"], basis=spec["basis"],
                charge=spec["charge"], spin=spec["spin"], symmetry=spec.get("symmetry", True), verbose=0)
    mf = scf.RHF(mol)
    mf.conv_tol = 1e-12
    if "irrep_nelec" in spec:
        # The error of the energy is quadratic in that of the orbitals, and the coefficients need the orbitals.
        mf.irrep_nelec, mf.conv_tol, mf.conv_tol_grad = spec["irrep_nelec"], 1e-14, 1e-11
    mf.kernel()
    if not mf.converged:
        raise RuntimeError(f"{name}: RHF did not converge")

    labels = list(mol.irrep_name[i] for i in range(len(mol.irrep_name)))
    orb_irreps = list(scf.hf_symm.get_orbsym(mol, mf.mo_coeff))
    irrep_of = {mol.irrep_id[i]: labels[i] for i in range(len(labels))}
    mo_irreps = [irrep_of[i] for i in orb_irreps]

    core, active = spec["frozen_core"], spec["active"]
    if spec["pi_pair"]:
        if "active_irreps" in spec:
            order_pi_pair(spec, mf, mo_irreps)
        a, b = spec["pi_pair"]
        gap = abs(mf.mo_energy[a] - mf.mo_energy[b])
        if gap > 1e-8 or mo_irreps[a] == mo_irreps[b] or not all(
                lbl in ("E1x", "E1y", "B3u", "B2u") for lbl in (mo_irreps[a], mo_irreps[b])):
            raise RuntimeError(f"{name}: orbitals {a},{b} are not the degenerate pi pair "
                               f"({mo_irreps[a]}, {mo_irreps[b]}, gap {gap:.2e})")

    C = pin_orbitals(name, spec, mol, mf, mo_irreps) if "phase_ao" in spec else mf.mo_coeff
    nmo = C.shape[1]
    hcore = C.T @ mf.get_hcore() @ C
    eri = ao2mo.restore(1, ao2mo.kernel(mol, C), nmo)  # chemist (pq|rs)

    e_core = mol.energy_nuc()
    for c in core:
        e_core += 2.0 * hcore[c, c]
    for c in core:
        for d in core:
            e_core += 2.0 * eri[c, c, d, d] - eri[c, d, d, c]
    h1 = hcore.copy()
    for c in core:
        h1 += 2.0 * eri[:, :, c, c] - eri[:, c, c, :]
    h1 = h1[np.ix_(active, active)]
    g = eri[np.ix_(active, active, active, active)]
    # OpenFermion convention: two_body[p,q,r,s] = <pq|rs> = (ps|qr).
    two_body = np.asarray(g.transpose(0, 2, 3, 1), order="C")
    one_so, two_so = of.chem.molecular_data.spinorb_from_spatial(h1, two_body)
    op = of.InteractionOperator(e_core, one_so, 0.5 * two_so)
    qubit_op = of.jordan_wigner(op)
    n_qubits = 2 * len(active)

    terms = {}
    for term, coeff in qubit_op.terms.items():
        if abs(coeff.imag) > 1e-12:
            raise RuntimeError(f"{name}: complex coefficient on {term}")
        chars = ["I"] * n_qubits
        for q, p in term:
            chars[q] = p
        terms["".join(chars)] = terms.get("".join(chars), 0.0) + float(coeff.real)
    untapered = dict(terms)
    if spec.get("taper"):
        terms = taper_spin_parities(terms.items(), n_qubits, spec["active_electrons"])
        n_qubits -= 2
    if "decimals" in spec:
        terms = rounded(terms, spec["decimals"])
    kept = sorted((p, c) for p, c in terms.items() if abs(c) >= TRUNCATION)
    dropped = sum(1 for c in terms.values() if abs(c) < TRUNCATION)

    # Cross-check the truncated qubit Hamiltonian against CASCI.
    cas = mcscf.CASCI(mf, len(active), spec["active_electrons"])
    mo = cas.sort_mo([i + 1 for i in active], base=1)
    e_casci = float(cas.kernel(mo)[0])
    if "phase_ao" in spec:
        return pinned_record(name, spec, mf, mo_irreps, kept, dropped, untapered, n_qubits, e_casci)
    H = dense(kept, n_qubits)
    number = of.get_sparse_operator(of.number_operator(n_qubits), n_qubits=n_qubits).toarray().real.diagonal()
    sector = np.where(np.isclose(number, spec["active_electrons"]))[0]
    e_sector = float(np.linalg.eigvalsh(H[np.ix_(sector, sector)])[0])
    if abs(e_sector - e_casci) > 1e-8:
        raise RuntimeError(f"{name}: sector ground energy {e_sector} != CASCI {e_casci}")
    evals = np.linalg.eigvalsh(H)

    return {
        "model": name,
        "description": spec["description"],
        "generator": {
            "script": "make_hamiltonians.py",
            "pyscf": version("pyscf"),
            "openfermion": version("openfermion"),
            "numpy": version("numpy"),
        },
        "geometry": {"unit": spec["unit"], "atoms": [[a, list(xyz)] for a, xyz in spec["atom"]]},
        "basis": spec["basis"],
        "charge": spec["charge"],
        "spin": spec["spin"],
        "reference": "RHF",
        "frozen_core_orbitals": core,
        "active_orbitals": active,
        "active_orbital_irreps": [mo_irreps[i] for i in active],
        "active_orbital_energies": [float(mf.mo_energy[i]) for i in active],
        "active_electrons": spec["active_electrons"],
        "qubit_ordering": QUBIT_ORDERING,
        "truncation_threshold": TRUNCATION,
        "terms_dropped_by_truncation": dropped,
        "identity_term": ("kept: nuclear repulsion and frozen-core energy are included in the "
                          "all-I coefficient, which sets the controlled tasks' relative phase"),
        "num_qubits": n_qubits,
        "casci_energy": e_casci,
        "sector_ground_energy": e_sector,
        "full_spectrum_min": float(evals[0]),
        "full_spectrum_max": float(evals[-1]),
        "terms": [[p, c] for p, c in kept],
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="Generate the molecular Hamiltonians.")
    ap.add_argument("names", nargs="*", metavar="NAME", help="molecules to generate; default all")
    names = ap.parse_args(argv).names or list(MOLECULES)
    if unknown := set(names) - set(MOLECULES):
        ap.error(f"unknown molecule: {', '.join(sorted(unknown))}")
    OUT.mkdir(exist_ok=True)
    for name in names:
        spec = MOLECULES[name]
        data = build(name, spec)
        (OUT / f"{name}.json").write_text(dumps_canonical(data))
        print(f"{name}: {data['num_qubits']} qubits, {len(data['terms'])} terms "
              f"(dropped {data['terms_dropped_by_truncation']}), CASCI {data['casci_energy']:.8f}, "
              f"spectrum [{data['full_spectrum_min']:.4f}, {data['full_spectrum_max']:.4f}], "
              f"active irreps {data['active_orbital_irreps']}")


if __name__ == "__main__":
    main()
