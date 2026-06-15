from __future__ import annotations

import json
import os
import re
import threading
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd
import requests

PROJECT_ROOT = Path(__file__).resolve().parents[2]
WORKSPACE_ROOT = PROJECT_ROOT.parent
CACHE_DIR = PROJECT_ROOT / "backend" / "cache"
SENTIMENT_CACHE_PATH = CACHE_DIR / "sentiment_payload.json"
SENTIMENT_CACHE_TTL_SECONDS = 15 * 60
SENTIMENT_REFRESH_LOCK = threading.Lock()
SENTIMENT_BG_STATE_LOCK = threading.Lock()
SENTIMENT_BG_REFRESHING = False

# 参考现有舆情脚本关键词
KEYWORDS = [
    "山东地炼", "开工率", "SC原油", "原油", "石油", "油价", "布伦特", "WTI",
    "库存", "炼厂", "能源", "OPEC", "欧佩克", "EIA", "API", "减产", "增产",
    "美联储", "加息", "降息", "红海", "伊朗", "俄罗斯", "乌克兰", "地缘",
]

POS_WORD_WEIGHTS = {
    "减产": 1.0,
    "减产延长": 1.4,
    "减产加码": 1.5,
    "去库": 1.0,
    "库存去化": 1.4,
    "库存下降": 1.1,
    "供应紧张": 1.4,
    "供给偏紧": 1.3,
    "短缺": 1.1,
    "上涨": 0.8,
    "利好": 0.9,
    "提振": 0.9,
    "反弹": 0.8,
    "需求回暖": 1.5,
    "需求回升": 1.2,
    "需求改善": 1.1,
    "需求修复": 1.1,
    "刺激": 0.7,
    "走强": 0.8,
    "支撑": 0.8,
}

NEG_WORD_WEIGHTS = {
    "增产": 1.0,
    "增产预期": 1.2,
    "增产落地": 1.3,
    "累库": 1.2,
    "库存累库": 1.5,
    "库存攀升": 1.2,
    "下跌": 0.8,
    "利空": 0.9,
    "衰退": 1.2,
    "衰退担忧": 1.5,
    "疲软": 1.0,
    "需求疲软": 1.5,
    "需求走弱": 1.4,
    "回落": 0.8,
    "过剩": 1.1,
    "供应过剩": 1.5,
    "放缓": 0.9,
    "紧缩": 0.9,
    "承压": 0.9,
    "低迷": 1.0,
    "走弱": 0.8,
}

