# -*- coding: utf-8 -*-
from DrissionPage import ChromiumPage, ChromiumOptions
from DrissionPage.errors import PageDisconnectedError, ContextLostError
import pandas as pd
import time
import random
import re
import os
import json
from datetime import datetime

# ==========================================
# Part 1: 数据转换与清洗逻辑 (原 Transfer 脚本)
# ==========================================

def determine_source(row):
    """根据URL或内容判断数据来源"""
    url = str(row.get('url', '')).lower()
    content = str(row.get('content', ''))
    
    if 'xueqiu.com' in url or '雪球' in content:
        return 'xueqiu'
    elif 'eastmoney.com' in url or '东方财富' in content:
        return 'dongfang'
    else:
        return 'mixed'

def extract_author_with_regex(content):
    """
    使用正则表达式提取作者
    能够处理：'作者：XXX'、'作者\n：XXX'、'作者 : XXX' 等各种情况
    """
    content = str(content)
    pattern = r"作者\s*[:：]\s*(.*?)(?=[，,\n（\(]|$)"
    match = re.search(pattern, content)
    if match:
        return match.group(1).strip()
    return ""

def process_csv_to_json(input_file):
    """读取CSV并转换为LLM专用JSON格式"""
    if not os.path.exists(input_file):
        print(f"⚠️ 文件不存在，跳过转换: {input_file}")
        return

    print(f"🔄 正在将 {input_file} 转换为 LLM JSON 格式...")
    
    # 1. 读取数据
    try:
        df = pd.read_csv(input_file, encoding='utf-8-sig')
    except UnicodeDecodeError:
        print("   ⚠️ UTF-8 读取失败，尝试 GBK...")
        df = pd.read_csv(input_file, encoding='gbk')
    except Exception as e:
        print(f"   ❌ 读取错误: {e}")
        return

    # 2. 基础清洗
    df = df.fillna("") 
    if 'date' in df.columns:
        df['date'] = df['date'].astype(str)

    # 3. 构建 JSON 结构
    nested_records = []
    base_name = os.path.splitext(os.path.basename(input_file))[0]
    
    for index, row in df.iterrows():
        source_platform = determine_source(row)
        extracted_author = extract_author_with_regex(row.get('content', ''))
        
        original_user_name = str(row.get('user_name', '')).strip()
        final_user_name = original_user_name if original_user_name else extracted_author

        record = {
            "metadata": {
                "source_platform": source_platform,
                "crawl_timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "original_row_id": index,
                "url": row.get('url', '')
            },
            "basic_info": {
                "id": f"{source_platform}_{index}_{datetime.now().strftime('%f')}",
                "publish_time": row.get('date', ''),
                "title": row.get('title', '无标题'),
                "content_text": row.get('content', '')
            },
            "user_profile": {
                "user_name": final_user_name,
                "user_id": str(row.get('user_id', '')),
            },
            "nlp_features": {
                "topic_class": "",
                "sentiment": "",
                "summary": ""
            }
        }
        nested_records.append(record)

    # 4. 保存文件
    nested_json_path = f"{base_name}_llm_ready.json"
    with open(nested_json_path, 'w', encoding='utf-8') as f:
        json.dump(nested_records, f, ensure_ascii=False, indent=4)
    
    print(f"✅ 转换完成! JSON 已保存至: {nested_json_path}")


# ==========================================
# Part 2: 爬虫核心逻辑 (原 Crawler 脚本)
# ==========================================

