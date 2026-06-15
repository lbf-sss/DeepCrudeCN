# -*- coding: utf-8 -*-
import requests
import pandas as pd
import json
import re
import time
import random
import os
import logging
import ssl
import warnings
import uuid
from datetime import datetime
from typing import List, Dict, Optional

# DrissionPage 用于雪球
from DrissionPage import ChromiumPage, ChromiumOptions
from DrissionPage.errors import PageDisconnectedError, ContextLostError

# Requests & BS4 用于东方财富
from requests.adapters import HTTPAdapter
from urllib3.poolmanager import PoolManager
from urllib3.util import ssl_
from bs4 import BeautifulSoup

# ==========================================
# 0. 全局配置与工具函数 (Schema Definition)
# ==========================================

# 禁用SSL警告
warnings.filterwarnings('ignore', message='Unverified HTTPS request')

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s: %(message)s', datefmt='%H:%M:%S')
logger = logging.getLogger(__name__)

def generate_unique_id(source, index):
    """生成全局唯一ID"""
    return f"{source}_{index}_{datetime.now().strftime('%Y%m%d')}_{str(uuid.uuid4())[:8]}"

def standardize_record(raw_data: Dict, source_type: str, index: int) -> Dict:
    """
    【核心】将不同来源的数据统一清洗为标准 JSON 格式
    """
    # 1. 提取基础字段
    content = raw_data.get('content', '')
    title = raw_data.get('title', '无标题')
    pub_time = raw_data.get('publish_time', raw_data.get('date', ''))
    
    # 2. 作者提取逻辑
    author = raw_data.get('author', raw_data.get('user_name', ''))
    if not author:
        # 尝试从内容正则提取
        match = re.search(r"作者\s*[:：]\s*(.*?)(?=[，,\n（\(]|$)", str(content))
        if match:
            author = match.group(1).strip()
    
    # 3. 互动数据安全获取
    like_cnt = int(raw_data.get('like_count', 0) or 0)
    reply_cnt = int(raw_data.get('comment_count', raw_data.get('reply_count', 0)) or 0)

    # 4. 构建标准 Schema
    return {
        "metadata": {
            "source_platform": source_type, # 'xueqiu' or 'dongfang'
            "crawl_timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "url": raw_data.get('url', ''),
            "original_id": raw_data.get('original_id', str(index))
        },
        "basic_info": {
            "id": generate_unique_id(source_type, index),
            "publish_time": str(pub_time),
            "title": str(title),
            "content_text": str(content),
            "matched_keywords": raw_data.get('keyword', '')
        },
        "engagement_metrics": {
            "read_count": int(raw_data.get('read_count', 0) or 0),
            "reply_count": reply_cnt,
            "like_count": like_cnt,
            "share_count": int(raw_data.get('share_count', 0) or 0)
        },
        "user_profile": {
            "user_id": str(raw_data.get('user_id', '')),
            "user_name": str(author),
            "followers_count": 0 # 暂无数据
        },
        "nlp_features": {
            # 预留给后端 LLM 分析填入
            "topic_class": "",
            "sentiment_score": 0.0,
            "summary": "",
            "entities": []
        }
    }

# ==========================================
# 1. 东方财富爬虫模块 (Requests API)
# ==========================================

class SSLAdapter(HTTPAdapter):
    def init_poolmanager(self, connections, maxsize, block=False, **kwargs):
        ctx = ssl_.create_urllib3_context(ssl_version=ssl.PROTOCOL_TLS_CLIENT, cert_reqs=ssl.CERT_NONE)
        self.poolmanager = PoolManager(num_pools=connections, maxsize=maxsize, block=block, ssl_context=ctx, **kwargs)

