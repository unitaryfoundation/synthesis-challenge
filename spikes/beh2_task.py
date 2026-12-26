"""Is BeH2 (4e, 5o) at 2.0 A on 10 qubits ready to be a scored task? For fieldnotes/2026-12-26-beh2-10q-pilot.md.

    <chem>/bin/python spikes/beh2_task.py molecule     build and check the Hamiltonian, and save it (seconds)
    python spikes/beh2_task.py census                  spectrum, groups, layers and exact-rotation errors (seconds)
    python spikes/beh2_task.py search <formula> [steps] [t]
                                                       a group order with a small error (seconds)
    python spikes/beh2_task.py tune <formula> <layout> [ancillas]
                                                       tune one circuit through the verifier (minutes)
    python spikes/beh2_task.py one <formula> <layout> <steps> <ancillas> <precision>
                                                       one circuit through the verifier (seconds)
    python spikes/beh2_task.py times                   step counts at longer times, estimates only (seconds)
    python spikes/beh2_task.py report                  the saved results, with the frontier

<chem> is the environment with PySCF and OpenFermion that spikes/molecular_candidates.py describes. `molecule` writes
the terms to ~/.cache/synthesis-challenge/beh2-4e5o.json, or to $BEH2_JSON. They are not committed, and every other
command refuses a file whose terms do not have the pinned SHA-256.
"""

import hashlib
import itertools
import json
import math
import os
import pathlib
import sys
from unittest import mock

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / d) for d in ("verify", "baselines", "spikes")]
import baselines as b  # noqa: E402
import group_circuits as gc  # noqa: E402
import molecular_candidates as mc  # noqa: E402
import n2_task  # noqa: E402
import verify  # noqa: E402

DATA = pathlib.Path(os.environ.get("BEH2_JSON", pathlib.Path.home() / ".cache/synthesis-challenge/beh2-4e5o.json"))
TERMS_SHA256 = "0ac95655c9f9fc7d3759d0ebc802c632c61c707de605048db9bf8c5152b1a152"
RESULTS = ROOT / "spikes" / "beh2_results.txt"
N, T, EPSILON = 10, 0.48, 1e-3

# What a suite entry would pin. Orbitals 4 and 5 are the degenerate pi pair, taken whole, x before y.
ATOMS = [("H", (0.0, 0.0, -2.0)), ("Be", (0.0, 0.0, 0.0)), ("H", (0.0, 0.0, 2.0))]
ACTIVE, ELECTRONS, DECIMALS = [1, 2, 3, 4, 5], 4, 9
OCCUPATION = {"Ag": 4, "B1u": 2, "B2u": 0, "B3u": 0}
IRREPS = ["Ag", "B1u", "Ag", "B3u", "B2u"]
PHASE_AO = ["1 Be 2s", "1 Be 2pz", "1 Be 2s", "1 Be 2px", "1 Be 2py"]


def terms_sha256(terms):
    return hashlib.sha256(json.dumps([[p, c] for p, c in terms]).encode()).hexdigest()