WORDCLOUD_SIGNAL_RULES = [
    {"label": "减产预期", "direction": "bullish", "patterns": [r"OPEC\+?减产", r"减产(?:预期|延长|加码|落地)?"]},
    {"label": "供应紧张", "direction": "bullish", "patterns": [r"供应(?:偏紧|紧张|收缩)", r"供给(?:偏紧|受限)"]},
    {"label": "库存去化", "direction": "bullish", "patterns": [r"库存(?:去化|去库|下降|回落|偏低)"]},
    {"label": "需求回暖", "direction": "bullish", "patterns": [r"需求(?:回暖|回升|改善|修复|旺盛)"]},
    {"label": "油价反弹", "direction": "bullish", "patterns": [r"油价(?:反弹|上涨|走强)", r"布伦特(?:上涨|走强)", r"WTI(?:上涨|走强)"]},
    {"label": "利好提振", "direction": "bullish", "patterns": [r"利好", r"提振", r"支撑"]},
    {"label": "增产压力", "direction": "bearish", "patterns": [r"增产(?:预期|落地|计划)?"]},
    {"label": "库存累库", "direction": "bearish", "patterns": [r"库存(?:累库|增加|攀升|高企)"]},
    {"label": "需求疲软", "direction": "bearish", "patterns": [r"需求(?:疲软|放缓|走弱|承压|低迷)"]},
    {"label": "供应过剩", "direction": "bearish", "patterns": [r"供应(?:过剩|宽松)", r"供给(?:宽松|充裕)"]},
    {"label": "油价承压", "direction": "bearish", "patterns": [r"油价(?:下跌|回落|承压|走弱)", r"布伦特(?:下跌|承压)", r"WTI(?:下跌|承压)"]},
    {"label": "衰退担忧", "direction": "bearish", "patterns": [r"衰退(?:担忧|风险)?", r"经济(?:下行|放缓)"]},
    {"label": "地缘冲突", "direction": "risk", "patterns": [r"地缘(?:冲突|风险|升级)", r"中东(?:紧张|局势升级)", r"俄乌(?:冲突|局势)", r"巴以冲突"]},
    {"label": "红海扰动", "direction": "risk", "patterns": [r"红海(?:危机|扰动|冲突|航运受阻)"]},
    {"label": "制裁升级", "direction": "risk", "patterns": [r"制裁(?:升级|加码)", r"限制(?:出口|运输)"]},
    {"label": "炼厂袭击", "direction": "risk", "patterns": [r"(?:袭击|打击|攻击).{0,6}炼油厂", r"炼油厂.{0,4}(?:遇袭|遭袭|袭击|被袭)", r"能源设施.{0,4}(?:遇袭|受损|遭袭)"]},
    {"label": "停火博弈", "direction": "risk", "patterns": [r"停火(?:谈判|磋商|破裂|受阻)", r"和平协议"]},
    {"label": "关税冲击", "direction": "risk", "patterns": [r"关税(?:威胁|冲击|加征)", r"贸易摩擦"]},
]

EMOTION_HINT_RULES = [
    ("利好", "bullish", 0.75),
    ("提振", "bullish", 0.75),
    ("反弹", "bullish", 0.7),
    ("走强", "bullish", 0.7),
    ("承压", "bearish", 0.75),
    ("利空", "bearish", 0.8),
    ("疲软", "bearish", 0.75),
    ("低迷", "bearish", 0.75),
    ("担忧", "bearish", 0.65),
    ("紧张", "risk", 0.7),
    ("冲突", "risk", 0.8),
    ("扰动", "risk", 0.7),
]

WORDCLOUD_COLORS = {
    "bullish": "#34d399",
    "bearish": "#fb7185",
    "risk": "#f59e0b",
    "neutral": "#67e8f9",
}

TAG_FALLBACK_DIRECTION = {
    "红海": "risk",
    "伊朗": "risk",
    "俄罗斯": "risk",
    "乌克兰": "risk",
    "地缘": "risk",
    "OPEC": "bullish",
    "欧佩克": "bullish",
    "减产": "bullish",
    "增产": "bearish",
    "美联储": "bearish",
    "加息": "bearish",
    "降息": "bullish",
}

GENERIC_TAG_BLACKLIST = {"原油", "石油", "能源", "油价", "库存", "炼厂"}

EASTMONEY_SEARCH_URL = "https://search-api-web.eastmoney.com/search/jsonp"
EASTMONEY_QUERY_KEYWORDS = ["原油", "布伦特", "OPEC", "EIA", "地缘冲突"]