class XueqiuFinalCrawler:
    def __init__(self):
        co = ChromiumOptions()
        # 请根据实际情况修改路径
        co.set_browser_path("/snap/bin/chromium") 
        co.headless(False)
        co.set_local_port(9332)
        co.set_argument('--no-sandbox')
        co.set_argument('--disable-dev-shm-usage')
        co.set_argument('--blink-settings=imagesEnabled=false')
        
        profile_path = os.path.join(os.getcwd(), 'chrome_profile')
        co.set_user_data_path(profile_path)

        try:
            self.page = ChromiumPage(addr_or_opts=co)
            self.check_login()
        except Exception as e:
            print(f"❌ 启动失败: {e}")
            raise

    def check_login(self):
        print("正在检查登录状态...")
        self.page.get('https://xueqiu.com/')
        time.sleep(3)
        if not (self.page.ele('.nav__user', timeout=5) or self.page.ele('.nav__logo', timeout=5)):
            print("\n🔴 请扫码登录，完成后按回车...")
            input() 
            self.page.refresh()
        print("✅ 登录确认。")

    def handle_slider(self, tab):
        """自动处理滑块验证"""
        if not ("Access Verification" in tab.html or "slide to verify" in tab.html):
            return False

        print("\n    🤖 [触发验证] 检测到滑块，开始自动处理...")
        time.sleep(1.5)

        try:
            slider_btn = tab.ele('#nc_1_n1z', timeout=3)
            if not slider_btn:
                slider_btn = tab.ele('.nc_iconfont.btn_slide', timeout=2)

            if slider_btn:
                print("       -> 正在模拟鼠标拖动...")
                slider_btn.drag(350, 0, duration=random.uniform(1.2, 2.0))
                time.sleep(3)
                if "Access Verification" not in tab.html:
                    print("       ✅ 验证成功！")
                    return True
                else:
                    print("       ⚠️ 验证未通过，尝试刷新...")
                    tab.refresh()
                    time.sleep(3)
                    return False 
        except Exception:
            pass
        return False

    def parse_raw_time(self, text):
        if not text: return None
        try:
            match = re.search(r'(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2})', text)
            if match: return datetime.strptime(match.group(1), "%Y-%m-%d %H:%M")
            match_date = re.search(r'(\d{4}-\d{2}-\d{2})', text)
            if match_date: return datetime.strptime(match_date.group(1), "%Y-%m-%d")
            match_short = re.search(r'(?<!\d-)(\d{2}-\d{2}\s+\d{2}:\d{2})', text)
            if match_short:
                return datetime.strptime(f"{datetime.now().year}-{match_short.group(1)}", "%Y-%m-%d %H:%M")
            return None
        except: return None

    def process_one_link(self, tab, url, start_dt, end_dt):
        """详情页处理：返回 dict 数据，或者返回 'FATAL' 表示严重风控需退出"""
        try:
            tab.get(url)
            time.sleep(random.uniform(2.0, 3.5))
            
            # 处理滑块
            self.handle_slider(tab)
            
            # === 405 熔断机制 ===
            if "405" in tab.title or "Security" in tab.title:
                print(f"\n    🛑 [严重风控] 页面被 405 拦截！")
                print(f"       尝试暂停 60 秒等待解封...")
                time.sleep(60)
                
                tab.refresh()
                time.sleep(5)
                self.handle_slider(tab)
                
                if "405" in tab.title:
                    print("       ❌ 解封失败。触发断点保护，准备退出程序。")
                    return "FATAL" 
            # ==================

            post_dt = None
            try:
                meta = tab.ele('xpath://meta[@property="article:published_time"]', timeout=0.5)
                if meta: post_dt = self.parse_raw_time(meta.attr('content').replace('T', ' '))
            except: pass
            
            if not post_dt:
                try: post_dt = self.parse_raw_time(tab.ele('.article__bd__info', timeout=0.5).text)
                except: pass
            
            if not post_dt:
                try: post_dt = self.parse_raw_time(tab.ele('tag:body').text[:1000])
                except: pass

            if not post_dt: return None
            if post_dt > end_dt or post_dt < start_dt: return None
            
            title = "无标题"
            content_text = ""
            try:
                t = tab.ele('.article__bd__title') or tab.ele('title')
                if t: title = t.text.strip()
                c = tab.ele('.article__bd__detail') or tab.ele('.status-content')
                if c: content_text = c.text
            except: pass

            return {
                "date": post_dt.strftime('%Y-%m-%d %H:%M'),
                "title": title,
                "content": content_text[:5000],
                "url": url
            }
        except Exception: return None

    def crawl(self, keyword, start_date, end_date, max_scrolls=100, skip_scrolls=10):
        start_dt = datetime.strptime(start_date, "%Y-%m-%d")
        end_dt_obj = datetime.strptime(end_date, "%Y-%m-%d")
        end_dt = end_dt_obj.replace(hour=23, minute=59, second=59)
        
        print(f"🎯 启动任务: {keyword} ({start_date} ~ {end_date})")
        
        filename = f"xueqiu_{keyword}2025.csv"
        processed_urls = set()
        
        if os.path.exists(filename):
            try:
                df_exist = pd.read_csv(filename, usecols=['url'])
                processed_urls = set(df_exist['url'].tolist())
                print(f"📖 检测到历史文件，已加载 {len(processed_urls)} 条已抓取记录。")
            except Exception as e:
                print(f"⚠️ 读取历史文件失败: {e}")
        else:
            print(f"🆕 将创建新文件: {filename}")

        self.page.get(f"https://xueqiu.com/k?q={keyword}&sort=time&source=status")
        time.sleep(5)
        self.handle_slider(self.page)
        
        search_tab = self.page.get_tab()
        detail_tab = None 
        scroll_count = 0
        
        try:
            while scroll_count < max_scrolls:
                scroll_count += 1
                try: self.page.set.tab_to_front(search_tab)
                except: pass
                self.handle_slider(search_tab)
                
                if scroll_count <= skip_scrolls:
                    print(f"🔄 [第 {scroll_count} 次] 快速略过...")
                    search_tab.scroll.to_bottom()
                    time.sleep(1.5)
                    continue
                
                print(f"\n🔍 [第 {scroll_count} 次] 分析列表...", end="\n")
                
                link_eles = search_tab.eles('tag:a', timeout=3)
                valid_tasks = []
                cnt_too_new = 0
                cnt_too_old = 0
                cnt_skip_exist = 0
                
                for link in link_eles:
                    try:
                        href = link.attr('href')
                        if not href: continue
                        
                        is_valid = False
                        if re.search(r'/(status|article|P)/\d+', href): is_valid = True
                        elif re.search(r'/\d+/\d+$', href): is_valid = True
                        if not is_valid: continue
                        
                        full_url = href if href.startswith('http') else "https://xueqiu.com" + href
                        
                        if full_url in processed_urls: 
                            cnt_skip_exist += 1
                            continue

                        pre_date = None
                        try:
                            context_text = link.parent(4).text 
                            pre_date = self.parse_raw_time(context_text)
                        except: pass
                        
                        if pre_date:
                            if pre_date > end_dt:
                                cnt_too_new += 1
                                processed_urls.add(full_url)
                                continue
                            if pre_date < start_dt:
                                cnt_too_old += 1
                                processed_urls.add(full_url)
                                continue
                        
                        if full_url not in processed_urls:
                            processed_urls.add(full_url)
                            valid_tasks.append(full_url)
                    except: continue

                print(f"    📊 分析: 新跳过 {cnt_too_new} | 旧跳过 {cnt_too_old} | ♻️ 已存跳过 {cnt_skip_exist} | ✅ 待抓 {len(valid_tasks)}")

                if not valid_tasks:
                    if cnt_too_new > 0: print("    (太新，下滑...)")
                    elif cnt_skip_exist > 0: print("    (本页大多已抓取，下滑...)")
                    else: print("    (无任务，下滑...)")
                    search_tab.scroll.to_bottom()
                    time.sleep(2)
                    continue

                if detail_tab is None:
                    try: detail_tab = self.page.new_tab(); time.sleep(0.5); self.page.set.tab_to_front(search_tab)
                    except: pass

                hit_count = 0
                for i, task_url in enumerate(valid_tasks):
                    print(f"    ⏳ [{i+1}/{len(valid_tasks)}] ...", end="\r")
                    try:
                        result = self.process_one_link(detail_tab, task_url, start_dt, end_dt)
                        
                        if result == "FATAL":
                            print(f"\n\n🛑 检测到严重风控信号，为保护进度，程序将立即退出。")
                            if detail_tab: detail_tab.close()
                            return filename # 返回文件名供后续处理
                        
                        if result:
                            hit_count += 1
                            print(f"    ✅ 录入: {result['date']} | {result['title'][:10]}...")
                            header = not os.path.exists(filename)
                            pd.DataFrame([result]).to_csv(filename, mode='a', header=header, index=False, encoding='utf-8-sig')
                    except (PageDisconnectedError, ContextLostError):
                        detail_tab = None; time.sleep(2)
                        try: detail_tab = self.page.new_tab()
                        except: pass
                    except Exception: pass
                
                print(f"\n    🎉 本轮入库 {hit_count} 条。")
                try: self.page.set.tab_to_front(search_tab)
                except: pass
                search_tab.scroll.to_bottom()
                time.sleep(random.uniform(3, 5))

        except KeyboardInterrupt:
            print("\n🛑 用户停止")
        finally:
            if detail_tab:
                try: detail_tab.close()
                except: pass
            print(f"📂 任务结束: {filename}")
        
        return filename

