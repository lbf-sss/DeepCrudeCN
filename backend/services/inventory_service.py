from __future__ import annotations

import json
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
WORKSPACE_ROOT = PROJECT_ROOT.parent
CACHE_DIR = PROJECT_ROOT / "backend" / "cache"
INVENTORY_CACHE_PATH = CACHE_DIR / "inventory_live_data.csv"
INVENTORY_META_PATH = CACHE_DIR / "inventory_live_meta.json"
INVENTORY_CACHE_TTL_SECONDS = 6 * 60 * 60
INVENTORY_REFRESH_LOCK = threading.Lock()


def _ensure_cache_dir() -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)


def _normalize_inventory_df(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()

    out = df.copy()

    if "date" not in out.columns:
        if "日期" in out.columns:
            out["date"] = out["日期"]
        else:
            return pd.DataFrame()

    if "inventory_raw" not in out.columns:
        if "库存" in out.columns:
            out["inventory_raw"] = out["库存"]
        elif "raw_inventory" in out.columns:
            out["inventory_raw"] = out["raw_inventory"]
        else:
            out["inventory_raw"] = pd.NA

    out["date"] = pd.to_datetime(out["date"], errors="coerce")
    out["inventory_raw"] = pd.to_numeric(out["inventory_raw"], errors="coerce")
    out = out.dropna(subset=["date"]).sort_values("date").drop_duplicates(subset=["date"], keep="last")

    if out.empty:
        return pd.DataFrame()

    if "inventory_index" in out.columns:
        out["inventory_index"] = pd.to_numeric(out["inventory_index"], errors="coerce")
    if "inventory_smooth" in out.columns:
        out["inventory_smooth"] = pd.to_numeric(out["inventory_smooth"], errors="coerce")

    # 若缺失 index，则对库存绝对量做 min-max 归一化到 0-100
    if "inventory_index" not in out.columns or out["inventory_index"].isna().all():
        valid_raw = out["inventory_raw"].dropna()
        if len(valid_raw) >= 2 and float(valid_raw.max()) > float(valid_raw.min()):
            out["inventory_index"] = (out["inventory_raw"] - valid_raw.min()) / (valid_raw.max() - valid_raw.min()) * 100.0
        else:
            out["inventory_index"] = 50.0

    if "inventory_smooth" not in out.columns or out["inventory_smooth"].isna().all():
        out["inventory_smooth"] = (
            pd.to_numeric(out["inventory_index"], errors="coerce")
            .ffill()
            .fillna(50.0)
            .rolling(window=4, min_periods=1)
            .mean()
        )

    out["inventory_index"] = pd.to_numeric(out["inventory_index"], errors="coerce").ffill().fillna(50.0)
    out["inventory_smooth"] = pd.to_numeric(out["inventory_smooth"], errors="coerce").ffill().fillna(out["inventory_index"])

    return out[["date", "inventory_raw", "inventory_index", "inventory_smooth"]].reset_index(drop=True)


def _meta_from_df(source: str, df: pd.DataFrame, stale: bool = False) -> dict[str, Any]:
    latest_date = ""
    if df is not None and not df.empty:
        try:
            latest_date = pd.to_datetime(df["date"]).max().strftime("%Y-%m-%d")
        except Exception:
            latest_date = ""
    return {
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "source": source,
        "rows": int(0 if df is None else len(df)),
        "latest_date": latest_date,
        "stale": stale,
    }


def _save_cache(df: pd.DataFrame, source: str) -> None:
    _ensure_cache_dir()
    out = _normalize_inventory_df(df)
    if out.empty:
        return
    out_write = out.copy()
    out_write["date"] = pd.to_datetime(out_write["date"]).dt.strftime("%Y-%m-%d")
    out_write.to_csv(INVENTORY_CACHE_PATH, index=False)
    INVENTORY_META_PATH.write_text(
        json.dumps(_meta_from_df(source, out, stale=False), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _read_meta() -> dict[str, Any]:
    if not INVENTORY_META_PATH.exists():
        return {}
    try:
        return json.loads(INVENTORY_META_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _load_cache(max_age_seconds: int | None) -> pd.DataFrame | None:
    if not INVENTORY_CACHE_PATH.exists():
        return None
    if max_age_seconds is not None:
        age = datetime.now().timestamp() - INVENTORY_CACHE_PATH.stat().st_mtime
        if age > max_age_seconds:
            return None
    try:
        df = pd.read_csv(INVENTORY_CACHE_PATH)
        out = _normalize_inventory_df(df)
        return out if not out.empty else None
    except Exception:
        return None


def _fetch_live_inventory_df() -> pd.DataFrame | None:
    try:
        import akshare as ak
    except Exception:
        return None

    symbols = ["原油", "燃料油"]
    for symbol in symbols:
        try:
            raw_df = ak.futures_inventory_99(symbol=symbol)
        except Exception:
            continue
        out = _normalize_inventory_df(raw_df)
        if not out.empty:
            return out
    return None


def _load_snapshot_df() -> pd.DataFrame | None:
    candidates = [
        PROJECT_ROOT / "research" / "inventory_market" / "inventory_results_combined.csv",
        PROJECT_ROOT / "research" / "price_forecast" / "data" / "inventory_results_combined.csv",
        PROJECT_ROOT / "油罐，金融数据" / "inventory_results_combined.csv",
        PROJECT_ROOT / "价格预测" / "data" / "inventory_results_combined.csv",
        WORKSPACE_ROOT / "oiltank" / "inventory_results_combined.csv",
        WORKSPACE_ROOT / "huaqibei" / "oiltank" / "inventory_results_combined.csv",
    ]
    for path in candidates:
        if not path.exists():
            continue
        try:
            df = pd.read_csv(path)
        except Exception:
            continue
        out = _normalize_inventory_df(df)
        if not out.empty:
            return out
    return None


def _static_fallback_df() -> pd.DataFrame:
    base = datetime.now() - timedelta(days=119)
    dates = [base + timedelta(days=i) for i in range(120)]
    values = [50.0 + 8.0 * ((i % 30) / 30.0 - 0.5) for i in range(120)]
    out = pd.DataFrame(
        {
            "date": dates,
            "inventory_raw": [pd.NA] * 120,
            "inventory_index": values,
            "inventory_smooth": pd.Series(values).rolling(window=5, min_periods=1).mean(),
        }
    )
    return _normalize_inventory_df(out)


def get_inventory_dataset(force_refresh: bool = False) -> tuple[pd.DataFrame, dict[str, Any]]:
    """
    优先级:
    1) 6小时内缓存
    2) 在线实时抓取 (akshare.futures_inventory_99)
    3) 过期缓存
    4) 本地快照 inventory_results_combined.csv
    5) 兜底静态序列
    """
    if not force_refresh:
        fresh_cache = _load_cache(max_age_seconds=INVENTORY_CACHE_TTL_SECONDS)
        if fresh_cache is not None and not fresh_cache.empty:
            meta = _read_meta() or _meta_from_df("cache", fresh_cache, stale=False)
            meta["stale"] = False
            return fresh_cache, meta

    with INVENTORY_REFRESH_LOCK:
        if not force_refresh:
            fresh_cache = _load_cache(max_age_seconds=INVENTORY_CACHE_TTL_SECONDS)
            if fresh_cache is not None and not fresh_cache.empty:
                meta = _read_meta() or _meta_from_df("cache", fresh_cache, stale=False)
                meta["stale"] = False
                return fresh_cache, meta

        live_df = _fetch_live_inventory_df()
        if live_df is not None and not live_df.empty:
            _save_cache(live_df, source="akshare_futures_inventory_99")
            return live_df, _read_meta()

    stale_cache = _load_cache(max_age_seconds=None)
    if stale_cache is not None and not stale_cache.empty:
        meta = _read_meta() or _meta_from_df("cache_stale", stale_cache, stale=True)
        meta["stale"] = True
        return stale_cache, meta

    snapshot = _load_snapshot_df()
    if snapshot is not None and not snapshot.empty:
        meta = _meta_from_df(source="snapshot_inventory_csv", df=snapshot, stale=True)
        return snapshot, meta

    static_df = _static_fallback_df()
    return static_df, _meta_from_df(source="static_fallback", df=static_df, stale=True)
