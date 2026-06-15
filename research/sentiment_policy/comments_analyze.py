import json
import pandas as pd
import numpy as np
import os
import asyncio
from pathlib import Path
from openai import AsyncOpenAI  # 异步客户端
from tqdm.asyncio import tqdm_asyncio  # 异步进度条

MODULE_ROOT = Path(__file__).resolve().parent

# ================= 配置区域 =================
API_KEY = os.getenv("DEEPSEEK_API_KEY") or os.getenv("OPENAI_API_KEY")
BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
MODEL_NAME = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")

# 并发限制 (防止触发 API Rate Limit)
CONCURRENCY_LIMIT = 50 

# 初始化异步客户端
aclient = AsyncOpenAI(api_key=API_KEY, base_url=BASE_URL) if API_KEY else None

# ==========================================================
# 模块 0: 基础工具与过滤 (Optimization 3: Pre-filtering)
# ==========================================================

def is_valid_content(text):
    """
    规则过滤：剔除太短、纯数字或无意义的灌水内容
    """
    if not text: return False
    text = str(text).strip()
    
    # 1. 长度过滤 (太短的通常无法分析宏观情绪)
    if len(text) < 4: return False
    
    # 2. 纯数字/符号过滤
    if text.isdigit() or text.replace('.', '').isdigit(): return False
    
    # 3. 垃圾关键词过滤 (根据雪球/股吧特性)
    spam_keywords = ["打卡", "签到", "早安", "睡了", "沙发", "顶一个", "求群", "v:"]
    for kw in spam_keywords:
        if kw in text: return False
        
    return True

# ==========================================================
# 模块 1: 定义 Prompt (Optimization 2 & 4: CoT + Depth)
# ==========================================================

APP_SYSTEM_PROMPT = """
你是一个原油交易员。请分析这条财经评论的情绪。
为了准确分析，请先进行一步逻辑推理(Chain of Thought)。

【分析目标】
1. 提取原有通用因子：信息密度、供需、地缘。
2. 提取原油特定信号(Optimization 4)：
   - 库存预期: 市场对EIA/API库存数据的预期 (利空/利多)。
   - OPEC团结度: 是否提到减产协议破裂、作弊等 (负数为不团结)。

返回严格的 JSON 格式：
{
    "reasoning": "简述你的推理过程，不超过30字", 
    "info_density": 0.0-1.0 (信息量, 广告/水帖为0), 
    "drivers": {
        "supply": {"stance": -1.0 to 1.0 (供应端对油价影响: 负数代表供应过剩利空, 正数代表供应紧缺利多)},
        "demand": {"stance": -1.0 to 1.0 (需求端对油价影响: 负数代表需求疲软)},
        "geopolitics": {"stance": 0.0 to 1.0 (地缘紧张程度)},
        "market_structure": {"stance": -1.0 to 1.0}
    },
    "special_signals": {
        "inventory_impact": -1.0 to 1.0 (库存数据对油价的冲击方向),
        "opec_cohesion": -1.0 to 1.0 (OPEC内部团结程度)
    }
}
"""

POLICY_SYSTEM_PROMPT = """
你是宏观经济学家。分析这条新闻对【原油价格】的冲击。
请先进行推理。

返回严格的 JSON 格式：
{
    "reasoning": "简述推理过程",
    "is_relevant": bool, 
    "policy_type": "monetary" | "fiscal" | "industry" | "geopolitics" | "other",
    "impact_direction": -1 (利空油价/收紧) 到 1 (利多油价/宽松/刺激),
    "significance": 1 (普通) 到 10 (重磅,如联储决议/战争爆发)
}
"""

# ==========================================================
# 模块 2: 异步核心逻辑 (Optimization 5: Asyncio)
# ==========================================================

