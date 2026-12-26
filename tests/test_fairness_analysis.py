"""The fast bootstrap of analyse_fairness.py equals the one every earlier result used."""
import random

import pytest

from scripts import analyse_excess
from scripts.analyse_fairness import interval


@pytest.mark.parametrize("stat", ("mean", "median"))
@pytest.mark.parametrize("n", (2, 7, 60))
def test_same_interval_as_before(stat, n):
    rng = random.Random(n)
    diffs = [((f"c{i:03d}", cal), rng.randrange(-6, 5) + 0.25 * cal) for i in range(n) for cal in (0, 1)][: 2 * n - 1]
    group = {k: f"g{int(k[0][1:]) // 3}" for k, _ in diffs}
    if len(set(group.values())) < 2:
        group = {k: k[0] for k, _ in diffs}
    old = analyse_excess.interval(diffs, group, analyse_excess.mean if stat == "mean" else None)
    assert interval(diffs, group, stat) == pytest.approx(old, abs=1e-12)
