# DeepCrudeCN - 后端 API（FastAPI）
# 对接：全域库存、价差套利、风险推演沙盘、本土舆情
import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# 项目根目录
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PROJECT_ROOT = Path(ROOT)
WORKSPACE_ROOT = PROJECT_ROOT.parent

app = FastAPI(title="DeepCrudeCN API", version="1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------- 1. 全域库存监控 ----------
# 舟山、山东等地油库坐标与模拟/真实库存
DEPOTS = [
    {"name": "舟山油库", "lat": 30.036, "lng": 122.106, "capacity": 100.0, "region": "舟山"},
    {"name": "舟山二期", "lat": 29.98, "lng": 122.15, "capacity": 80.0, "region": "舟山"},
    {"name": "青岛油库", "lat": 36.07, "lng": 120.33, "capacity": 120.0, "region": "山东"},
    {"name": "日照油库", "lat": 35.42, "lng": 119.53, "capacity": 90.0, "region": "山东"},
    {"name": "烟台油库", "lat": 37.47, "lng": 121.45, "capacity": 60.0, "region": "山东"},
]

try:
    from backend.services.inventory_service import get_inventory_dataset
except ImportError:
    from services.inventory_service import get_inventory_dataset


def _load_inventory_dataset(force_refresh: bool = False):
    try:
        df, meta = get_inventory_dataset(force_refresh=force_refresh)
        return df, meta
    except Exception:
        return None, {
            "source": "inventory_service_error",
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "latest_date": "",
            "rows": 0,
            "stale": True,
        }


def _load_inventory_df(force_refresh: bool = False):
    df, _ = _load_inventory_dataset(force_refresh=force_refresh)
    return df


def _inventory_overview(force_refresh: bool = False):
    """从实时库存链路生成库存概览，失败时才降级到模拟值"""
    depots_data = []
    df, inv_meta = _load_inventory_dataset(force_refresh=force_refresh)

    if df is not None and not df.empty:
        try:
            latest = df.iloc[-1]
            prev = df.iloc[-2] if len(df) >= 2 else latest
            util_base = float(latest.get("inventory_smooth", latest.get("inventory_index", 70.0)))
            prev_base = float(prev.get("inventory_smooth", prev.get("inventory_index", util_base)))
            change_base = util_base - prev_base

            # 用稳定偏移把总体指数映射到多个油库点位，避免所有点位完全相同
            offsets = {
                "舟山油库": 2.0,
                "舟山二期": -1.5,
                "青岛油库": 1.0,
                "日照油库": -0.8,
                "烟台油库": 0.3,
            }
            for d in DEPOTS:
                util = max(15.0, min(98.0, util_base + offsets.get(d["name"], 0.0)))
                inv = d["capacity"] * util / 100.0
                depot_change = round(change_base + offsets.get(d["name"], 0.0) * 0.1, 2)
                depots_data.append({
                    **d,
                    "inventory": round(inv, 1),
                    "utilization": round(util, 1),
                    "status": "累库" if depot_change >= 0 else "去库",
                    "change_rate": depot_change,
                    "color": "#10b981" if depot_change >= 0 else "#f59e0b",
                })
        except Exception:
            depots_data = []

    if not depots_data:
        for d in DEPOTS:
            util = 70 + (hash(d["name"]) % 25)
            inv = d["capacity"] * util / 100
            depots_data.append({
                **d,
                "inventory": round(inv, 1),
                "utilization": round(util, 1),
                "status": "累库" if util > 72 else "去库",
                "change_rate": round(1.5 - (hash(d["name"]) % 30) / 10, 1),
                "color": "#10b981" if util > 72 else "#f59e0b",
            })
    total_inv = sum(x["inventory"] for x in depots_data)
    total_cap = sum(x["capacity"] for x in depots_data)
    return {
        "total_inventory": round(total_inv, 1),
        "total_capacity": round(total_cap, 1),
        "utilization_rate": round(total_inv / total_cap * 100, 1),
        "depots": depots_data,
        "meta": inv_meta,
    }

@app.get("/inventory/overview")
def inventory_overview(force_refresh: bool = Query(False, description="是否强制刷新实时库存缓存")):
    return {"status": "success", "data": _inventory_overview(force_refresh=force_refresh)}

@app.get("/inventory/history")
def inventory_history(
    depot_name: str = Query(..., description="油库名称"),
    force_refresh: bool = Query(False, description="是否强制刷新实时库存缓存"),
):
    df, inv_meta = _load_inventory_dataset(force_refresh=force_refresh)
    if df is not None and not df.empty:
        try:
            import pandas as pd
            df = df.tail(120).copy()
            series = pd.to_numeric(
                df["inventory_smooth"] if "inventory_smooth" in df.columns else df.get("inventory_index", 70),
                errors="coerce",
            ).ffill().fillna(70.0)

            # 给不同油库叠加固定偏移，保持相对走势一致
            depot_offset = {
                "舟山油库": 2.0,
                "舟山二期": -1.5,
                "青岛油库": 1.0,
                "日照油库": -0.8,
                "烟台油库": 0.3,
            }.get(depot_name, 0.0)

            inv = (series + depot_offset).clip(lower=0, upper=100).tolist()
            dates = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d").tolist()
            return {
                "status": "success",
                "data": {"dates": dates, "inventory": [round(x, 2) for x in inv]},
                "meta": inv_meta,
            }
        except Exception:
            pass

    base = datetime.now() - timedelta(days=90)
    dates = [(base + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(90)]
    inv = [65 + (i % 20) for i in range(90)]
    return {"status": "success", "data": {"dates": dates, "inventory": inv}, "meta": inv_meta}

# ---------- 2. 价差套利分析仪 ----------
try:
    from backend.services.arbitrage_service import get_spread_and_signals
except ImportError:
    from services.arbitrage_service import get_spread_and_signals

try:
    from backend.services.sentiment_service import get_sentiment_payload
except ImportError:
    from services.sentiment_service import get_sentiment_payload

@app.get("/arbitrage/spread")
def arbitrage_spread():
    data = get_spread_and_signals()
    return {
        "status": "success",
        "data": {
            "dates": data["dates"],
            "z_score": data["z_score"],
            "current_spread": data["current_spread"],
            "current_z_score": data["current_z_score"],
            "deviation": data["deviation"],
        },
    }

@app.get("/arbitrage/signals")
def arbitrage_signals():
    data = get_spread_and_signals()
    return {
        "status": "success",
        "data": {
            "current_signal": data["current_signal"],
            "historical_signals": data["historical_signals"],
        },
    }

class ThresholdUpdate(BaseModel):
    long_threshold: float = -2.0
    short_threshold: float = 2.0
    warning_threshold: Optional[float] = 1.5

@app.post("/arbitrage/thresholds")
def arbitrage_thresholds(body: ThresholdUpdate):
    data = get_spread_and_signals(body.long_threshold, body.short_threshold)
    return {"status": "success", "data": {"current_signal": data["current_signal"]}}

# ---------- 3. 交互式风险推演沙盘 ----------
try:
    from backend.services.risk_service import calculate_risk
except ImportError:
    from services.risk_service import calculate_risk


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, float(value)))


