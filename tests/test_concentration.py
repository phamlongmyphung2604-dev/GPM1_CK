import pandas as pd
import pytest

from src.finance.concentration import concentration, portfolio_weights


def test_worked_example_with_cash():
    # 40tr A + 40tr B + 20tr tiền mặt: HHI = 0,5, N_eff = 2, mỗi mã 40% tổng tài sản
    c = concentration(pd.Series({"A": 40e6, "B": 40e6}), cash=20e6)
    assert c.hhi == pytest.approx(0.5)
    assert c.n_eff == pytest.approx(2)
    assert c.w["A"] == pytest.approx(0.4)
    assert c.s["A"] == pytest.approx(0.5)
    assert c.cash_weight == pytest.approx(0.2)


def test_equal_weights_give_one_over_n():
    c = concentration(pd.Series({k: 10.0 for k in "ABCDE"}))
    assert c.hhi == pytest.approx(0.2)
    assert c.n_eff_ratio == pytest.approx(1.0)


def test_top1_top3():
    c = concentration(pd.Series({"A": 50.0, "B": 30.0, "C": 10.0, "D": 10.0}))
    assert c.top1 == pytest.approx(0.5)
    assert c.top3 == pytest.approx(0.9)


def test_sector_concentration_differs_from_stock_concentration():
    vals = pd.Series({k: 20.0 for k in "ABCDE"})
    banks = {k: "Ngân hàng" for k in "ABCDE"}
    mixed = dict(zip("ABCDE", ["Ngân hàng", "Bán lẻ", "Công nghệ", "Dầu khí", "Bất động sản"]))
    cb, cm = concentration(vals, sector_of=banks), concentration(vals, sector_of=mixed)
    assert cb.hhi == pytest.approx(cm.hhi)                 # HHI theo mã giống nhau
    assert cb.sector_hhi == pytest.approx(1.0)              # nhưng 5 mã cùng một ngành
    assert cm.sector_hhi == pytest.approx(0.2)
    assert cb.top_sector == pytest.approx(1.0)


def test_negative_values_rejected():
    with pytest.raises(ValueError):
        portfolio_weights(pd.Series({"A": -1.0, "B": 5.0}))
    with pytest.raises(ValueError):
        portfolio_weights(pd.Series({"A": 1.0}), cash=-5)