class EastMoneySpider:
    def __init__(self):
        self.session = requests.Session()
        self.session.mount("https://", SSLAdapter())
        self.api_url = "https://search-api-web.eastmoney.com/search/jsonp"
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Referer': 'https://so.eastmoney.com/',
        }

    def _clean_text(self, text):
        if not text: return ""
        text = re.sub(r'<[^>]+>', '', str(text))
        return re.sub(r'\s+', ' ', text).strip()

    def _fetch_full_article(self, url):
        """进入详情页抓取全文"""
        if not url or 'eastmoney.com' not in url: return ""
        try:
            resp = self.session.get(url, headers=self.headers, timeout=5)
            if resp.status_code != 200: return ""
            resp.encoding = 'utf-8'
            soup = BeautifulSoup(resp.text, 'html.parser')
            # 移除干扰
            for tag in soup(['script', 'style', 'iframe', 'ad']): tag.decompose()
            # 查找正文
            content_div = soup.find('div', class_=re.compile(r'content|article|text|detail'))
            if content_div: return content_div.get_text(separator=' ', strip=True)
            return ""
        except: return ""

    def run(self, keywords, max_pages=3, fetch_full=True):
        results = []
        logger.info(f"🚀 [东方财富] 开始任务: {keywords}")

        for keyword in keywords:
            for page in range(1, max_pages + 1):
                try:
                    # 构造 JSONP 请求参数
                    params = {
                        "cb": "jQuery_callback",
                        "param": json.dumps({
                            "uid": "", "keyword": keyword, "type": ["article"], "client": "web", "clientVersion": "curr",
                            "param": {"article": {"searchScope": "ALL", "sort": "DEFAULT", "pageSize": 10, "pageIndex": page}}
                        }),
                        "_": str(int(time.time() * 1000))
                    }
                    
                    resp = self.session.get(self.api_url, params=params, headers=self.headers, timeout=10)
                    # 解析 JSONP
                    json_str = resp.text[resp.text.find('(')+1 : resp.text.rfind(')')]
                    data = json.loads(json_str)
                    items = data.get('result', {}).get('article', [])
                    
                    if not items: break

                    for item in items:
                        url = item.get('url', '')
                        content = self._clean_text(item.get('content', ''))
                        
                        # 获取全文
                        if fetch_full and url:
                            full_text = self._fetch_full_article(url)
                            if len(full_text) > 50: content = full_text

                        results.append({
                            'title': self._clean_text(item.get('title', '')),
                            'content': content,
                            'publish_time': item.get('date', ''),
                            'author': item.get('nickname', '') or item.get('mediaName', ''),
                            'url': url,
                            'like_count': item.get('likeNum', 0),
                            'comment_count': item.get('commentNum', 0),
                            'keyword': keyword
                        })
                    
                    time.sleep(random.uniform(1, 2))
                except Exception as e:
                    logger.error(f"[东方财富] 错误: {e}")
                    continue
        
        logger.info(f"✅ [东方财富] 获取到 {len(results)} 条数据")
        return results

# ==========================================
# 2. 雪球爬虫模块 (DrissionPage)
# ==========================================

class XueqiuSpider:
    def __init__(self):
        co = ChromiumOptions()
        # 请确保路径正确，或注释掉使用默认路径
        # co.set_browser_path("/snap/bin/chromium") 
        co.headless(False) # 建议开启 False 以便处理滑块
        co.set_argument('--no-sandbox')
        co.set_argument('--blink-settings=imagesEnabled=false')
        
        try:
            self.page = ChromiumPage(addr_or_opts=co)
            self.check_login()
        except Exception as e:
            logger.error(f"[雪球] 启动失败: {e}")

    def check_login(self):
        self.page.get('https://xueqiu.com/')
        time.sleep(2)
        if not (self.page.ele('.nav__user', timeout=2) or self.page.ele('.nav__logo', timeout=2)):
            logger.warning("[雪球] 请在浏览器中扫码登录...")
            input("登录完成后按回车继续 >> ")
            self.page.refresh()

    def parse_time(self, text):
        if not text: return datetime.now().strftime("%Y-%m-%d %H:%M")
        # 简单时间清洗逻辑
        try:
            match = re.search(r'(\d{4}-\d{2}-\d{2})', text)
            if match: return match.group(1)
            if "今天" in text: return datetime.now().strftime("%Y-%m-%d")
        except: pass
        return text

    def run(self, keywords, max_scrolls=5):
        results = []
        logger.info(f"🚀 [雪球] 开始任务: {keywords}")

        for keyword in keywords:
            url = f"https://xueqiu.com/k?q={keyword}&sort=time&source=status"
            self.page.get(url)
            time.sleep(3)
            
            # 简单的滑块处理逻辑 (如果出现)
            if "slide" in self.page.html:
                logger.info("[雪球] 检测到滑块，请手动滑动...")
                time.sleep(5)

            search_tab = self.page.get_tab()
            processed_urls = set()
            
            for _ in range(max_scrolls):
                logger.info(f"[雪球] 正在滚动抓取关键词: {keyword} ...")
                
                links = search_tab.eles('tag:a', timeout=2)
                for link in links:
                    try:
                        href = link.attr('href')
                        if not href or href in processed_urls: continue
                        
                        # 只抓取帖子/文章链接
                        if not re.search(r'/(status|article|P)/\d+', href): continue
                        
                        processed_urls.add(href)
                        full_url = href if href.startswith('http') else "https://xueqiu.com" + href
                        
                        # 提取列表页预览信息 (避免频繁进入详情页被封)
                        container = link.parent(4) # 向上找父级容器
                        content_ele = container.ele('.status-content', timeout=0.1) or container.ele('.timeline__item__content', timeout=0.1)
                        content = content_ele.text if content_ele else "点击查看详情"
                        
                        title = "雪球动态" # 雪球很多短帖没标题
                        
                        # 获取时间
                        time_ele = container.ele('.date', timeout=0.1)
                        pub_time = self.parse_time(time_ele.text) if time_ele else ""

                        results.append({
                            'title': title,
                            'content': content,
                            'publish_time': pub_time,
                            'author': "雪球用户", # 列表页提取用户名较麻烦，暂统一
                            'url': full_url,
                            'keyword': keyword,
                            'source': 'xueqiu'
                        })
                    except: continue
                
                search_tab.scroll.to_bottom()
                time.sleep(random.uniform(2, 4))
        
        logger.info(f"✅ [雪球] 获取到 {len(results)} 条数据")
        return results

    def close(self):
        try:
            self.page.quit()
        except: pass

