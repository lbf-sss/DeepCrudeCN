# 价差套利：实时抓取 SC + Brent(OIL) + USD/CNY，失败时回落到本地快照
from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
WORKSPACE_ROOT = PROJECT_ROOT.parent
CACHE_DIR = PROJECT_ROOT / "backend" / "cache"
SPREAD_CACHE_PATH = CACHE_DIR / "spread_data_latest.csv"
SPREAD_META_PATH = CACHE_DIR / "spread_data_meta.json"
SPREAD_CACHE_TTL_SECONDS = 20 * 60
SPREAD_REFRESH_LOCK = threading.Lock()


def _ensure_cache_dir() -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)


def _save_cache(df: pd.DataFrame, source: str) -> None:
    _ensure_cache_dir()
    out = df.copy()
    out["date"] = pd.to_datetime(out["date"]).dt.strftime("%Y-%m-%d")
    out.to_csv(SPREAD_CACHE_PATH, index=False)
    SPREAD_META_PATH.write_text(
        json.dumps(
            {
                "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "source": source,
                "rows": int(len(out)),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def _load_cache_if_fresh(max_age_seconds: int = SPREAD_CACHE_TTL_SECONDS) -> pd.DataFrame | None:
    if not SPREAD_CACHE_PATH.exists():
        return None
    age = datetime.now().timestamp() - SPREAD_CACHE_PATH.stat().st_mtime
    if age > max_age_seconds:
        return None
    try:
        df = pd.read_csv(SPREAD_CACHE_PATH)
        return _normalize_columns(df)
    except Exception:
        return None


def _load_snapshot_df() -> pd.DataFrame | None:
    candidates = [
        PROJECT_ROOT / "research" / "inventory_market" / "financial_data_advanced.csv",
        PROJECT_ROOT / "油罐，金融数据" / "financial_data_advanced.csv",
        WORKSPACE_ROOT / "oiltank" / "financial_data_advanced.csv",
        WORKSPACE_ROOT / "huaqibei" / "oiltank" / "financial_data_advanced.csv",
    ]
    for path in candidates:
        if not path.exists():
            continue
        try:
            df = pd.read_csv(path)
            df = _normalize_columns(df)
            if df is not None and not df.empty:
                return df
        except Exception:
            continue
    return None


def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()

    out = df.copy()
    if "date" not in out.columns:
        if "日期" in out.columns:
            out["date"] = out["日期"]
        else:
            return pd.DataFrame()
    out["date"] = pd.to_datetime(out["date"], errors="coerce")
    out = out.dropna(subset=["date"]).sort_values("date")

    if "Spread_Z_Score" not in out.columns and "z_score" in out.columns:
        out["Spread_Z_Score"] = out["z_score"]
    if "Spread_Z_Score" not in out.columns:
        return pd.DataFrame()

    out["Spread_Z_Score"] = pd.to_numeric(out["Spread_Z_Score"], errors="coerce")
    if "SC_Brent_Spread" in out.columns:
        out["SC_Brent_Spread"] = pd.to_numeric(out["SC_Brent_Spread"], errors="coerce")
    else:
        out["SC_Brent_Spread"] = 0.0

    out = out.dropna(subset=["Spread_Z_Score"])
    return out


def _fetch_live_market_df() -> pd.DataFrame | None:
    try:
        import akshare as ak
    except Exception:
        return None

    try:
        # SC 主力合约
        sc = ak.futures_main_sina(symbol="sc0")
        sc = sc[["日期", "收盘价", "持仓量"]].rename(
            columns={"日期": "date", "收盘价": "Price_SC", "持仓量": "Open_Interest"}
        )
        sc["date"] = pd.to_datetime(sc["date"], errors="coerce")
        sc["Price_SC"] = pd.to_numeric(sc["Price_SC"], errors="coerce")
        sc["Open_Interest"] = pd.to_numeric(sc["Open_Interest"], errors="coerce")
        sc = sc.dropna(subset=["date", "Price_SC"]).sort_values("date")
        if sc.empty:
            return None

        # Brent 采用 OIL 历史序列（与既有脚本兼容）
        brent = ak.futures_foreign_hist(symbol="OIL")
        brent = brent[["date", "close"]].rename(columns={"close": "Price_Brent"})
        brent["date"] = pd.to_datetime(brent["date"], errors="coerce")
        brent["Price_Brent"] = pd.to_numeric(brent["Price_Brent"], errors="coerce")
        brent = brent.dropna(subset=["date", "Price_Brent"]).sort_values("date")
        if brent.empty:
            return None

        # 汇率
        end_date = datetime.now().strftime("%Y%m%d")
        start_date = (datetime.now() - timedelta(days=3650)).strftime("%Y%m%d")
        fx = ak.currency_boc_sina(symbol="美元", start_date=start_date, end_date=end_date)
        fx["date"] = pd.to_datetime(fx["日期"], errors="coerce")
        fx["USD_CNY"] = pd.to_numeric(fx["中行汇买价"], errors="coerce") / 100.0
        fx = fx[["date", "USD_CNY"]].dropna(subset=["date"]).sort_values("date")
        if fx.empty:
            return None

        df = pd.merge(sc, brent, on="date", how="inner")
        if df.empty:
            return None

        df = pd.merge(df, fx, on="date", how="left")
        df["USD_CNY"] = df["USD_CNY"].ffill().bfill()
        df = df.dropna(subset=["USD_CNY"])

        df["SC_Brent_Spread"] = df["Price_SC"] - (df["Price_Brent"] * df["USD_CNY"])
        rolling_mean = df["SC_Brent_Spread"].rolling(60).mean()
        rolling_std = df["SC_Brent_Spread"].rolling(60).std()
        df["Spread_Z_Score"] = (df["SC_Brent_Spread"] - rolling_mean) / rolling_std
        df = df.dropna(subset=["Spread_Z_Score"]).sort_values("date")

        if df.empty:
            return None

        _save_cache(df, source="akshare_live")
        return df
    except Exception:
        return None


def _build_signal_payload(df: pd.DataFrame, long_threshold: float, short_threshold: float) -> dict:
    df = df.tail(120).copy()
    dates = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d").tolist()
    z_scores = pd.to_numeric(df["Spread_Z_Score"], errors="coerce").fillna(0.0).tolist()
    current_z = float(z_scores[-1]) if z_scores else 0.0
    current_spread = float(pd.to_numeric(df["SC_Brent_Spread"], errors="coerce").fillna(0.0).iloc[-1]) if len(df) else 0.0

    historical_signals = []
    for i, z in enumerate(z_scores):
        d = dates[i] if i < len(dates) else ""
        if z <= long_threshold:
            historical_signals.append({"date": d, "signal": "做多", "color": "#10b981", "z_score": round(z, 2)})
        elif z >= short_threshold:
            historical_signals.append({"date": d, "signal": "做空", "color": "#ef4444", "z_score": round(z, 2)})

    if current_z <= long_threshold:
        current_signal = {"type": "做多", "color": "#10b981", "message": f"价差 Z-Score ({current_z:.2f}) 低于阈值 {long_threshold}，考虑做多 SC/空 Brent"}
    elif current_z >= short_threshold:
        current_signal = {"type": "做空", "color": "#ef4444", "message": f"价差 Z-Score ({current_z:.2f}) 超过阈值 {short_threshold}，考虑做空 SC/多 Brent"}
    else:
        current_signal = {"type": "观望", "color": "#f59e0b", "message": f"Z-Score ({current_z:.2f}) 在阈值 ±2 内，建议观望"}

    return {
        "dates": dates,
        "z_score": [round(x, 4) for x in z_scores],
        "current_spread": round(current_spread, 4),
        "current_z_score": round(current_z, 4),
        "deviation": round(abs(current_z) * 50, 1),
        "current_signal": current_signal,
        "historical_signals": historical_signals[-20:],
    }


def get_spread_and_signals(long_threshold: float = -2.0, short_threshold: float = 2.0) -> dict:
    """
    优先级：
    1) 20分钟内缓存
    2) 在线实时抓取（akshare）
    3) 本地快照（financial_data_advanced.csv）
    4) 兜底静态曲线（非随机，避免每次刷新漂移）
    """
    df = _load_cache_if_fresh()
    if df is None or df.empty:
        with SPREAD_REFRESH_LOCK:
            # double-check，避免并发请求重复抓取
            df = _load_cache_if_fresh()
            if df is None or df.empty:
                df = _fetch_live_market_df()
    if df is None or df.empty:
        df = _load_snapshot_df()

    if df is not None and not df.empty and "Spread_Z_Score" in df.columns:
        return _build_signal_payload(df, long_threshold, short_threshold)
    return _static_fallback(long_threshold, short_threshold)


def _static_fallback(long_threshold: float, short_threshold: float) -> dict:
    # 固定序列，确保在极端情况下接口仍可用且前端可渲染
    base = datetime.now() - timedelta(days=59)
    dates = [(base + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(60)]
    z_scores = [round(0.8 * (i / 59.0) - 0.4, 4) for i in range(60)]
    current_z = z_scores[-1]
    if current_z <= long_threshold:
        current_signal = {"type": "做多", "color": "#10b981", "message": f"价差 Z-Score 低于阈值 {long_threshold}，考虑做多"}
    elif current_z >= short_threshold:
        current_signal = {"type": "做空", "color": "#ef4444", "message": f"价差 Z-Score 超过阈值 {short_threshold}，考虑做空"}
    else:
        current_signal = {"type": "观望", "color": "#f59e0b", "message": "Z-Score 在阈值内，建议观望"}
    return {
        "dates": dates,
        "z_score": z_scores,
        "current_spread": 0.0,
        "current_z_score": round(current_z, 4),
        "deviation": round(abs(current_z) * 50, 1),
        "current_signal": current_signal,
        "historical_signals": [],
    }
