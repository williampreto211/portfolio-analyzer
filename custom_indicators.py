"""
Custom indicators system — users define their own technical indicators via YAML.

Drop a .yml file in indicators/ and it's auto-loaded into the Signals page.

YAML schema:
    name: "My Indicator"
    description: "What it does"
    formula: "(close - sma_20) / sma_20 * 100"      # Python expression
    threshold_high: 5                                # signal level high
    threshold_low: -5                                # signal level low
    interpretation_high: "Stretched — possible mean reversion"
    interpretation_low: "Compressed — possible bounce"

Available variables in formula:
    close       — pandas Series of close prices
    high, low, open, volume
    sma_N       — N-period SMA (e.g. sma_20, sma_50)
    rsi_N       — N-period RSI (e.g. rsi_14)
    std_N       — N-period rolling stdev
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parent
INDICATORS_DIR = ROOT / "indicators"


@dataclass
class CustomIndicator:
    name: str
    description: str
    formula: str
    threshold_high: float | None
    threshold_low: float | None
    interpretation_high: str
    interpretation_low: str
    source_file: str


def _load_yaml_files() -> list[dict]:
    """Minimal YAML parser — only supports flat string/number key-value pairs."""
    out = []
    if not INDICATORS_DIR.exists(): return out
    for f in INDICATORS_DIR.glob("*.yml"):
        if f.name.startswith("_"): continue   # skip drafts/examples
        try:
            data = {}
            for line in open(f):
                line = line.strip()
                if not line or line.startswith("#"): continue
                if ":" in line:
                    k, v = line.split(":", 1)
                    k = k.strip()
                    v = v.strip().strip('"').strip("'")
                    # Numeric?
                    try:    data[k] = float(v) if "." in v or v.lstrip("-").isdigit() else v
                    except: data[k] = v
            data["_file"] = f.name
            out.append(data)
        except Exception as e:
            print(f"[custom_indicators] failed to parse {f.name}: {e}")
    return out


def load_indicators() -> list[CustomIndicator]:
    """Load all custom indicators from indicators/ folder."""
    out = []
    for d in _load_yaml_files():
        try:
            out.append(CustomIndicator(
                name=d.get("name", d["_file"]),
                description=d.get("description", ""),
                formula=d.get("formula", ""),
                threshold_high=float(d["threshold_high"]) if "threshold_high" in d else None,
                threshold_low=float(d["threshold_low"]) if "threshold_low" in d else None,
                interpretation_high=d.get("interpretation_high", ""),
                interpretation_low=d.get("interpretation_low", ""),
                source_file=d["_file"],
            ))
        except Exception as e:
            print(f"[custom_indicators] bad spec: {e}")
    return out


def evaluate(indicator: CustomIndicator, ohlcv: pd.DataFrame) -> tuple[float | None, str | None]:
    """Run an indicator formula against a ticker's OHLCV dataframe.
    Returns (value, interpretation_or_none)."""
    if ohlcv.empty: return (None, None)

    # Build evaluation context
    close  = ohlcv["Close"]
    high   = ohlcv["High"]
    low    = ohlcv["Low"]
    open_  = ohlcv["Open"]
    volume = ohlcv.get("Volume", pd.Series([0] * len(ohlcv)))

    ctx = {"close": close, "high": high, "low": low, "open": open_, "volume": volume,
           "pd": pd, "math": math, "abs": abs, "min": min, "max": max}

    # Inject sma_N, rsi_N, std_N for common periods
    import signals as SIG
    for N in (5, 10, 20, 50, 100, 200):
        ctx[f"sma_{N}"] = close.rolling(N).mean()
        ctx[f"std_{N}"] = close.rolling(N).std()
    for N in (7, 14, 21):
        ctx[f"rsi_{N}"] = SIG.rsi(close, N)

    try:
        result = eval(indicator.formula, {"__builtins__": {}}, ctx)
        if isinstance(result, pd.Series):
            val = float(result.iloc[-1]) if not result.empty else None
        else:
            val = float(result)
        if val is None or pd.isna(val): return (None, None)

        interp = None
        if indicator.threshold_high is not None and val >= indicator.threshold_high:
            interp = indicator.interpretation_high
        elif indicator.threshold_low is not None and val <= indicator.threshold_low:
            interp = indicator.interpretation_low
        return (val, interp)
    except Exception as e:
        return (None, f"eval error: {e}")