def _to_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except Exception:
        return default


def _get_live_inventory_features(force_refresh: bool = False) -> dict[str, Any]:
    df, inv_meta = _load_inventory_dataset(force_refresh=force_refresh)
    source = str(inv_meta.get("source", "unknown"))
    updated_at = str(inv_meta.get("latest_date") or inv_meta.get("updated_at") or "")

    if df is not None and not df.empty:
        try:
            latest = df.iloc[-1]
            prev = df.iloc[-2] if len(df) >= 2 else latest
            level = _to_float(latest.get("inventory_smooth", latest.get("inventory_index", 75.0)), 75.0)
            prev_level = _to_float(prev.get("inventory_smooth", prev.get("inventory_index", level)), level)
            change = level - prev_level
            return {
                "inventory_change": _clamp(change, -20.0, 20.0),
                "inventory_level": _clamp(level, 0.0, 100.0),
                "inventory_updated_at": updated_at,
                "inventory_source": source,
            }
        except Exception:
            pass

    return {
        "inventory_change": 0.0,
        "inventory_level": 75.0,
        "inventory_updated_at": updated_at,
        "inventory_source": source,
    }


def _read_spread_source() -> str:
    meta_path = PROJECT_ROOT / "backend" / "cache" / "spread_data_meta.json"
    if not meta_path.exists():
        return "unknown"
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        return str(meta.get("source", "unknown"))
    except Exception:
        return "unknown"


