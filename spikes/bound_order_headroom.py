"""Whether a higher expansion order would pay on the three bound tasks still capped at 60,000,000 units of work.

Issue #662 asks to raise `max_work` only where a pilot shows that a higher expansion order pays. This spike takes
an entry's own formula from `submissions/` and reruns the bound of `verify/certified.py` with no work cap.

- `orders ID`: the bound at the declared expansion order and every order above it, at the entry's own steps:
  units of work, seconds, and formula bound and certified error as fractions of epsilon. An order is stopped after
  900 s.
- `steps ID ORDER [ORDER ...]`: the fewest steps that still certify at each order given. A step count s is reached
  by scaling every coefficient, placed blocks' included, by s0 / s, which keeps the formula's shape. The words' and
  blocks' error is taken as the entry's own times s / s0. That part is an estimate, since new angles need new
  words.

Units of work do not depend on the machine; seconds do. Not trusted code: nothing in verify/ imports it.
Run from the repository root: python spikes/bound_order_headroom.py orders hubbard-10x5-100q-weight-phasing
"""

import argparse
import pathlib
import signal
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "verify"))
import certified  # noqa: E402
import verify  # noqa: E402

UNCAPPED = 10**12
ORDER_SECONDS = 900


class _Late(Exception):
    pass


def _late(*_):
    raise _Late()


def load(sid):
    """(task, formula) of an entry checked by a bound, after the verifier's structure check."""
    text = (ROOT / "submissions" / sid / "circuit.txt").read_text()
    task = verify.load_task(text.splitlines()[1].split()[1])
    task = task[0] if isinstance(task, tuple) else task
    formula = certified.parse(text, sid)["formula"]
    certified.structure(formula, task)
    return task, formula


def orders(sid):
    task, f = load(sid)
    eps = task["epsilon"]
    print(f"== {sid} ({task['id']}) steps {f.steps} declared order {f.order} max_work {task['max_work']}", flush=True)
    signal.signal(signal.SIGALRM, _late)
    for order in range(f.order, certified.MAX_ORDER + 1):
        f.order = order
        signal.alarm(ORDER_SECONDS)
        start = time.perf_counter()
        try:
            r = certified.certify(f, dict(task, max_work=UNCAPPED))
        except _Late:
            print(f"  order {order}: over {ORDER_SECONDS} s, stopped", flush=True)
            break
        finally:
            signal.alarm(0)
        s = time.perf_counter() - start
        print(f"  order {order}: work {r['work']/1e6:8.2f}M ({r['work']/task['max_work']:5.2f} x cap) {s:7.1f} s"
              f" | formula_bound {r['formula_bound']/eps:.4f} eps | certified {r['certified_error']/eps:.4f} eps",
              flush=True)


def steps(sid, order_list):
    task, f0 = load(sid)
    eps, s0 = task["epsilon"], f0.steps
    r0 = certified.certify(f0, task)  # at the declared order, within the cap
    words0 = r0["word_error"] + r0.get("block_error", 0.0)  # scaled by s / s0 below
    H = certified.hamiltonian(task)
    print(f"== {sid} steps {s0} order {f0.order} word and block error {words0/eps:.4f} eps", flush=True)

    def certified_at(s, order):
        scale = s0 / s
        factors = [{(x, z): c * scale for x, z, c, _ in fac} for fac in f0.factors]
        for B, placed in zip(factors, f0.placements):
            for b, sys_q, _ in placed:
                B.update({k: c * scale for k, c in certified.placed_strings(f0.blocks[b], sys_q)})
        work = certified._Work(UNCAPPED)
        bound = certified.formula_bound(factors, {k: c / s for k, c in H.items()}, order, work,
                                        certified.hamiltonian_error(task, s), certified.patch_windows(task))
        return s * bound + words0 * s / s0, work.done

    for order in order_list:
        start = time.perf_counter()
        c, w = certified_at(s0, order)
        if c > eps:
            print(f"  order {order}: not certified even at {s0} steps ({c/eps:.3f} eps)", flush=True)
            continue
        lo, hi, best = 1, s0, (s0, c, w)
        while lo < hi:
            mid = (lo + hi) // 2
            c, w = certified_at(mid, order)
            if c <= eps:
                hi, best = mid, (mid, c, w)
            else:
                lo = mid + 1
        s, c, w = best
        print(f"  order {order}: fewest steps {s} of {s0} ({1 - s/s0:.0%} fewer) | certified {c/eps:.3f} eps"
              f" | work {w/1e6:.1f}M ({w/task['max_work']:.2f} x cap) | {time.perf_counter()-start:.0f} s", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("orders").add_argument("entry")
    p = sub.add_parser("steps")
    p.add_argument("entry")
    p.add_argument("order", type=int, nargs="+")
    a = ap.parse_args()
    orders(a.entry) if a.command == "orders" else steps(a.entry, a.order)