# ==========================================
# 3. 主程序入口 (Master Orchestrator)
# ==========================================

def main():
    print("=" * 60)
    print("🕸️ 全网舆情爬虫聚合器 (EastMoney + Xueqiu)")
    print("🎯 目标: 生成 LLM 专用训练/分析数据")
    print("=" * 60)

    # --- 1. 定义关键词 ---
    KEYWORDS = ["布伦特原油", "原油期货", "PTA", "沥青"]
    
    total_records = []

    # --- 2. 运行东方财富爬虫 ---
    try:
        em_spider = EastMoneySpider()
        em_data = em_spider.run(KEYWORDS, max_pages=3, fetch_full=True)
        
        # 实时转换格式
        for idx, item in enumerate(em_data):
            std_record = standardize_record(item, 'dongfang', idx)
            total_records.append(std_record)
            
    except Exception as e:
        logger.error(f"东方财富爬虫运行错误: {e}")

    # --- 3. 运行雪球爬虫 ---
    try:
        xq_spider = XueqiuSpider()
        xq_data = xq_spider.run(KEYWORDS, max_scrolls=5)
        xq_spider.close()
        
        # 实时转换格式
        for idx, item in enumerate(xq_data):
            # 雪球的 ID 接在东方财富后面
            std_record = standardize_record(item, 'xueqiu', idx + len(total_records))
            total_records.append(std_record)
            
    except Exception as e:
        logger.error(f"雪球爬虫运行错误: {e}")

    # --- 4. 数据去重与保存 ---
    if not total_records:
        logger.warning("❌ 未获取到任何数据！")
        return

    # 去重逻辑 (根据 URL)
    unique_records = []
    seen_urls = set()
    for record in total_records:
        url = record['metadata']['url']
        # 如果没有URL (极少数情况)，用标题+时间作为指纹
        if not url:
            url = f"{record['basic_info']['title']}_{record['basic_info']['publish_time']}"
        
        if url not in seen_urls:
            seen_urls.add(url)
            unique_records.append(record)
    
    logger.info(f"去重完成: {len(total_records)} -> {len(unique_records)}")

    # 按时间排序 (倒序)
    unique_records.sort(key=lambda x: x['basic_info']['publish_time'], reverse=True)

    # 保存最终 JSON
    output_filename = "final_merged_data_llm_ready.json"
    with open(output_filename, 'w', encoding='utf-8') as f:
        json.dump(unique_records, f, ensure_ascii=False, indent=4)

    logger.info(f"💾 最终文件已保存: {output_filename}")
    
    # 打印前2条预览
    print(json.dumps(unique_records[:2], indent=2, ensure_ascii=False))

if __name__ == "__main__":
    main()