def molecule(guess="minao"):
    """Build the terms with PySCF, scan the closed-shell occupations, and check stability and the energies."""
    import openfermion as of
    from pyscf import ao2mo, gto, mcscf, scf

    mol = gto.M(atom=ATOMS, basis="sto-3g", symmetry="D2h", verbose=0)

    def run(occupation=None, guess="minao"):
        mf = scf.RHF(mol)
        mf.conv_tol, mf.conv_tol_grad, mf.max_cycle = 1e-14, 1e-10, 300
        if occupation:
            mf.irrep_nelec = occupation
        mf.kernel(mf.get_init_guess(key=guess))
        return mf

    print(f"default run: {run().e_tot:.8f} Ha")
    for filled in itertools.combinations_with_replacement(("Ag", "B1u", "B2u", "B3u"), 3):
        occupation = {k: 2 * filled.count(k) for k in OCCUPATION}
        if occupation["Ag"] > 6 or occupation["B2u"] > 2 or occupation["B3u"] > 2 or occupation["B1u"] > 4:
            continue
        for guess in ("minao", "1e"):
            try:
                mf = run(occupation, guess)
                print(f"  occupation {occupation} from {guess}: {mf.e_tot:.8f} Ha, converged {mf.converged}")
            except Exception as e:  # noqa: BLE001  an occupation the solver refuses is reported, not hidden
                print(f"  occupation {occupation} from {guess}: {type(e).__name__} {e}")

    mf = run(OCCUPATION, guess)
    assert mf.converged
    names = dict(zip(mol.irrep_id, mol.irrep_name))
    irreps = [names[i] for i in scf.hf_symm.get_orbsym(mol, mf.mo_coeff)]
    # The pair is degenerate, so its order by energy is noise: it is fixed by irrep.
    order = sorted(range(len(irreps)), key=lambda i: (round(float(mf.mo_energy[i]), 6), irreps[i] != "B3u"))
    C, energies = mf.mo_coeff[:, order].copy(), mf.mo_energy[order]
    irreps = [irreps[i] for i in order]
    print("orbitals", [(k, round(float(e), 6)) for k, e in zip(irreps, energies)])
    assert [irreps[i] for i in ACTIVE] == IRREPS and abs(energies[4] - energies[5]) < 1e-8
    assert abs(energies[3] - energies[4]) > 1e-3 and abs(energies[5] - energies[6]) > 1e-3
    labels = [x.strip() for x in mol.ao_labels()]
    for i, ao in zip(ACTIVE, PHASE_AO):
        c = C[labels.index(ao), i]
        print(f"  orbital {i} {irreps[i]}: {ao} coefficient {abs(c):.4f}")
        assert abs(c) > 0.1
        C[:, i] *= np.sign(c)
    stability(mol, C, energies, mf)

    h = C.T @ mf.get_hcore() @ C
    g = ao2mo.restore(1, ao2mo.kernel(mol, C), C.shape[1])
    constant = mol.energy_nuc() + 2 * h[0, 0] + g[0, 0, 0, 0]
    h1 = (h + 2 * g[:, :, 0, 0] - g[:, 0, 0, :])[np.ix_(ACTIVE, ACTIVE)]
    two = np.asarray(g[np.ix_(ACTIVE, ACTIVE, ACTIVE, ACTIVE)].transpose(0, 2, 3, 1), order="C")
    one, two = of.chem.molecular_data.spinorb_from_spatial(h1, two)
    raw = {}
    for term, c in of.jordan_wigner(of.InteractionOperator(constant, one, 0.5 * two)).terms.items():
        assert abs(c.imag) < 1e-12
        letters = dict(term)
        raw["".join(letters.get(q, "I") for q in range(N))] = float(c.real)
    gaps = [abs(abs(c) * 1e9 % 1 - 0.5) for c in raw.values() if abs(c) > 1e-10]
    print(f"closest coefficient to a rounding boundary: {min(gaps) * 1e-9:.1e}")
    terms = sorted((p, round(c, DECIMALS)) for p, c in raw.items() if abs(c) >= 1e-10)

    cas = mcscf.CASCI(mf, len(ACTIVE), ELECTRONS)
    cas.mo_coeff = C
    cas.fix_spin_(ss=0)
    casci = float(cas.kernel(C)[0])
    H = mc.matrix_on(N, terms, np.arange(1 << N))
    fci = float(np.linalg.eigvalsh(H[np.ix_(*[mc.electron_states(N, range(1 << N), ELECTRONS)] * 2)])[0])
    print(f"RHF {mf.e_tot:.8f}, CASCI {casci:.8f}, own matrix {fci:.8f}, correlation {1000 * (fci - mf.e_tot):.3f} mHa")
    print(f"{len(terms)} terms, sha256 {terms_sha256(terms)}")
    if terms_sha256(terms) != TERMS_SHA256:
        sys.exit("not the pinned terms")
    DATA.parent.mkdir(parents=True, exist_ok=True)
    DATA.write_text(json.dumps({"n": N, "t": T, "hf": float(mf.e_tot), "casci": casci, "terms": terms}) + "\n")


def stability(mol, C, energies, mf):
    """Lowest eigenvalues of A + B for singlet (RHF) and triplet (RHF to UHF) real rotations, no symmetry imposed."""
    from pyscf import ao2mo
    g = ao2mo.restore(1, ao2mo.kernel(mol, C), C.shape[1])
    occupied, virtual = range(3), range(3, C.shape[1])
    pairs = [(i, a) for i in occupied for a in virtual]
    gap = np.diag([energies[a] - energies[i] for i, a in pairs])
    J = np.array([[g[i, a, j, b] for j, b in pairs] for i, a in pairs])
    K = np.array([[g[i, j, a, b] + g[i, b, j, a] for j, b in pairs] for i, a in pairs])
    for name, M in (("RHF to RHF", gap + 4 * J - K), ("RHF to UHF", gap - K), ):
        print(f"stability, {name}: lowest Hessian eigenvalue {np.linalg.eigvalsh(M)[0]:.4f} Ha")
    print("PySCF:", "internally stable" if mf.stability(return_status=True)[2] else "internally UNSTABLE")


# --- formulas and circuits ---

def load():
    d = json.loads(DATA.read_text())
    terms = [(p, c) for p, c in d["terms"]]
    if terms_sha256(terms) != TERMS_SHA256:
        raise ValueError(f"{DATA} does not hold the pinned terms")
    return terms


