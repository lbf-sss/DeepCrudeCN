# -*- coding: utf-8 -*-
import tushare as ts
import akshare as ak
import pandas as pd
import re
import time
import json
import os
from pathlib import Path
from tqdm import tqdm
from datetime import datetime

MODULE_ROOT = Path(__file__).resolve().parent

# ==========================================
# 配置区域
# ==========================================
TUSHARE_TOKEN = os.getenv("TUSHARE_TOKEN") or os.getenv("TINYSHARE_TOKEN")

# 初始化 Tushare
try:
    if TUSHARE_TOKEN:
        ts.set_token(TUSHARE_TOKEN)
        pro = ts.pro_api()
        print("✅ Tushare API 初始化成功。")
    else:
        pro = None
        print("⚠️ 未检测到 Tushare Token，将优先使用 Akshare 数据源。")
except Exception as e:
    print(f"⚠️ Tushare 初始化警告: {e} (后续将全部使用 Akshare)")
    pro = None

# ==========================================
# Part 1: 数据转换逻辑 (生成 LLM 格式)
# ==========================================

def save_to_llm_json(df, output_prefix):
    """
    将 DataFrame 转换为符合 schema 设计的嵌套 JSON
    """
    print(f"🔄 正在构建 LLM 专用嵌套数据结构...")
    
    # 基础清洗
    df = df.fillna("")
    if 'date' in df.columns:
        df['date'] = df['date'].astype(str)

    nested_records = []
    
    for index, row in df.iterrows():
        # 构建符合 DataSchemaDesign 的结构
        record = {
            "metadata": {
                "source_platform": row.get('source', 'unknown'),
                "crawl_timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "original_row_id": index
            },
            "basic_info": {
                "id": f"news_{row.get('date', '0000').replace('-','')}_{index}",
                "publish_time": row.get('date', ''),
                "title": row.get('title', '无标题'),
                # 优先使用 content, 如果没有则用 content_text
                "content_text": row.get('content', row.get('content_text', '')),
                "matched_keywords": row.get('tags', '')
            },
            # 新闻类数据默认指标
            "engagement_metrics": {
                "read_count": 0,
                "reply_count": 0,
                "like_count": 0
            },
            "nlp_features": {
                # 这些是留给 LLM 填空的
                "topic_class": "",
                "causal_direction": "",
                "entities": []
            }
        }
        nested_records.append(record)

    # 保存文件
    json_filename = MODULE_ROOT / f"{output_prefix}_llm_ready.json"
    with open(json_filename, 'w', encoding='utf-8') as f:
        json.dump(nested_records, f, ensure_ascii=False, indent=4)
    
    print(f"✅ LLM 专用 JSON 已保存至: {json_filename}")
    return json_filename

# ==========================================
# Part 2: 爬虫抓取逻辑
# ==========================================

def get_keywords_pattern():
    """定义关键词并编译正则"""
    keywords = [
        # 行业/产品
        "山东地炼", "开工率", "SC原油", "沥青", "原油", "石油", "油价", 
        "布伦特", "WTI", "库存", "成品油", "炼厂", "能源", "化工",
        # 机构/数据
        "OPEC", "欧佩克", "EIA", "API", "非农", "CPI", "PPI", "PMI", "GDP",
        # 地缘/国家
        "沙特", "俄罗斯", "红海", "巴以", "胡塞", "伊朗", "伊拉克", "乌克兰",
        # 宏观政策
        "美联储", "加息", "降息", "通胀", "紧缩", "宽松", "央行",
        "减产", "增产", "货币政策", "发改委"
    ]
    return re.compile("|".join(keywords), re.IGNORECASE)

