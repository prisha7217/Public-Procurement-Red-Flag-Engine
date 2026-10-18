"""
Tests for Issue 9: Ukrainian FOP/IPN privacy masking.

10-digit IPN numbers (sole proprietors) encode date-of-birth and biological sex
in the middle 4 digits and must be redacted before UI display.
8-digit EDRPOU codes (legal entities) must NOT be masked.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.data_loader import mask_ipn, mask_ipn_series
import pandas as pd


def test_ipn_10digit_masked():
    """10-digit IPN numbers must have middle 4 digits replaced with ****."""
    assert mask_ipn("3039013512") == "303****512"
    assert mask_ipn("3153619575") == "315****575"
    assert mask_ipn("2385711758") == "238****758"
    assert mask_ipn("1872919685") == "187****685"
    assert mask_ipn("3052014879") == "305****879"


def test_edrpou_8digit_unchanged():
    """8-digit EDRPOU codes (legal entities) must not be masked."""
    assert mask_ipn("36406334") == "36406334"
    assert mask_ipn("42092130") == "42092130"
    assert mask_ipn("34782644") == "34782644"


def test_pipe_delimited_mixed():
    """Pipe-delimited strings mixing IPN + EDRPOU are handled element-wise."""
    result = mask_ipn("3039013512|36406334")
    assert "303****512" in result, f"IPN not masked: {result}"
    assert "36406334" in result, f"EDRPOU wrongly removed: {result}"


def test_none_passthrough():
    assert mask_ipn(None) is None


def test_nan_passthrough():
    import math
    result = mask_ipn(float("nan"))
    assert result is None or (isinstance(result, float) and math.isnan(result))


def test_series_masking():
    s = pd.Series(["3039013512", "36406334", None, "3052014879"])
    result = mask_ipn_series(s)
    assert result[0] == "303****512"
    assert result[1] == "36406334"   # EDRPOU unchanged
    assert pd.isna(result[2])
    assert result[3] == "305****879"


if __name__ == "__main__":
    test_ipn_10digit_masked()
    test_edrpou_8digit_unchanged()
    test_pipe_delimited_mixed()
    test_none_passthrough()
    test_nan_passthrough()
    test_series_masking()
    print("All IPN masking tests PASSED.")