def _read_env_file(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    env_map: dict[str, str] = {}
    try:
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            if line.startswith("export "):
                line = line[len("export "):].strip()
            k, v = line.split("=", 1)
            key = k.strip()
            if not key:
                continue
            env_map[key] = v.strip().strip("'").strip('"')
    except Exception:
        return {}
    return env_map


def _get_tushare_token() -> str | None:
    token = (
        os.getenv("TUSHARE_TOKEN")
        or os.getenv("TINYSHARE_TOKEN")
    )
    if token:
        return token

    # 与 ashare-risk-guard 相同思路：读取 .env 并兼容 TINYSHARE_TOKEN
    env_candidates = [
        PROJECT_ROOT / ".env",
        WORKSPACE_ROOT / "ashare-risk-guard" / ".env",
        WORKSPACE_ROOT.parent / "ashare-risk-guard" / ".env",
        Path.home() / "ashare-risk-guard" / ".env",
    ]
    for p in env_candidates:
        env_map = _read_env_file(p)
        token = env_map.get("TUSHARE_TOKEN") or env_map.get("TINYSHARE_TOKEN")
        if token:
            return token
    return None


class TushareNewsClient:
    def __init__(
        self,
        token: str,
        sleep_seconds: float = 0.15,
        max_retries: int = 3,
        rate_limit_pause_seconds: float = 65.0,
        max_calls_per_minute: int = 120,
    ) -> None:
        import tushare as ts  # lazy import

        self.pro = ts.pro_api(token)
        # 兼容 tinyshare 私有网关写法（参考 ashare-risk-guard）
        self.pro._DataApi__token = token
        self.pro._DataApi__http_url = "http://lianghua.nanyangqiankun.top"
        self.sleep_seconds = sleep_seconds
        self.max_retries = max_retries
        self.rate_limit_pause_seconds = rate_limit_pause_seconds
        self.max_calls_per_minute = max_calls_per_minute
        self._request_ts: list[float] = []
        self._last_request_ts: float = 0.0

    def _throttle(self) -> None:
        now = time.monotonic()
        self._request_ts = [x for x in self._request_ts if now - x < 60.0]

        if self.max_calls_per_minute > 0 and len(self._request_ts) >= self.max_calls_per_minute:
            wait = 60.0 - (now - self._request_ts[0]) + 0.02
            if wait > 0:
                time.sleep(wait)
            now = time.monotonic()
            self._request_ts = [x for x in self._request_ts if now - x < 60.0]

        if self.sleep_seconds > 0 and self._last_request_ts > 0:
            gap = now - self._last_request_ts
            if gap < self.sleep_seconds:
                time.sleep(self.sleep_seconds - gap)
                now = time.monotonic()

        self._last_request_ts = now
        self._request_ts.append(now)

    def news_one_window(self, start_dt: datetime, end_dt: datetime) -> pd.DataFrame:
        """
        调用 tushare pro.news，参考现有脚本的“失败重试 + 限频”方式。
        """
        start_date = start_dt.strftime("%Y-%m-%d %H:%M:%S")
        end_date = end_dt.strftime("%Y-%m-%d %H:%M:%S")
        last_error: Exception | None = None

        for _ in range(self.max_retries):
            try:
                self._throttle()
                df = self.pro.news(src="sina", start_date=start_date, end_date=end_date)
                if df is None:
                    return pd.DataFrame()
                return df
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                msg = str(exc)
                if "每天最多访问" in msg:
                    raise RuntimeError("tushare_daily_quota_exceeded") from exc
                if "每分钟最多访问该接口" in msg or "rate limit" in msg.lower():
                    raise RuntimeError("tushare_minute_rate_limited") from exc
                wait_seconds = self.sleep_seconds * 5
                time.sleep(wait_seconds)

        if last_error is not None:
            raise RuntimeError("tushare news query failed") from last_error
        return pd.DataFrame()


def _ensure_cache_dir() -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)