# ==========================================
# Part 3: 主执行逻辑 (多关键词支持)
# ==========================================

if __name__ == "__main__":
    
    # 1. 定义要爬取的关键词列表
    keywords_to_crawl = [
        "PTA沥青", 
        "原油", 
        "聚酯瓶片"
    ]
    
    # 2. 设置时间范围和爬取深度
    START_DATE = "2025-03-02"
    END_DATE = "2026-01-20"
    MAX_SCROLLS = 200
    SKIP_SCROLLS = 0

    # 3. 初始化爬虫（只启动一次浏览器）
    try:
        crawler = XueqiuFinalCrawler()
        
        for kw in keywords_to_crawl:
            print(f"\n\n{'='*40}")
            print(f"🚀 开始处理关键词: 【{kw}】")
            print(f"{'='*40}")
            
            # Step 1: 执行爬取，返回生成的 CSV 文件名
            csv_filename = crawler.crawl(
                keyword=kw, 
                start_date=START_DATE, 
                end_date=END_DATE, 
                max_scrolls=MAX_SCROLLS, 
                skip_scrolls=SKIP_SCROLLS
            )
            
            # Step 2: 立即进行格式转换
            if csv_filename and os.path.exists(csv_filename):
                process_csv_to_json(csv_filename)
            else:
                print(f"⚠️ 未找到输出文件 {csv_filename}，跳过转换。")
                
            print(f"🏁 关键词 【{kw}】 处理完毕。")
            time.sleep(5) # 关键词之间稍微休息一下
            
    except Exception as e:
        print(f"❌ 程序发生严重错误: {e}")