def task(ancillas=2, dense=(5800, 2300, 1100)):
    """The task as the suite would hold it, in memory only."""
    return {"id": "pilot-beh2-10q", "track": "molecular-evolution", "system_qubits": N, "target_qubits": N, "controlled": False,
            "t": T, "epsilon": EPSILON, "terms": [list(x) for x in load()], "max_ancillas": ancillas, "max_gates": 400_000,
            "max_dense_ops": list(dense)}


def formula(name, steps, order=None, t=T):
    """(groups, [[group, time], ...]). Names: file-2, file-4, size-2, size-4 (greedy groups over the terms in file order or
    from the largest down, Suzuki order 2 or 4) and rate2, the two-rate formula of the N2 baselines."""
    terms = [x for x in load() if set(x[0]) != {"I"}]
    if name == "rate2":
        return gc.two_rate_schedule(terms, t, steps)
    split, suzuki = name.split("-")
    groups = b.commuting_groups(terms) if split == "file" else gc.sorted_groups(terms)
    if order:
        if sorted(order) != list(range(len(groups))):
            raise ValueError("the order is not a permutation of the groups")
        groups = [groups[k] for k in order]
    return groups, n2_task.merged(b.suzuki_schedule(len(groups), t, steps, int(suzuki)))


def census():
    terms = load()
    w = np.linalg.eigvalsh(mc.matrix_on(N, terms, np.arange(1 << N)))
    print(f"spread {w[-1] - w[0]:.6f}, pi / spread {math.pi / (w[-1] - w[0]):.5f}")
    for name in ("file-2", "file-4", "size-2", "size-4", "rate2"):
        groups, _ = formula(name, 1)
        exact = n2_task.Exact(N, T, terms, groups)
        print(name, "groups", [len(g) for g in groups])
        for steps in range(1, 9):
            _, schedule = formula(name, steps)
            e, rotations = exact.error(schedule), sum(len(groups[g]) for g, _ in schedule)
            print(f"  steps {steps}: error {e:.3e}, {rotations} rotations, estimated T {n2_task.estimate(rotations, e)}", flush=True)
            if e < 3e-4:
                break
        if name in ("file-2", "size-2", "rate2"):
            for g in groups:
                equal = sorted((len(v) for v in n2_task.classes(g).values()), reverse=True)
                layers = {(p, a): len(gc.Group(g, N, pairing=p, ancillas=a).layers) for p in (False, True) for a in (0, 1, 2)}
                print(f"  {len(g)} terms, equal {equal}: layers single {[layers[False, a] for a in (0, 1, 2)]}, "
                      f"pairs {[layers[True, a] for a in (0, 1, 2)]}")


def times(*values):
    """A follow-up, not part of the criteria: the cheapest step count of each formula at other times, with T-counts estimated
    from exact-rotation errors. No circuit is built, and the searched order stays the one found at t = 0.48."""
    for t in map(float, values or (0.48, 1, 1.5, 2, 3, 4)):
        for name in ("size-2", "size-2+", "rate2", "size-4"):
            base = name.removesuffix("+")
            order, best, exact = ORDERS[base] if name.endswith("+") else None, None, None
            for steps in range(1, 41):
                groups, schedule = formula(base, steps, order, t)
                exact = exact or n2_task.Exact(N, t, load(), groups)
                e, rotations = exact.error(schedule), sum(len(groups[g]) for g, _ in schedule)
                cost = n2_task.estimate(rotations, e)
                if cost and best and cost >= best[0]:
                    break
                best = (cost, steps, rotations, float(f"{e:.3g}")) if cost else best
            print(f"t = {t:g}, {name}: estimated T, steps, rotations, error {best}", flush=True)


# Orders of the groups found by `search` at one step. They use this task's exact error, so they are instance_specific.
ORDERS = {"file-2": [9, 0, 1, 8, 6, 7, 4, 5, 2, 3, 10], "size-2": [2, 4, 7, 6, 3, 5, 1, 8, 0]}


def search(name, steps="1", t=T):
    """A group order with a small error, by the local search of molecular_candidates.py."""
    terms = load()
    if name.startswith("size"):  # its greedy groups follow the order of the terms given
        terms = sorted(terms, key=lambda x: (-round(abs(x[1]), 9), x[0]))
    order, error = mc.search_order(N, terms, float(t), int(steps), order=int(name.split("-")[1]))
    print(f"{name}, t = {t}, {steps} steps: error {error:.4e} with order {order}")


