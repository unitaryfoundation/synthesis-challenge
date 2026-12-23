"""The shortest Clifford+T word that turns a given axis onto Z, by meeting in the middle.

For a unit vector n, find V with V^dag Z V within eps of n.sigma. Only the axis is
prescribed, which leaves two real parameters instead of the three of a full
rotation, so V needs about 2 log2(1/eps) T gates.

Every V with T-count T splits as V2 V1: V1 is one of the 3 * 2^(j-1) products of j
syllables in the Matsumoto-Amano normal form (arXiv:0806.3834), and V2 has T - j T
gates. The points V2^dag Z V2 are tabulated once, and V1 turns n to meet them.
The result depends on n and eps alone: fewest T gates, then the closest axis,
then the first word in alphabetical order among equally close ones.
"""

import math

import numpy as np
from scipy.spatial import cKDTree

MAX_TABLE_T = 15  # T gates of V2, whose table has under 10^6 points
MAX_T = 38
TIE = 1e-11

_R2 = math.sqrt(0.5)
MATRIX = {"H": np.array([[1, 1], [1, -1]]) * _R2 + 0j, "S": np.diag([1, 1j]), "Sdg": np.diag([1, -1j]),
          "X": np.array([[0, 1], [1, 0]]) + 0j, "Y": np.array([[0, -1j], [1j, 0]]), "Z": np.diag([1, -1]) + 0j,
          "T": np.diag([1, np.exp(0.25j * math.pi)]), "Tdg": np.diag([1, np.exp(-0.25j * math.pi)])}


def word_matrix(word):
    U = np.eye(2, dtype=complex)
    for g in word:  # time order
        U = MATRIX[g] @ U
    return U


def _rotation(word):
    """The SO(3) matrix R of a word U: U (v.sigma) U^dag = (R v).sigma."""
    U, P = word_matrix(word), [MATRIX[g] for g in "XYZ"]
    return np.array([[np.trace(a @ U @ b @ U.conj().T).real / 2 for b in P] for a in P])


def _cliffords():
    found, todo = {}, [()]
    for w in todo:  # grows while it is read
        key = tuple(np.round(_rotation(w)).astype(int).ravel())
        if key not in found:
            found[key] = w
            todo += [(*w, g) for g in ("H", "S", "X", "Z", "Sdg")]
    return list(found.values())


class AxisWords:
    FIRST = [("T",), ("H", "T"), ("S", "H", "T")]
    NEXT = FIRST[1:]

    def __init__(self):
        self.cliffords = _cliffords()
        self._rc = np.array([_rotation(w) for w in self.cliffords])
        self._first = [_rotation(w) for w in self.FIRST]
        self._next = [_rotation(w) for w in self.NEXT]
        self._tables = []

    def _table(self, k):
        """Points V2^dag Z V2 with k T gates, the point and Clifford each came from, and a search tree."""
        while len(self._tables) <= k:
            if self._tables:
                # S and X map a table to itself and pass through T, so one point in eight is enough.
                x, y, z = self._tables[-1][0].T
                rows = np.flatnonzero((x >= np.abs(y) - 1e-9) & (z >= -1e-9))
                prev = self._tables[-1][0][rows] @ _rotation(("T",))
            else:
                rows, prev = np.zeros(1, int), np.array([[0.0, 0.0, 1.0]])
            pts = np.einsum("pi,cij->pcj", prev, self._rc).reshape(-1, 3)
            _, i = np.unique(np.round(pts, 9) + 0.0, axis=0, return_index=True)
            if len(self._tables) >= 2:  # two T gates can merge into S, which leads back to a point with two fewer
                i = i[self._tables[-2][3].query(pts[i], distance_upper_bound=1e-8)[0] > 1e-8]
            self._tables.append((pts[i], rows[i // 24], i % 24, cKDTree(pts[i])))
        return self._tables[k]

    def _word(self, j, a, k, i):
        """V1 (j syllables, index a) followed by V2 (k T gates, table row i), in time order."""
        v1 = ()
        for m in range(j, 1, -1):
            s, a = divmod(a, 3 * 2 ** (m - 2))
            v1 = self.NEXT[s] + v1
        if j:
            v1 = self.FIRST[a] + v1
        v2 = ()
        for m in range(k, -1, -1):
            _, back, c, _ = self._tables[m]
            v2 += self.cliffords[c[i]] + (("T",) if m else ())
            i = back[i]
        return v1 + v2

    def synthesize(self, axis, eps):
        n = np.asarray(axis, float)
        turned = n[None]  # n as seen after each V1
        j = 0
        for t in range(MAX_T + 1):
            k = min(t // 2, MAX_TABLE_T)
            while j < t - k:
                j += 1
                turned = np.concatenate([turned @ R.T for R in (self._first if j == 1 else self._next)])
            pts, _, _, tree = self._table(k)
            dist, _ = tree.query(turned, distance_upper_bound=eps)
            best = dist.min()
            if best <= eps:
                rows = np.flatnonzero(dist <= best + TIE)
                hits = tree.query_ball_point(turned[rows], best + TIE)
                return min(self._word(j, int(a), k, i) for a, found in zip(rows, hits) for i in found)
        raise ValueError(f"no word of at most {MAX_T} T gates within {eps:.1e} of the axis")
