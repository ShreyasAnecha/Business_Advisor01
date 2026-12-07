from copy import deepcopy

import numpy as np
import pandas as pd
import pytest

from udyog.config import load_config


@pytest.fixture
def config():
    return deepcopy(load_config())


@pytest.fixture
def financials():
    # Deterministic synthetic fixture, used only in automated tests.
    t = np.arange(42)
    return pd.DataFrame({"date": pd.date_range("2022-01-01", periods=len(t), freq="MS"),
        "revenue": 100000 + 2000 * t + np.sin(t * np.pi / 6) * 5000,
        "expenses": 70000 + 1200 * t + np.cos(t * np.pi / 6) * 2000,
        "cash_received": 97000 + 1900 * t + np.sin(t * np.pi / 6) * 4000,
        "cash_paid": 72000 + 1100 * t + np.cos(t * np.pi / 6) * 1500})
