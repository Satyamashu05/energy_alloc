"""Small vectorised sparse LP builder on top of HiGHS."""
import highspy
import numpy as np


class LP:
    def __init__(self):
        self.n = self.m = 0
        self._lb, self._ub, self._cost = [], [], []
        self._r, self._c, self._v, self._lo, self._hi = [], [], [], [], []

    def var(self, shape, lb=0.0, ub=np.inf, cost=0.0):
        size = int(np.prod(shape))
        idx = np.arange(self.n, self.n + size).reshape(shape)
        self.n += size
        for store, val in ((self._lb, lb), (self._ub, ub), (self._cost, cost)):
            full = np.empty(shape)
            full[...] = val
            store.append(full.ravel())
        return idx

    def row(self, lo, hi, *terms, shape=None):
        """One constraint per element. Each term is (variable indices, coefficient)."""
        shape = shape or np.broadcast(*[i for i, _ in terms]).shape
        size = int(np.prod(shape))
        rows = np.arange(self.m, self.m + size).reshape(shape)
        self.m += size
        for idx, coef in terms:
            for store, val in ((self._r, rows), (self._c, idx), (self._v, coef)):
                full = np.empty(shape, float if store is self._v else np.int64)
                full[...] = val
                store.append(full.ravel())
        for store, val in ((self._lo, lo), (self._hi, hi)):
            full = np.empty(shape)
            full[...] = val
            store.append(full.ravel())
        return rows

    def entries(self, rows, cols, vals):
        """Add coefficients to existing rows."""
        r, c, v = np.broadcast_arrays(rows, cols, vals)
        keep = v.ravel() != 0
        self._r.append(r.ravel()[keep].astype(np.int64))
        self._c.append(c.ravel()[keep].astype(np.int64))
        self._v.append(v.ravel()[keep].astype(float))

    def solve(self, solver=None):
        r, c, v = np.concatenate(self._r), np.concatenate(self._c), np.concatenate(self._v)
        order = np.lexsort((r, c))
        r, c, v = r[order], c[order], v[order]
        first = np.ones(len(r), bool)
        first[1:] = (r[1:] != r[:-1]) | (c[1:] != c[:-1])
        if not first.all():  # merge repeated coefficients
            v = np.add.reduceat(v, np.flatnonzero(first))
            r, c = r[first], c[first]
        lp = highspy.HighsLp()
        lp.num_col_, lp.num_row_ = self.n, self.m
        lp.col_cost_ = np.concatenate(self._cost)
        lp.col_lower_ = np.concatenate(self._lb)
        lp.col_upper_ = np.concatenate(self._ub)
        lp.row_lower_ = np.concatenate(self._lo)
        lp.row_upper_ = np.concatenate(self._hi)
        lp.a_matrix_.format_ = highspy.MatrixFormat.kColwise
        lp.a_matrix_.start_ = np.searchsorted(c, np.arange(self.n + 1)).astype(np.int32)
        lp.a_matrix_.index_ = r.astype(np.int32)
        lp.a_matrix_.value_ = v
        h = solver or new_solver()
        h.passModel(lp)
        h.run()
        status = h.getModelStatus()
        if status != highspy.HighsModelStatus.kOptimal:
            raise RuntimeError(f"LP not optimal: {h.modelStatusToString(status)}")
        return np.array(h.getSolution().col_value), h.getInfo().objective_function_value


def new_solver():
    h = highspy.Highs()
    h.setOptionValue("output_flag", False)
    h.setOptionValue("threads", 1)
    return h