async def analyze_text_async(text, prompt_template, semaphore):
    """
    通用异步 LLM 调用函数，带信号量控制
    """
    async with semaphore:  # 控制并发数
        if aclient is None:
            raise RuntimeError("Missing DEEPSEEK_API_KEY or OPENAI_API_KEY")
        try:
            response = await aclient.chat.completions.create(
                model=MODEL_NAME,
                messages=[
                    {"role": "system", "content": prompt_template},
                    {"role": "user", "content": f"内容：{str(text)[:1000]}"}
                ],
                response_format={"type": "json_object"},
                temperature=0.0
            )
            return json.loads(response.choices[0].message.content)
        except Exception as e:
            # print(f"API Error: {e}") 
            return None

async def process_app_item(item, semaphore):
    """处理单条 App 数据"""
    # 1. 提取 & 清洗
    content = item.get('text') or item.get('basic_info', {}).get('content_text')
    raw_date = item.get('created_at') or item.get('basic_info', {}).get('publish_time') or item.get('date')
    
    if not content or not raw_date: return None
    
    # Optimization 3: 前置过滤
    if not is_valid_content(content): return None

    dt_obj = pd.to_datetime(raw_date, errors='coerce')
    if pd.isna(dt_obj): return None
    date_str = dt_obj.strftime('%Y-%m-%d')

    # 2. 异步分析
    res = await analyze_text_async(content, APP_SYSTEM_PROMPT, semaphore)
    
    if res:
        # 提取旧因子 + 新增的深度因子
        return {
            'date': date_str,
            'type': 'app',
            'info_density': res.get('info_density', 0),
            'sent_supply': res.get('drivers', {}).get('supply', {}).get('stance', 0),
            'sent_demand': res.get('drivers', {}).get('demand', {}).get('stance', 0),
            'sent_geo': res.get('drivers', {}).get('geopolitics', {}).get('stance', 0),
            # Optimization 4: 新增深度因子
            'spec_inventory': res.get('special_signals', {}).get('inventory_impact', 0),
            'spec_opec': res.get('special_signals', {}).get('opec_cohesion', 0)
        }
    return None

async def process_policy_item(item, semaphore):
    """处理单条 Policy 数据"""
    content = item.get('content') or item.get('title')
    date = item.get('date') or item.get('datetime')
    
    if not content or not date: return None
    
    # Policy 通常比较短且重要，一般不做太严格的垃圾过滤，只做空值检查
    if len(str(content)) < 2: return None

    dt_obj = pd.to_datetime(date, errors='coerce')
    if pd.isna(dt_obj): return None
    date_str = dt_obj.strftime('%Y-%m-%d')

    res = await analyze_text_async(content, POLICY_SYSTEM_PROMPT, semaphore)
    
    if res and res.get('is_relevant'):
        shock = res.get('impact_direction', 0) * res.get('significance', 0)
        return {
            'date': date_str,
            'type': 'policy',
            'policy_type': res.get('policy_type', 'other'),
            'shock_score': shock,
            'significance': res.get('significance', 0)
        }
    return None

async def run_pipeline(app_files, policy_files):
    """
    异步主管道：加载文件 -> 创建任务 -> 并发执行 -> 收集结果
    """
    semaphore = asyncio.Semaphore(CONCURRENCY_LIMIT)
    tasks = []

    # 1. 加载 App 文件并创建任务
    print(f"正在加载 App 文件...")
    for fpath in app_files:
        try:
            with open(fpath, 'r', encoding='utf-8') as f:
                data = json.load(f)
                # 兼容性处理
                if isinstance(data, dict):
                    for key in ['data', 'items', 'list']:
                        if key in data and isinstance(data[key], list):
                            data = data[key]; break
                if isinstance(data, list):
                    for item in data:
                        tasks.append(process_app_item(item, semaphore))
        except Exception as e:
            print(f"Error loading {fpath}: {e}")

    # 2. 加载 Policy 文件并创建任务
    print(f"正在加载 Policy 文件...")
    for fpath in policy_files:
        try:
            with open(fpath, 'r', encoding='utf-8') as f:
                data = json.load(f)
                if isinstance(data, list):
                    for item in data:
                        tasks.append(process_policy_item(item, semaphore))
        except:
            pass

    print(f"共创建 {len(tasks)} 个分析任务，开始并发处理...")
    
    # 3. 并发执行 (带进度条)
    # 这里的 tqdm_asyncio 会自动处理 await
    raw_results = await tqdm_asyncio.gather(*tasks)
    
    # 4. 过滤无效结果 (None)
    valid_results = [r for r in raw_results if r is not None]
    
    return valid_results

