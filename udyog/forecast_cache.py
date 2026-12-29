"""Remember forecasts for identical inputs.

Changing only a cash, scenario or loan setting then reuses the fitted models. The Docker build runs
`python -m udyog.forecast_cache` to precompute the bundled samples, which keeps them quick on small
hosts. Results are exactly what forecast_series returns; nothing is approximated.
"""
from collections import OrderedDict
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import pickle
from threading import Lock

import numpy as np

from .config import ROOT
from .forecasting import forecast_series

LIMIT = 256
_memory, _lock, _loaded = OrderedDict(), Lock(), False


def cache_path():
    return Path(os.environ.get("UDYOG_FORECAST_CACHE", str(ROOT / "data" / "sample_forecasts.pkl")))


def _key(dates, values, settings, nonnegative):
    body = json.dumps([[str(d) for d in dates], np.asarray(values, dtype=float).round(6).tolist(),
                       settings, nonnegative], sort_keys=True)
    return hashlib.sha256(body.encode()).hexdigest()


def _load():
    global _loaded
    if _loaded:
        return
    _loaded = True
    path = cache_path()
    if path.is_file():  # written only by our own build step, never from an upload
        try:
            _memory.update(pickle.loads(path.read_bytes()))
        except Exception:
            _memory.clear()  # a stale file from other library versions only costs a recompute


def cached_forecast(dates, values, settings, nonnegative=True):
    key = _key(dates, values, settings, nonnegative)
    with _lock:
        _load()
        if key in _memory:
            _memory.move_to_end(key)
            return deepcopy(_memory[key])
    result = forecast_series(dates, values, settings, nonnegative)
    with _lock:
        _memory[key] = deepcopy(result)
        while len(_memory) > LIMIT:
            _memory.popitem(last=False)
    return result


def warm():
    from . import analysis, samples
    from .config import load_config
    for item in samples.catalogue():
        sample = samples.load(item["id"])
        file = sample["files"]["financials"]
        mapping = analysis.preview(file["filename"], file["content_b64"], load_config())["suggested_mapping"]
        assert analysis.run(file["filename"], file["content_b64"], mapping, sample["options"], load_config())["ok"]
    path = cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pickle.dumps(dict(_memory)))
    print(f"Saved {len(_memory)} forecasts to {path}")


if __name__ == "__main__":
    # Run through the package module so results use the same cache object the API uses.
    from udyog.forecast_cache import warm as run_warm
    run_warm()