def build(name, layout, steps, ancillas, precision, synth=None):
    """One circuit. A name that ends in + takes the searched order of the groups. Layouts: plain (a Pauli gadget for each term), and one Clifford for each group with parallel layers of
    single or pair rotations, or with Hamming-weight phasing (triple, quad), as in n2_task.py."""
    synth, extra, words = synth or b.GridSynth(), list(range(N, N + ancillas)), {}
    exact = isinstance(synth, b.ExactRz)
    base = name.removesuffix("+")
    groups, schedule = formula(base, steps, ORDERS[base] if name.endswith("+") else None)

    def single(angle, q, multiple=1):
        return [[x, q] for x in synth.synthesize_rz(multiple * angle, precision)]

    def word(axis):
        if axis not in words:
            words[axis] = b._axis_word(axis, synth, precision)
        return words[axis]

    def pair(turns):
        return [x for q, a in turns for x in single(a, q)] if exact else gc.parity_controlled(turns, word, b._inverse_word)

    gates, sharing = [], layout in (n2_task.TRIPLE, n2_task.QUAD)
    if layout == "plain":
        for g, dt in schedule:
            for p, c in (x for layer in b.disjoint_layers(groups[g]) for x in layer):
                gates += b.pauli_gadget(p, 2.0 * c * dt, synth, precision, balanced_tree=True)
    else:
        made = [n2_task.SharedGroup(g, N, layout) if sharing else gc.Group(g, N, pairing=layout == "pair", ancillas=ancillas)
                for g in groups]
        for g, dt in schedule:
            gates += made[g].gates(dt, single, pair, *((extra,) if sharing else ()))
    gates = b.peephole_circuit(N + ancillas, gates)
    return {"submission_id": "pilot", "task_id": "pilot-beh2-10q", "n_qubits": N + ancillas,
            "gates": [["RZ", x[1], x[0][1]] if isinstance(x[0], tuple) else x for x in gates]}


def record(command, name, layout, steps, ancillas, precision, receipt):
    if "error" not in receipt:
        return print(f"{command}: refused: {receipt['reason']}")
    x = receipt["resources"]
    row = {"command": command, "formula": name, "layout": layout, "ancillas": ancillas, "steps": steps, "precision": precision,
           "passed": receipt["passed"], "t_count": x["t_count"], "t_depth": x["t_depth"],
           "error": float(f"{receipt['error']['achieved_error']:.4g}"), "dense_ops": receipt["dense_ops"],
           "gates": x["total_gates"]}
    print(json.dumps(row), flush=True)
    with RESULTS.open("a") as f:
        f.write(json.dumps(row) + "\n")


def tune(name, layout, ancillas="0"):
    """Steps and one shared precision, by tune_suzuki of baselines.py. A layout that only copies parities to its ancillas
    keeps the operator, so it is tuned without them and rebuilt with 1 and 2, as `--layered` does."""
    a = int(ancillas)

    def circuit(task, synth, *, order, grouping, steps, ancillas=None, precision=None, submission_id="pilot"):
        return build(name, layout, steps, ancillas or 0, precision, synth)

    with mock.patch.object(b, "suzuki_circuit", circuit), mock.patch.object(b, "_shared_suzuki_circuit", circuit):
        best = b.tune_suzuki(task(), b.GridSynth(), 2, name, ancillas=a or None)
    if best is None:
        return print("no passing configuration within the caps")
    _, receipt, steps, precision = best
    record(f"tune {name} {layout} {ancillas}", name, layout, steps, a, precision, receipt)
    for more in (1, 2) if layout in ("single", "pair") and not a else ():
        one(name, layout, steps, more, precision)


def one(name, layout, steps, ancillas, precision):
    """One circuit through the verifier."""
    receipt = verify.verify_circuit(build(name, layout, int(steps), int(ancillas), float(precision)), task=task())
    record(f"one {name} {layout} {steps} {ancillas} {precision}", name, layout, int(steps), int(ancillas), float(precision), receipt)


def report():
    """The saved circuits by T-count, the frontier on T-count, T-depth and ancillas marked with *."""
    rows = [json.loads(x) for x in RESULTS.read_text().splitlines()]
    key = lambda r: (r["t_count"], r["t_depth"], r["ancillas"])  # noqa: E731
    for r in sorted(rows, key=key):
        beaten = any(key(o) != key(r) and all(x <= y for x, y in zip(key(o), key(r))) for o in rows)
        print(f"{' ' if beaten else '*'} {r['formula']:8s} {r['layout']:7s} steps {r['steps']} anc {r['ancillas']} T {r['t_count']:6d} "
              f"T-depth {r['t_depth']:6d} error {r['error']:.3e} dense {r['dense_ops']:5d} gates {r['gates']:6d} passed {r['passed']}")


if __name__ == "__main__":
    {"molecule": molecule, "census": census, "times": times, "search": search, "tune": tune, "one": one, "report": report}[sys.argv[1]](*sys.argv[2:])
