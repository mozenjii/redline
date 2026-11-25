"""The Wilson interval on hand-checkable cases; the full table is in test_measurement_contract."""

from typing import cast

import pytest

from redline.stats import wilson


def test_half_of_ten_is_centred_on_a_half() -> None:
    interval = wilson(5, 10)
    assert interval is not None
    assert interval.low == pytest.approx(0.2365931, abs=1e-6)
    assert interval.high == pytest.approx(0.7634069, abs=1e-6)
    assert interval.low + interval.high == pytest.approx(1.0)


def test_the_ends_are_exact_at_zero_and_at_all() -> None:
    none_passed = wilson(0, 7)
    assert none_passed is not None
    assert none_passed.low == 0.0
    assert none_passed.high == pytest.approx(0.3543, abs=1e-4)
    none_failed = wilson(7, 7)
    assert none_failed is not None
    assert none_failed.high == 1.0


def test_no_trials_has_no_interval() -> None:
    assert wilson(0, 0) is None


@pytest.mark.parametrize(("k", "n"), [(-1, 3), (4, 3), (0, -1), (True, 3), (1, 2.0)])
def test_impossible_counts_are_refused(k: object, n: object) -> None:
    with pytest.raises(ValueError, match=r"whole number|need 0"):
        wilson(cast("int", k), cast("int", n))
