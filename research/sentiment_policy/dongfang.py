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
from datetime import datetime
from typing import List, Dict, Tuple, Optional
from requests.adapters import HTTPAdapter
from urllib3.poolmanager import PoolManager
from urllib3.util import ssl_
from bs4 import BeautifulSoup

# 禁用SSL警告
warnings.filterwarnings('ignore', message='Unverified HTTPS request')

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s: %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger(__name__)

# ==========================================
# 核心网络适配器 (解决 SSL 问题)
# ==========================================
class SSLAdapter(HTTPAdapter):
    """自定义SSL适配器，处理SSL证书问题"""
    def init_poolmanager(self, connections, maxsize, block=False, **kwargs):
        ctx = ssl_.create_urllib3_context(
            ssl_version=ssl.PROTOCOL_TLS_CLIENT,
            cert_reqs=ssl.CERT_NONE
        )
        self.poolmanager = PoolManager(
            num_pools=connections,
            maxsize=maxsize,
            block=block,
            ssl_context=ctx,
            **kwargs
        )

# ==========================================
# 核心爬虫与转换类
# ==========================================
class EastMoneySpiderAndConverter:
    """东方财富文章爬虫 + LLM格式转换器"""

    def __init__(self, verify_ssl: bool = False, use_proxy: bool = False):
        self.session = requests.Session()
        self.api_url = "https://search-api-web.eastmoney.com/search/jsonp"
        self.verify_ssl = verify_ssl
        self.use_proxy = use_proxy

        # 配置SSL适配器
        if not verify_ssl:
            ssl_adapter = SSLAdapter()
            self.session.mount("https://", ssl_adapter)
            self.session.mount("http://", ssl_adapter)

        # 请求头
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': '*/*',
            'Referer': 'https://so.eastmoney.com/',
        }

        # 代理配置
        self.proxies = None 
        
        # 配置重试和超时
        self.max_retries = 3
        self.timeout = 30

        # 输出目录
        self.output_dir = "data_output"
        if not os.path.exists(self.output_dir):
            os.makedirs(self.output_dir)

        self.start_time = datetime.now()

    def _generate_callback_name(self) -> str:
        """生成JSONP回调函数名"""
        timestamp = int(time.time() * 1000)
        random_num = random.randint(1000000000000000000, 9999999999999999999)
        return f"jQuery{random_num}_{timestamp}"

    def _build_search_params(self, keyword: str, page_index: int = 1, page_size: int = 10) -> Dict:
        """构建搜索参数"""
        article_page_size = min(page_size, 10)
        param_json = {
            "uid": "",
            "keyword": keyword,
            "type": ["article"],
            "client": "web",
            "clientVersion": "curr",
            "param": {
                "article": {
                    "searchScope": "ALL",
                    "sort": "DEFAULT",
                    "pageSize": article_page_size,
                    "pageIndex": page_index,
                }
            }
        }
        params = {
            "cb": self._generate_callback_name(),
            "param": json.dumps(param_json, ensure_ascii=False, separators=(',', ':')),
            "_": str(int(time.time() * 1000))
        }
        return params

    def _make_request(self, url: str, params: Dict = None, is_article_page: bool = False) -> Optional[requests.Response]:
        """发送请求"""
        # 简单随机延迟
        time.sleep(random.uniform(1.0, 2.0))

        for attempt in range(self.max_retries):
            try:
                headers = self.headers.copy()
                if is_article_page:
                    headers['Referer'] = 'https://finance.eastmoney.com/'
                
                response = self.session.get(
                    url, params=params, headers=headers, 
                    timeout=self.timeout, verify=self.verify_ssl, proxies=self.proxies
                )

                if response.status_code == 200:
                    return response
                elif response.status_code in [403, 429]:
                    time.sleep(random.uniform(5, 10))
                else:
                    time.sleep(2)
            except Exception as e:
                logger.warning(f"Request error (attempt {attempt+1}): {e}")
                time.sleep(2)
        return None

    def _parse_jsonp_response(self, text: str) -> Dict:
        """解析JSONP"""
        try:
            start = text.find('(')
            end = text.rfind(')')
            if start != -1 and end != -1:
                json_str = text[start + 1:end]
                # 简单修复常见 JSON 格式错误
                json_str = re.sub(r',\s*]', ']', json_str)
                json_str = re.sub(r',\s*}', '}', json_str)
                return json.loads(json_str)
            return json.loads(text)
        except:
            return {}

    def _clean_text(self, text: str) -> str:
        """清理HTML标签和空白"""
        if not text: return ""
        text = re.sub(r'<[^>]+>', '', text)
        text = re.sub(r'\s+', ' ', text)
        return text.strip()

    def _fetch_full_article(self, url: str) -> str:
        """获取完整文章内容"""
        if not url or 'eastmoney.com' not in url: return ""
        try:
            response = self._make_request(url, is_article_page=True)
            if not response: return ""
            response.encoding = 'utf-8'
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # 移除干扰元素
            for tag in soup(['script', 'style', 'iframe', 'ad']):
                tag.decompose()
            
            # 常见的正文区域
            content_div = soup.find('div', class_=re.compile(r'content|article|text|detail'))
            if content_div:
                return content_div.get_text(separator=' ', strip=True)
            
            # 兜底：获取所有P标签
            paragraphs = soup.find_all('p')
            return ' '.join([p.get_text(strip=True) for p in paragraphs if len(p.get_text(strip=True)) > 20])
        except:
            return ""

    def crawl(self, keywords: List[str], max_pages: int = 5, fetch_full: bool = True) -> List[Dict]:
        """执行爬取任务"""
        all_results = []
        
        logger.info(f"开始爬取关键词: {keywords}")
        
        for keyword in keywords:
            logger.info(f"正在处理关键词: {keyword}")
            for page in range(1, max_pages + 1):
                try:
                    params = self._build_search_params(keyword, page)
                    resp = self._make_request(self.api_url, params)
                    if not resp: break
                    
                    data = self._parse_jsonp_response(resp.text)
                    items = data.get('result', {}).get('article', [])
                    
                    if not items: break
                    
                    logger.info(f"  页码 {page}: 获取到 {len(items)} 条结果")
                    
                    for item in items:
                        url = item.get('url', '')
                        content = self._clean_text(item.get('content', ''))
                        
                        # 获取全文逻辑
                        if fetch_full and url and url.startswith('http'):
                            full_content = self._fetch_full_article(url)
                            if len(full_content) > 50:
                                content = full_content
                        
                        all_results.append({
                            'title': self._clean_text(item.get('title', '')),
                            'content': content,
                            'publish_time': item.get('date', ''),
                            'author': item.get('nickname', '') or item.get('mediaName', '东方财富'),
                            'url': url,
                            'like_count': int(item.get('likeNum', 0) or 0),
                            'comment_count': int(item.get('commentNum', 0) or 0),
                            'keyword': keyword,
                            'media_name': item.get('mediaName', '东方财富')
                        })
                    
                    time.sleep(random.uniform(1, 3))
                    
                except Exception as e:
                    logger.error(f"Error crawling page {page} for {keyword}: {e}")
                    continue

        return self._deduplicate(all_results)

    def _deduplicate(self, results: List[Dict]) -> List[Dict]:
        """根据URL和标题去重"""
        unique_results = []
        seen = set()
        for r in results:
            # 优先用 URL 去重，如果没有 URL 则用 标题+时间
            key = r['url'] if r['url'] else f"{r['title']}_{r['publish_time']}"
            if key not in seen:
                seen.add(key)
                unique_results.append(r)
        logger.info(f"去重完成: {len(results)} -> {len(unique_results)}")
        return unique_results

    def save_data(self, results: List[Dict]):
        """
        保存数据：
        1. 转换为 LLM 专用嵌套 JSON 格式
        2. 保存为 CSV 备份
        """
        if not results:
            logger.warning("无数据可保存")
            return

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # === 1. 构建 LLM 嵌套 JSON (Transfer 格式) ===
        nested_records = []
        print("正在构建 LLM 专用数据结构...")
        
        for index, row in enumerate(results):
            record = {
                "metadata": {
                    "source_platform": "dongfang_wealth", 
                    "crawl_timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "original_row_id": index,
                    "url": row.get('url', '')
                },
                "basic_info": {
                    "id": f"dongfang_{timestamp}_{index}",
                    "publish_time": row.get('publish_time', ''),
                    "title": row.get('title', '无标题'),
                    "content_text": row.get('content', ''),
                    "matched_keywords": row.get('keyword', '')
                },
                "engagement_metrics": {
                    "read_count": 0, # 接口通常不返回阅读量
                    "reply_count": row.get('comment_count', 0),
                    "like_count": row.get('like_count', 0),
                    "share_count": 0
                },
                "user_profile": {
                    "user_id": "", # 接口不返回用户ID
                    "user_name": row.get('author', ''),
                    "followers_count": 0
                },
                "nlp_features": {
                    # 预留给 LLM 分析的空字段
                    "topic_class": "",
                    "causal_direction": "",
                    "entities": []
                }
            }
            nested_records.append(record)

        # 保存 JSON
        json_filename = f"dongfang_llm_ready_{timestamp}.json"
        json_path = os.path.join(self.output_dir, json_filename)
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(nested_records, f, ensure_ascii=False, indent=4)
        
        logger.info(f"✅ LLM 格式 JSON 已保存: {json_path}")

        # === 2. 保存 CSV 备份 (扁平化) ===
        df = pd.DataFrame(results)
        csv_filename = f"dongfang_backup_{timestamp}.csv"
        csv_path = os.path.join(self.output_dir, csv_filename)
        df.to_csv(csv_path, index=False, encoding='utf-8-sig')
        logger.info(f"✅ CSV 备份已保存: {csv_path}")

# ==========================================
# 主执行函数
# ==========================================
def main():
    print("=" * 60)
    print("东方财富爬虫 -> LLM 格式转换一体机")
    print("=" * 60)

    # === 配置 ===
    KEYWORDS = ["布伦特原油", "原油期货", "石油库存"]  # 在这里修改关键词
    MAX_PAGES = 3        # 每个关键词爬取几页
    FETCH_FULL = True    # 是否进入文章详情页抓取全文 (速度较慢但内容完整)
    
    spider = EastMoneySpiderAndConverter(verify_ssl=False)
    
    # 1. 爬取
    raw_data = spider.crawl(KEYWORDS, max_pages=MAX_PAGES, fetch_full=FETCH_FULL)
    
    # 2. 转换并保存
    spider.save_data(raw_data)
    
    print("\n任务全部完成。请检查 data_output 目录。")

if __name__ == "__main__":
    main()