def _get_live_spread_features() -> dict[str, Any]:
    spread = get_spread_and_signals()
    current_signal = spread.get("current_signal", {})
    return {
        "spread_z_score": _clamp(_to_float(spread.get("current_z_score", 0.0), 0.0), -3.0, 3.0),
        "spread_source": _read_spread_source(),
        "spread_signal": str(current_signal.get("type", "观望")),
    }


def _get_live_sentiment_features(force_refresh: bool = False) -> dict[str, Any]:
    payload: dict[str, Any] | None = None
    sentiment_cache_path = PROJECT_ROOT / "backend" / "cache" / "sentiment_payload.json"
    if not force_refresh and sentiment_cache_path.exists():
        try:
            payload = json.loads(sentiment_cache_path.read_text(encoding="utf-8"))
        except Exception:
            payload = None
    if payload is None:
        payload = get_sentiment_payload(force_refresh=force_refresh)
    trend = payload.get("trend", {})
    series = trend.get("sentiment_index", []) or []
    sentiment_index = _to_float(series[-1], 50.0) if series else 50.0
    meta = payload.get("meta", {})
    return {
        "sentiment_index": _clamp(sentiment_index, 0.0, 100.0),
        "sentiment_updated_at": str(meta.get("updated_at", "")),
        "sentiment_source_counts": meta.get("source_counts", {}),
        "tushare_used": bool(meta.get("tushare_used", False)),
    }


def _get_live_risk_features(force_refresh: bool = False) -> dict[str, Any]:
    inventory = _get_live_inventory_features(force_refresh=force_refresh)
    spread = _get_live_spread_features()
    sentiment = _get_live_sentiment_features(force_refresh=force_refresh)
    return {
        "inventory_change": round(float(inventory["inventory_change"]), 2),
        "inventory_level": round(float(inventory["inventory_level"]), 2),
        "sentiment_index": round(float(sentiment["sentiment_index"]), 2),
        "spread_z_score": round(float(spread["spread_z_score"]), 4),
        "policy_shock": 0.0,
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "sources": {
            "inventory": {
                "source": inventory["inventory_source"],
                "updated_at": inventory["inventory_updated_at"],
            },
            "spread": {
                "source": spread["spread_source"],
                "signal": spread["spread_signal"],
            },
            "sentiment": {
                "updated_at": sentiment["sentiment_updated_at"],
                "source_counts": sentiment["sentiment_source_counts"],
                "tushare_used": sentiment["tushare_used"],
            },
        },
    }


def _build_risk_inputs(body: "RiskParams", live_features: dict[str, Any] | None) -> dict[str, float]:
    if body.use_live_features and live_features is not None:
        inv_change = live_features["inventory_change"] if body.inventory_change is None else body.inventory_change
        inv_level = live_features["inventory_level"] if body.inventory_level is None else body.inventory_level
        sent_idx = live_features["sentiment_index"] if body.sentiment_index is None else body.sentiment_index
        spread_z = live_features["spread_z_score"] if body.spread_z_score is None else body.spread_z_score
        policy_shock = live_features["policy_shock"] if body.policy_shock is None else body.policy_shock
    else:
        inv_change = 0.0 if body.inventory_change is None else body.inventory_change
        inv_level = 75.0 if body.inventory_level is None else body.inventory_level
        sent_idx = 50.0 if body.sentiment_index is None else body.sentiment_index
        spread_z = 0.0 if body.spread_z_score is None else body.spread_z_score
        policy_shock = 0.0 if body.policy_shock is None else body.policy_shock

    return {
        "inventory_change": round(_clamp(_to_float(inv_change, 0.0), -20.0, 20.0), 2),
        "inventory_level": round(_clamp(_to_float(inv_level, 75.0), 0.0, 100.0), 2),
        "sentiment_index": round(_clamp(_to_float(sent_idx, 50.0), 0.0, 100.0), 2),
        "policy_shock": round(_clamp(_to_float(policy_shock, 0.0), -10.0, 10.0), 2),
        "spread_z_score": round(_clamp(_to_float(spread_z, 0.0), -3.0, 3.0), 4),
    }