def _load_cache(max_age_seconds: int | None = SENTIMENT_CACHE_TTL_SECONDS) -> dict[str, Any] | None:
    if not SENTIMENT_CACHE_PATH.exists():
        return None
    if max_age_seconds is not None:
        age = datetime.now().timestamp() - SENTIMENT_CACHE_PATH.stat().st_mtime
        if age > max_age_seconds:
            return None
    try:
        return json.loads(SENTIMENT_CACHE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return None


def _load_cache_if_fresh() -> dict[str, Any] | None:
    return _load_cache(max_age_seconds=SENTIMENT_CACHE_TTL_SECONDS)


def _load_cache_any_age() -> dict[str, Any] | None:
    return _load_cache(max_age_seconds=None)


def _save_cache(payload: dict[str, Any]) -> None:
    _ensure_cache_dir()
    SENTIMENT_CACHE_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _refresh_cache_background() -> None:
    global SENTIMENT_BG_REFRESHING

    with SENTIMENT_BG_STATE_LOCK:
        if SENTIMENT_BG_REFRESHING:
            return
        SENTIMENT_BG_REFRESHING = True

    def _worker() -> None:
        global SENTIMENT_BG_REFRESHING
        try:
            get_sentiment_payload(force_refresh=True)
        except Exception:
            pass
        finally:
            with SENTIMENT_BG_STATE_LOCK:
                SENTIMENT_BG_REFRESHING = False

    threading.Thread(target=_worker, name="sentiment-bg-refresh", daemon=True).start()


def _contains_keyword(text: str) -> bool:
    if not text:
        return False
    return any(k.lower() in text.lower() for k in KEYWORDS)


def _extract_tags(text: str) -> list[str]:
    if not text:
        return []
    tags = []
    text_lower = text.lower()
    for k in KEYWORDS:
        if k.lower() in text_lower:
            tags.append(k)
    return tags


def _extract_signal_terms(title: str, content: str, tags: list[str] | None = None) -> list[dict[str, Any]]:
    title_text = title or ""
    content_text = content or ""
    text = f"{title_text} {content_text}".strip()
    if not text:
        return []

    found: list[dict[str, Any]] = []
    seen_labels: set[str] = set()

    for rule in WORDCLOUD_SIGNAL_RULES:
        match_count = sum(1 for pattern in rule["patterns"] if re.search(pattern, text, flags=re.IGNORECASE))
        if match_count <= 0:
            continue
        title_boost = any(re.search(pattern, title_text, flags=re.IGNORECASE) for pattern in rule["patterns"])
        weight = 1.0 + (match_count - 1) * 0.35 + (0.45 if title_boost else 0.0)
        found.append({"text": rule["label"], "direction": rule["direction"], "weight": round(weight, 2)})
        seen_labels.add(rule["label"])

    for token, direction, base_weight in EMOTION_HINT_RULES:
        if token not in text or token in seen_labels or any(token in label for label in seen_labels):
            continue
        occurrences = text.count(token)
        title_boost = token in title_text
        weight = base_weight + min(0.45, 0.18 * max(occurrences - 1, 0)) + (0.22 if title_boost else 0.0)
        found.append({"text": token, "direction": direction, "weight": round(weight, 2)})
        seen_labels.add(token)

    if tags and not found:
        for tag in tags:
            if tag in seen_labels or tag in GENERIC_TAG_BLACKLIST or tag not in TAG_FALLBACK_DIRECTION:
                continue
            direction = TAG_FALLBACK_DIRECTION.get(tag, "neutral")
            base_weight = 0.16 if direction != "neutral" else 0.1
            found.append({"text": tag, "direction": direction, "weight": base_weight})
            seen_labels.add(tag)

    return found


def _to_dt(value: Any) -> datetime | None:
    if value is None:
        return None
    try:
        dt = pd.to_datetime(value, errors="coerce")
        if pd.isna(dt):
            return None
        return dt.to_pydatetime()
    except Exception:
        return None


def _score_text(text: str) -> float:
    txt = text or ""
    pos = sum(txt.count(w) * weight for w, weight in POS_WORD_WEIGHTS.items())
    neg = sum(txt.count(w) * weight for w, weight in NEG_WORD_WEIGHTS.items())
    if pos == 0 and neg == 0:
        return 0.0
    return float((pos - neg) / max(pos + neg, 1))


def _sentiment_label(score: float) -> str:
    if score > 0.1:
        return "long"
    if score < -0.1:
        return "short"
    return "neutral"


def _fetch_akshare_news(days: int = 14) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    try:
        import akshare as ak
    except Exception:
        return records

    for i in range(days):
        day = datetime.now() - timedelta(days=i)
        day_str = day.strftime("%Y%m%d")
        try:
            df = ak.news_cctv(date=day_str)
        except Exception:
            continue
        if df is None or df.empty:
            continue

        for _, row in df.iterrows():
            title = str(row.get("title", "")).strip()
            content = str(row.get("content", "")).strip()
            text = f"{title} {content}".strip()
            if not _contains_keyword(text):
                continue
            dt = _to_dt(day.strftime("%Y-%m-%d"))
            if dt is None:
                continue
            records.append(
                {
                    "date": dt,
                    "source": "akshare_cctv",
                    "title": title or "无标题",
                    "content": content,
                    "tags": _extract_tags(text),
                }
            )
    return records


def _fetch_tushare_news(days: int = 7) -> tuple[list[dict[str, Any]], str]:
    token = _get_tushare_token()
    if not token:
        return [], "token_missing"

    try:
        client = TushareNewsClient(token=token)
    except Exception:
        return [], "client_init_failed"

    end_dt = datetime.now()
    start_dt = end_dt - timedelta(days=days)
    try:
        df = client.news_one_window(start_dt=start_dt, end_dt=end_dt)
    except Exception as exc:
        return [], str(exc)
    if df is None or df.empty:
        return [], "no_data"

    records: list[dict[str, Any]] = []
    for _, row in df.iterrows():
        title = str(row.get("title", "")).strip()
        content = str(row.get("content", "")).strip()
        dt = _to_dt(row.get("datetime") or row.get("date"))
        if dt is None:
            continue
        text = f"{title} {content}".strip()
        if not _contains_keyword(text):
            continue
        records.append(
            {
                "date": dt,
                "source": "tushare_sina",
                "title": title or "无标题",
                "content": content,
                "tags": _extract_tags(text),
            }
        )
    if not records:
        return [], "no_keyword_match"
    return records, "ok"


def _parse_eastmoney_jsonp(text: str) -> dict[str, Any]:
    try:
        start = text.find("(")
        end = text.rfind(")")
        if start == -1 or end == -1:
            return {}
        return json.loads(text[start + 1:end])
    except Exception:
        return {}


def _fetch_eastmoney_news(max_pages: int = 2) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    session = requests.Session()
    headers = {
        "User-Agent": "Mozilla/5.0",
        "Referer": "https://so.eastmoney.com/",
    }

    for kw in EASTMONEY_QUERY_KEYWORDS:
        for page in range(1, max_pages + 1):
            params = {
                "cb": "jQuery_callback",
                "param": json.dumps(
                    {
                        "uid": "",
                        "keyword": kw,
                        "type": ["article"],
                        "client": "web",
                        "clientVersion": "curr",
                        "param": {
                            "article": {
                                "searchScope": "ALL",
                                "sort": "DEFAULT",
                                "pageSize": 10,
                                "pageIndex": page,
                            }
                        },
                    },
                    ensure_ascii=False,
                ),
                "_": str(int(datetime.now().timestamp() * 1000)),
            }
            try:
                resp = session.get(EASTMONEY_SEARCH_URL, params=params, headers=headers, timeout=8)
            except Exception:
                continue
            if resp.status_code != 200:
                continue
            payload = _parse_eastmoney_jsonp(resp.text)
            items = payload.get("result", {}).get("article", [])
            if not items:
                break
            for item in items:
                title = re.sub(r"<[^>]+>", "", str(item.get("title", ""))).strip()
                content = re.sub(r"<[^>]+>", "", str(item.get("content", ""))).strip()
                pub_time = item.get("date", "")
                dt = _to_dt(pub_time)
                if dt is None:
                    continue
                text = f"{title} {content}".strip()
                if not _contains_keyword(text):
                    continue
                records.append(
                    {
                        "date": dt,
                        "source": "eastmoney",
                        "title": title or "无标题",
                        "content": content,
                        "tags": _extract_tags(text),
                    }
                )
    return records


def _load_local_news_fallback() -> list[dict[str, Any]]:
    candidates = [
        WORKSPACE_ROOT / "comment" / "hybrid_oil_news_2025_2026new.csv",
        WORKSPACE_ROOT / "comment" / "hybrid_oil_news_2022_2025.csv",
    ]
    records: list[dict[str, Any]] = []
    for path in candidates:
        if not path.exists():
            continue
        try:
            df = pd.read_csv(path)
        except Exception:
            continue
        if df.empty:
            continue
        for _, row in df.tail(600).iterrows():
            dt = _to_dt(row.get("date"))
            if dt is None:
                continue
            title = str(row.get("title", "")).strip()
            content = str(row.get("content", "")).strip()
            tags_raw = str(row.get("tags", "")).strip()
            tags = [x.strip() for x in tags_raw.split(",") if x.strip()] if tags_raw else _extract_tags(f"{title} {content}")
            records.append(
                {
                    "date": dt,
                    "source": str(row.get("source", "local_csv")),
                    "title": title or "无标题",
                    "content": content,
                    "tags": tags,
                }
            )
    return records


def _relative_time(dt: datetime) -> str:
    now = datetime.now()
    delta = now - dt
    if delta.total_seconds() < 3600:
        mins = max(int(delta.total_seconds() // 60), 1)
        return f"{mins}分钟前"
    if delta.total_seconds() < 86400:
        hours = int(delta.total_seconds() // 3600)
        return f"{hours}小时前"
    return f"{delta.days}天前"


def _build_payload(records: list[dict[str, Any]]) -> dict[str, Any]:
    today = datetime.now().date()
    recent_start_day = today - timedelta(days=29)

    scored_rows_all = []
    for r in records:
        dt = r["date"]
        text = f"{r.get('title', '')} {r.get('content', '')}"
        score = _score_text(text)
        scored_rows_all.append(
            {
                "day": dt.date(),
                "score": score,
                "label": _sentiment_label(score),
                "tags": r.get("tags", []),
                "title": r.get("title", "无标题"),
                "content": r.get("content", ""),
                "date": dt,
                "source": r.get("source", ""),
            }
        )

    has_recent_rows = any(row["day"] >= recent_start_day for row in scored_rows_all)
    end_day = today if has_recent_rows else max((row["day"] for row in scored_rows_all), default=today)
    start_day = end_day - timedelta(days=29)
    day_seq = [start_day + timedelta(days=i) for i in range(30)]

    scored_rows = [row for row in scored_rows_all if row["day"] >= start_day]
    ratio_counter = Counter({"long": 0, "short": 0, "neutral": 0})
    signal_counter: Counter[str] = Counter()
    signal_direction: dict[str, str] = {}
    for row in scored_rows:
        ratio_counter[row["label"]] += 1
        signals = _extract_signal_terms(row["title"], row["content"], row.get("tags", []))
        for signal in signals:
            signal_counter[signal["text"]] += float(signal["weight"])
            signal_direction.setdefault(signal["text"], str(signal["direction"]))

    day_scores: dict[Any, list[float]] = defaultdict(list)
    for row in scored_rows:
        day_scores[row["day"]].append(row["score"])

    trend_dates = []
    trend_values = []
    for day in day_seq:
        scores = day_scores.get(day, [])
        mean_score = sum(scores) / len(scores) if scores else 0.0
        idx = max(0.0, min(100.0, 50.0 + mean_score * 30.0))
        trend_dates.append(day.strftime("%m-%d"))
        trend_values.append(round(idx, 1))

    total_ratio = sum(ratio_counter.values()) or 1
    ratio = {
        "long": round(ratio_counter["long"] * 100 / total_ratio, 1),
        "short": round(ratio_counter["short"] * 100 / total_ratio, 1),
        "neutral": round(ratio_counter["neutral"] * 100 / total_ratio, 1),
    }

    top_keywords = signal_counter.most_common(14)
    max_cnt = top_keywords[0][1] if top_keywords else 1
    wordcloud = []
    for k, cnt in top_keywords:
        size = 2 + int((cnt / max_cnt) * 4)
        wordcloud.append(
            {
                "text": k,
                "size": size,
                "color": WORDCLOUD_COLORS.get(signal_direction.get(k, "neutral"), WORDCLOUD_COLORS["neutral"]),
            }
        )

    scored_rows.sort(key=lambda x: x["date"], reverse=True)
    news = []
    for i, row in enumerate(scored_rows[:8], start=1):
        summary = row["content"][:90] + ("..." if len(row["content"]) > 90 else "")
        if not summary:
            summary = row["title"]
        news.append(
            {
                "id": i,
                "title": row["title"],
                "summary": summary,
                "time": _relative_time(row["date"]),
                "views": len(row["content"]) * 8,
                "color": "#3b82f6" if row["score"] >= 0 else "#ef4444",
            }
        )

    payload = {
        "trend": {"dates": trend_dates, "sentiment_index": trend_values},
        "ratio": ratio,
        "wordcloud": {"words": wordcloud or [{"text": "原油", "size": 3, "color": "#3b82f6"}]},
        "news": {"news": news[:6]},
        "meta": {
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "records_used": len(scored_rows),
        },
    }
    return payload


def get_sentiment_payload(force_refresh: bool = False) -> dict[str, Any]:
    if not force_refresh:
        cached = _load_cache_if_fresh()
        if cached:
            return cached
        stale_cached = _load_cache_any_age()
        if stale_cached:
            _refresh_cache_background()
            return stale_cached

    with SENTIMENT_REFRESH_LOCK:
        if not force_refresh:
            cached = _load_cache_if_fresh()
            if cached:
                return cached
            stale_cached = _load_cache_any_age()
            if stale_cached:
                _refresh_cache_background()
                return stale_cached

            # 首次冷启动优先回退本地样本，避免前端因为在线抓取阻塞。
            local_records = _load_local_news_fallback()
            if local_records:
                payload = _build_payload(local_records)
                payload.setdefault("meta", {})
                payload["meta"]["tushare_enabled"] = bool(_get_tushare_token())
                payload["meta"]["tushare_status"] = "local_fallback"
                payload["meta"]["tushare_records"] = 0
                payload["meta"]["tushare_used"] = False
                payload["meta"]["source_counts"] = dict(Counter(str(r.get("source", "unknown")) for r in local_records))
                payload["meta"]["cache_mode"] = "local_fallback"
                _save_cache(payload)
                _refresh_cache_background()
                return payload

        records: list[dict[str, Any]] = []

        # 1) 优先 tushare（参考 ashare-risk-guard 的 token/限频/重试）
        tushare_records, tushare_status = _fetch_tushare_news(days=7)
        records.extend(tushare_records)

        # 2) 数据不足时补充 akshare + 东方财富
        if len(records) < 60:
            records.extend(_fetch_akshare_news(days=10))
        if len(records) < 120:
            records.extend(_fetch_eastmoney_news(max_pages=2))

        # 3) 在线都不可用时，回落本地历史
        if not records:
            records = _load_local_news_fallback()

        payload = _build_payload(records)
        source_counts = Counter(str(r.get("source", "unknown")) for r in records)
        payload.setdefault("meta", {})
        payload["meta"]["tushare_enabled"] = bool(_get_tushare_token())
        payload["meta"]["tushare_status"] = tushare_status
        payload["meta"]["tushare_records"] = int(source_counts.get("tushare_sina", 0))
        payload["meta"]["tushare_used"] = payload["meta"]["tushare_records"] > 0
        payload["meta"]["source_counts"] = dict(source_counts)
        payload["meta"]["cache_mode"] = "live_refresh"
        _save_cache(payload)
        return payload