def fetch_hybrid_data(start_date, end_date):
    """
    混合抓取：优先 Tushare，失败则 Akshare
    """
    pattern = get_keywords_pattern()
    
    # 生成日期列表
    dt_range = pd.date_range(start=start_date, end=end_date)
    date_list = [d.strftime("%Y%m%d") for d in dt_range]
    
    print(f"🎯 启动任务: {start_date} 到 {end_date}")
    print(f"📅 总天数: {len(date_list)} 天")
    print("-" * 50)

    all_data = []
    source_stats = {"tushare": 0, "akshare": 0, "empty": 0}

    for date_str in tqdm(date_list, desc="混合抓取中"):
        daily_df = pd.DataFrame()
        source_type = ""
        
        # --- 尝试 1: Tushare (新浪财经) ---
        tushare_success = False
        if pro:
            try:
                df_ts = pro.news(src='sina', start_date=date_str, end_date=date_str)
                if df_ts is not None and not df_ts.empty:
                    df_ts['content_text'] = df_ts['title'].fillna('') + " " + df_ts['content'].fillna('')
                    df_ts['date'] = pd.to_datetime(df_ts['datetime']).dt.strftime('%Y-%m-%d')
                    df_ts['source'] = 'tushare_sina'
                    daily_df = df_ts
                    source_type = "tushare"
                    tushare_success = True
            except Exception as e:
                # 权限不足或其他网络错误，静默跳过
                tushare_success = False

        # --- 尝试 2: Akshare (央视新闻) ---
        if not tushare_success:
            try:
                df_ak = ak.news_cctv(date=date_str)
                if df_ak is not None and not df_ak.empty:
                    df_ak['content_text'] = df_ak['title'].fillna('') + " " + df_ak['content'].fillna('')
                    df_ak['date'] = f"{date_str[:4]}-{date_str[4:6]}-{date_str[6:]}"
                    df_ak['source'] = 'akshare_cctv'
                    daily_df = df_ak
                    source_type = "akshare"
            except Exception:
                pass 

        # --- 数据过滤与存储 ---
        if not daily_df.empty:
            # 正则筛选
            mask = daily_df['content_text'].apply(lambda x: bool(pattern.search(str(x))))
            filtered_df = daily_df[mask].copy()
            
            if not filtered_df.empty:
                # 提取 Tags (匹配到的关键词)
                filtered_df['tags'] = filtered_df['content_text'].apply(
                    lambda x: ",".join(set(re.findall(pattern, str(x))))
                )
                
                # 统一列名
                if 'content' not in filtered_df.columns:
                    filtered_df['content'] = filtered_df['title'] # Akshare兜底

                output_cols = ['date', 'source', 'title', 'content', 'tags', 'content_text']
                for col in output_cols:
                    if col not in filtered_df.columns:
                        filtered_df[col] = ""
                
                all_data.append(filtered_df[output_cols])
                source_stats[source_type] += 1
            else:
                source_stats["empty"] += 1
        else:
            source_stats["empty"] += 1

        time.sleep(0.3) # 限流保护

    # --- 统计输出 ---
    print("\n" + "="*30)
    print("📊 抓取统计:")
    print(f"   Tushare (新浪): {source_stats['tushare']} 天")
    print(f"   Akshare (央视): {source_stats['akshare']} 天")
    print(f"   无有效数据:    {source_stats['empty']} 天")
    print("="*30 + "\n")

    if all_data:
        final_df = pd.concat(all_data, ignore_index=True)
        final_df = final_df.sort_values(by="date")
        return final_df
    else:
        return None

# ==========================================
# Part 3: 主程序
# ==========================================

if __name__ == "__main__":
    
    # 1. 设置日期范围
    START_DATE = "20250302" 
    END_DATE = "20260120"
    
    # 2. 执行抓取
    df_result = fetch_hybrid_data(START_DATE, END_DATE)
    
    if df_result is not None:
        print(f"📦 共获取 {len(df_result)} 条有效新闻数据。")
        
        # 3. 保存原始 CSV (备份用)
        csv_filename = MODULE_ROOT / "macro_news_raw.csv"
        df_result.to_csv(csv_filename, index=False, encoding='utf-8-sig')
        print(f"💾 原始 CSV 已备份至: {csv_filename}")
        
        # 4. 立即执行格式转换 (输出 LLM JSON)
        # 这里直接传入 DataFrame，不需要再读文件
        save_to_llm_json(df_result, output_prefix="macro_news")
        
    else:
        print("❌ 未抓取到任何数据，程序结束。")