class RiskParams(BaseModel):
    inventory_change: Optional[float] = None
    inventory_level: Optional[float] = None
    sentiment_index: Optional[float] = None
    policy_shock: Optional[float] = 0.0
    spread_z_score: Optional[float] = None
    use_live_features: bool = True
    force_refresh: bool = False


@app.get("/risk/features")
def risk_features(force_refresh: bool = Query(False, description="是否强制刷新舆情缓存后再聚合风险特征")):
    return {"status": "success", "data": _get_live_risk_features(force_refresh=force_refresh)}

@app.post("/risk/calculate")
def risk_calculate(body: RiskParams):
    live_features = _get_live_risk_features(force_refresh=body.force_refresh) if body.use_live_features else None
    inputs = _build_risk_inputs(body, live_features)
    result = calculate_risk(
        inventory_change=inputs["inventory_change"],
        inventory_level=inputs["inventory_level"],
        sentiment_index=inputs["sentiment_index"],
        policy_shock=inputs["policy_shock"],
        spread_z_score=inputs["spread_z_score"],
    )
    result["inputs"] = inputs
    result["feature_stream"] = {
        "enabled": body.use_live_features,
        "live_features": live_features or {},
    }
    return {"status": "success", "data": result}

# ---------- 4. 本土舆情雷达 ----------
@app.get("/sentiment/trend")
def sentiment_trend(force_refresh: bool = Query(False, description="是否强制刷新实时舆情缓存")):
    payload = get_sentiment_payload(force_refresh=force_refresh)
    return {"status": "success", "data": payload.get("trend", {"dates": [], "sentiment_index": []})}

@app.get("/sentiment/overview")
def sentiment_overview(force_refresh: bool = Query(False, description="是否强制刷新实时舆情缓存")):
    payload = get_sentiment_payload(force_refresh=force_refresh)
    return {
        "status": "success",
        "data": {
            "trend": payload.get("trend", {"dates": [], "sentiment_index": []}),
            "ratio": payload.get("ratio", {"long": 0, "short": 0, "neutral": 0}),
            "wordcloud": payload.get("wordcloud", {"words": []}),
            "news": payload.get("news", {"news": []}),
            "meta": payload.get("meta", {}),
        },
    }

@app.get("/sentiment/ratio")
def sentiment_ratio(force_refresh: bool = Query(False, description="是否强制刷新实时舆情缓存")):
    payload = get_sentiment_payload(force_refresh=force_refresh)
    return {"status": "success", "data": payload.get("ratio", {"long": 0, "short": 0, "neutral": 0})}

@app.get("/sentiment/wordcloud")
def sentiment_wordcloud(force_refresh: bool = Query(False, description="是否强制刷新实时舆情缓存")):
    payload = get_sentiment_payload(force_refresh=force_refresh)
    return {"status": "success", "data": payload.get("wordcloud", {"words": []})}

@app.get("/sentiment/news")
def sentiment_news(force_refresh: bool = Query(False, description="是否强制刷新实时舆情缓存")):
    payload = get_sentiment_payload(force_refresh=force_refresh)
    return {"status": "success", "data": payload.get("news", {"news": []})}

@app.get("/")
def root():
    return {"message": "DeepCrudeCN API", "docs": "/docs"}