# ==========================================================
# 模块 3: 数据聚合与后处理
# ==========================================================

def aggregate_and_merge(results):
    df = pd.DataFrame(results)
    if df.empty: return pd.DataFrame()
    
    # 分离两类数据
    df_app = df[df['type'] == 'app'].copy()
    df_policy = df[df['type'] == 'policy'].copy()
    
    daily_app = pd.DataFrame()
    daily_policy = pd.DataFrame()
    
    # 1. 聚合 App 数据
    if not df_app.empty:
        # 包含新增的 spec_ 因子
        numeric_cols = ['info_density', 'sent_supply', 'sent_demand', 'sent_geo', 'spec_inventory', 'spec_opec']
        # 过滤掉不在列中的字段（防止报错）
        valid_cols = [c for c in numeric_cols if c in df_app.columns]
        daily_app = df_app.groupby('date')[valid_cols].mean().add_prefix('app_')

    # 2. 聚合 Policy 数据
    if not df_policy.empty:
        pivot_shock = df_policy.pivot_table(
            index='date', columns='policy_type', values='shock_score', aggfunc='sum'
        ).add_prefix('policy_shock_').fillna(0)
        
        pivot_sig = df_policy.groupby('date')['significance'].max().rename('policy_max_sig')
        daily_policy = pd.concat([pivot_shock, pivot_sig], axis=1)
        
    # 3. 合并
    merged = pd.merge(daily_app, daily_policy, left_index=True, right_index=True, how='outer')
    merged = merged.fillna(0).sort_index()
    
    # 4. 保证时间连续性
    if not merged.empty:
        merged.index = pd.to_datetime(merged.index)
        merged = merged.asfreq('D').fillna(0)
        
    return merged

def post_process_data(df, rolling_window=5):
    """后期处理：移动平均 + 精度控制"""
    if df.empty: return df
    processed_df = df.copy()
    
    # 平滑 app_ 因子
    app_cols = [c for c in df.columns if c.startswith('app_')]
    if app_cols:
        processed_df[app_cols] = processed_df[app_cols].rolling(window=rolling_window, min_periods=1).mean()
        
    return processed_df.round(4)

# ==========================================================
# 主程序入口
# ==========================================================

if __name__ == "__main__":
    if aclient is None:
        raise SystemExit("请先设置 DEEPSEEK_API_KEY 或 OPENAI_API_KEY，再运行 comments_analyze.py")

    # 1. 文件列表
    app_files = [str(MODULE_ROOT / "final_llm_ready.json")]
    policy_files = [str(MODULE_ROOT / "hybrid_oil_news_2022_2025.json")]
    
    # 2. 运行异步管道 (需要 asyncio.run)
    try:
        # 注意：在 Jupyter 中如果已有循环，直接用 await run_pipeline(...)
        # 在普通 Python 脚本中使用 asyncio.run()
        valid_results = asyncio.run(run_pipeline(app_files, policy_files))
        
        if valid_results:
            # 3. 聚合
            merged_df = aggregate_and_merge(valid_results)
            
            # 4. 后处理
            final_df = post_process_data(merged_df, rolling_window=5)
            
            # 5. 保存
            output_file = MODULE_ROOT / "dual_stream_optimized.csv"
            final_df.to_csv(output_file)
            print(f"\n✅ 处理完成！")
            print(f"包含新因子: app_spec_inventory, app_spec_opec")
            print(f"已保存至: {output_file}")
            print(final_df.tail())
        else:
            print("❌ 未提取到有效数据，请检查输入文件。")
            
    except KeyboardInterrupt:
        print("\n🛑 用户强制停止。")
