"""Six steps of a fourth-order palindromic splitting whose weights are fitted to the task's own commutator bound."""

TASK = "lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3"
PRECISION = 1.033288e-08
STEPS = 6
# Shares of the step taken by the first six passes over the groups, forwards and backwards in turn. The other six mirror them.
HALF = [0.08550275722249391, 0.1284876977657264, 0.20929199673177978, -0.360728396980548,
        0.3223717140561214, 0.11507423120442645]


def build(task, b, synth):
    groups = b.certified_groups(task, "even-odd", 2)  # even bonds, field, odd bonds
    schedule = []
    for i, share in enumerate(HALF + HALF[::-1]):
        for k in range(3) if i % 2 == 0 else reversed(range(3)):
            if schedule and schedule[-1][0] == k:  # neighbouring passes meet at the same group
                schedule[-1][1] += share
            else:
                schedule.append([k, share])
    dt, factors = task["t"] / STEPS, []
    for k, share in schedule:
        angles = [c * share * dt for _, c in groups[k]]
        words = ["".join(b.verify.GATE_LETTER[g] for g in synth.synthesize_rz(2.0 * a, PRECISION)) for a in angles]
        factors.append([(*b._mask(p), a, w) for (p, _), a, w in zip(groups[k], angles, words)])
    return b.certified.Formula(STEPS, b.CERTIFIED_EXPANSION, factors)
