"""그래프용 링버퍼: 시간 구간 조회 (버퍼가 한 바퀴 돈 뒤 포함)."""

import numpy as np
import pytest

from encos.motor import History


def fill(h: History, n: int, dt: float = 0.01):
    ncol = len(History.COLS)
    for k in range(n):
        h.append((k * dt,) + (float(k),) * (ncol - 1))


@pytest.mark.parametrize("n", [0, 5, 100, 137, 250])
def test_get_range_matches_reference(n):
    h = History(capacity=100)
    fill(h, n)
    kept = list(range(max(0, n - 100), n))  # 버퍼에 남은 행 번호
    assert len(h) == len(kept)
    if not kept:
        assert h.last_t() is None and h.first_t() is None
        assert h.get_range().shape == (0, len(History.COLS))
        return
    assert h.first_t() == pytest.approx(kept[0] * 0.01)
    assert h.last_t() == pytest.approx(kept[-1] * 0.01)
    allrows = h.get_range()
    assert list(allrows[:, 1].astype(int)) == kept
    assert np.all(np.diff(allrows[:, 0]) > 0)
    for t0, t1 in [(None, None), (0.3, 0.6), (kept[0] * 0.01 - 1, kept[0] * 0.01 + 0.055), (1.0, 1.2), (5.0, 6.0)]:
        got = h.get_range(t0, t1)
        exp = [k for k in kept if (t0 is None or k * 0.01 >= t0 - 1e-12) and (t1 is None or k * 0.01 <= t1 + 1e-12)]
        assert list(got[:, 1].astype(int)) == exp, (t0, t1)


def test_get_recent_seconds():
    h = History(capacity=1000)
    fill(h, 500)  # 0 ~ 4.99 s
    d = h.get(1.0)
    assert d[0, 0] == pytest.approx(3.99) and d[-1, 0] == pytest.approx(4.99)
    h.clear()
    assert len(h.get(1.0)) == 0 and h.last_t() is None
