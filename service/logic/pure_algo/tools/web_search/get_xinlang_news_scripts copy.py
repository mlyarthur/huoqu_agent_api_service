import requests
from bs4 import BeautifulSoup
import re
import time
from datetime import datetime
from urllib.parse import quote, urlparse

# 这些站点需要 JS 渲染或强反爬，正文抓取会失败，只保留摘要
_JS_HEAVY_DOMAINS = {
    'zhihu.com', 'weibo.com', 'douyin.com', 'bilibili.com',
    'xiaohongshu.com', 'tiktok.com', 'instagram.com',
    'twitter.com', 'x.com', 'facebook.com',
}

_MIN_CONTENT_LEN = 100   # 正文长度低于此视为无效
_MAX_CONTENT_LEN = 800   # 每条新闻正文展示上限（字符）

# 自适应时间窗口：依次尝试，直到找到匹配结果
_TIME_WINDOWS = [
    (1,   "今天"),
    (30,  "近 30 天"),
    (180, "近 6 个月"),
]

# 软匹配最低 n-gram 覆盖率（0~1），低于此视为无关
_MIN_SOFT_SCORE = 0.25

_HEADERS = {
    'User-Agent': (
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
        'AppleWebKit/537.36 (KHTML, like Gecko) '
        'Chrome/124.0.0.0 Safari/537.36'
    ),
    'Accept': 'text/html,application/xhtml+xml,application/xhtml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
    'Accept-Encoding': 'gzip, deflate',
    'Connection': 'keep-alive',
}


# ---------------------------------------------------------------------------
# 工具函数
# ---------------------------------------------------------------------------

def _is_js_heavy(url):
    try:
        host = urlparse(url).netloc.lower().lstrip('www.')
        return any(host == d or host.endswith('.' + d) for d in _JS_HEAVY_DOMAINS)
    except Exception:
        return False


def _parse_days_ago(source_time_str):
    """
    将新浪新闻的时间字符串解析为"距今天数"（浮点）。
    典型格式：
      "新华网   3分钟前"  →  0.002
      "环球网   5小时前"  →  0.208
      "央视网   昨天"     →  1.0
      "新浪财经  3天前"   →  3.0
      "新浪   2026-02-20" →  10.x
    无法解析返回 None（视为不限时间）。
    """
    if not source_time_str:
        return None
    for token in source_time_str.split():
        m = re.match(r'^(\d+)分钟前$', token)
        if m:
            return int(m.group(1)) / (24 * 60)
        m = re.match(r'^(\d+)小时前$', token)
        if m:
            return int(m.group(1)) / 24
        m = re.match(r'^(\d+)天前$', token)
        if m:
            return int(m.group(1))
        if token == '昨天':
            return 1.0
        m = re.match(r'^(\d{4})-(\d{2})-(\d{2})$', token)
        if m:
            pub = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            delta = datetime.now() - pub
            return delta.days + delta.seconds / 86400
    return None


def _compute_scores(keyword, title, snippet):
    """
    返回 (hard_score, soft_score)。

    硬匹配（hard_score）：关键词整体或其空格子词在标题/摘要中精确出现。
      标题权重 3×，摘要权重 1×。

    软匹配（soft_score）：将关键词切成长度 2~4 的字符 n-gram，
      计算在"标题+摘要"中出现的 n-gram 比例（0~1）。
      例："杭州市食品安全" → n-gram 包含"杭州""食品""安全""杭州市""食品安全"等，
      标题"杭州市的食品安全问题"可覆盖其中大多数 → 高软分。

    两者均为 0 则视为无关。
    """
    kw = keyword.lower().strip()
    title_l = title.lower()
    snip_l = snippet.lower()
    combined = title_l + ' ' + snip_l

    # ── 硬匹配 ────────────────────────────────────────────────────────────
    hard = title_l.count(kw) * 3 + snip_l.count(kw)
    for token in kw.split():
        if len(token) >= 2:
            hard += title_l.count(token) * 2 + snip_l.count(token) * 0.5

    # ── 软匹配：字符级 n-gram 覆盖率 ──────────────────────────────────────
    ngrams = set()
    for n in range(2, min(len(kw) + 1, 5)):   # n = 2, 3, 4
        for i in range(len(kw) - n + 1):
            ngrams.add(kw[i:i + n])
    soft = sum(1 for ng in ngrams if ng in combined) / len(ngrams) if ngrams else 0.0

    return hard, soft


def _filter_and_rank(raw_items, keyword, max_days):
    """
    筛选时间窗口内的新闻，要求硬匹配 > 0 或软匹配 >= _MIN_SOFT_SCORE。
    排序规则：硬匹配结果优先（按硬分降序），其次软匹配结果（按软分降序）。
    """
    hard_group = []
    soft_group = []

    for item in raw_items:
        days = _parse_days_ago(item['source_time'])
        if days is not None and days > max_days:
            continue

        hard, soft = _compute_scores(keyword, item['title'], item['snippet'])
        item['days_ago'] = days if days is not None else 0
        item['hard_score'] = hard
        item['soft_score'] = soft

        if hard > 0:
            hard_group.append(item)
        elif soft >= _MIN_SOFT_SCORE:
            soft_group.append(item)

    hard_group.sort(key=lambda x: x['hard_score'], reverse=True)
    soft_group.sort(key=lambda x: x['soft_score'], reverse=True)
    return hard_group + soft_group


def _fetch_article_content(url, timeout=10):
    """
    抓取新闻原文正文，过滤导航/广告噪音，返回清理后的字符串（失败返回空串）。
    """
    try:
        resp = requests.get(url, headers=_HEADERS, timeout=timeout, allow_redirects=True)
        encoding = resp.apparent_encoding or 'utf-8'
        if encoding.lower() in ('ascii', 'windows-1252'):
            encoding = 'utf-8'
        resp.encoding = encoding

        soup = BeautifulSoup(resp.text, 'html.parser')
        for tag in soup(['script', 'style', 'nav', 'footer', 'header',
                         'aside', 'noscript', 'iframe', 'form', 'button',
                         'meta', 'link', 'figure', 'figcaption']):
            tag.decompose()

        selectors = [
            'article', '[role="main"]', 'main',
            '.article-content', '.article_content', '#article-content',
            '.detail-content', '#detail-content',
            '.news-content', '.news_content', '.newsContent',
            '.post-content', '.entry-content',
            '.content-main', '#content-main',
            '#content', '.content',
            '.text-content', '#text', '.detail', '.body',
        ]
        content = ''
        for sel in selectors:
            elem = soup.select_one(sel)
            if elem:
                text = elem.get_text(separator='\n', strip=True)
                if len(text) > 150:
                    content = text
                    break

        if not content:
            paras = [p.get_text(strip=True) for p in soup.find_all('p')
                     if len(p.get_text(strip=True)) > 30]
            content = '\n'.join(paras)

        if not content:
            body = soup.find('body')
            content = body.get_text(separator='\n', strip=True) if body else ''

        content = re.sub(r'[ \t]{2,}', ' ', content)
        content = re.sub(r'\n{3,}', '\n\n', content)
        return content.strip()
    except Exception:
        return ''


def _parse_sina_news(soup):
    """解析新浪新闻搜索结果页，返回 dict 列表。"""
    items = []
    seen_urls = set()

    for card in soup.find_all('div', class_='box-result'):
        first_h2 = card.find('h2')
        if not first_h2:
            continue
        a_tag = first_h2.find('a', href=True)
        if not a_tag:
            continue

        title = a_tag.get_text(strip=True)
        url = a_tag['href']
        if not url.startswith('http') or url in seen_urls:
            continue

        snippet_tag = card.select_one('div.r-info p.content')
        snippet = snippet_tag.get_text(strip=True) if snippet_tag else ''

        time_tag = card.select_one('span.fgray_time')
        source_time = time_tag.get_text(strip=True) if time_tag else ''

        seen_urls.add(url)
        items.append({
            'title': title,
            'url': url,
            'snippet': snippet,
            'source_time': source_time,
        })

    return items


# ---------------------------------------------------------------------------
# 主接口
# ---------------------------------------------------------------------------

def get_bing_news(keyword, max_results=3, fetch_full_content=True,
                  max_content_len=_MAX_CONTENT_LEN, timeout=10):
    """
    自适应时间窗口搜索新闻，优先返回当天最相关结果：
      1. 先在「今天」内找与关键词匹配的新闻；
      2. 今天无匹配则扩展到「近 30 天」；
      3. 30 天内仍无匹配则告知未找到。
    底层使用新浪新闻搜索（相关度排序召回），客户端完成时效过滤与二次排序。

    参数:
        keyword:            搜索关键词
        max_results:        最多返回条数（默认 3）
        fetch_full_content: 是否抓取原文正文（默认 True）
        max_content_len:    每条新闻正文展示的最大字符数（默认 800）
        timeout:            单次请求超时秒数
    """
    try:
        # 相关度排序，多取结果供筛选
        search_url = (
            f"https://search.sina.com.cn/"
            f"?q={quote(keyword)}&c=news&count=20&ie=utf-8"
        )
        resp = requests.get(search_url, headers=_HEADERS, timeout=timeout)
        resp.encoding = 'utf-8'

        soup = BeautifulSoup(resp.text, 'html.parser')
        raw_items = _parse_sina_news(soup)

        if not raw_items:
            return f"未找到关于「{keyword}」的新闻，请检查网络或尝试其他关键词。"

        # ── 自适应时间窗口：依次尝试，找到有匹配的窗口即停止 ────────────────
        candidates = []
        window_label = ''
        for max_days, label in _TIME_WINDOWS:
            candidates = _filter_and_rank(raw_items, keyword, max_days)
            if candidates:
                window_label = label
                break

        if not candidates:
            return (f"未找到「{keyword}」近 6 个月内的相关新闻，"
                    "该话题可能报道较少，建议换用更宽泛的关键词。")

        # ── 格式化输出 ────────────────────────────────────────────────────
        output_lines = [f"新闻搜索：{keyword}（{window_label} · 按相关度排序）\n"]
        fetched = 0

        for item in candidates:
            if fetched >= max_results:
                break

            title       = item['title']
            url         = item['url']
            snippet     = item['snippet']
            source_time = item['source_time']

            match_tag = '精确匹配' if item['hard_score'] > 0 else '相关匹配'
            output_lines.append('=' * 60)
            output_lines.append(f"新闻 {fetched + 1}  [{match_tag}]  |  {title}")
            if source_time:
                output_lines.append(f"来源/时间: {source_time}")
            output_lines.append(f"链接: {url}")

            content_added = False
            if fetch_full_content and not _is_js_heavy(url):
                raw_content = _fetch_article_content(url, timeout)
                if len(raw_content) >= _MIN_CONTENT_LEN:
                    display = raw_content[:max_content_len]
                    if len(raw_content) > max_content_len:
                        display += '...'
                    output_lines.append(f"\n{display}")
                    content_added = True

            if not content_added:
                if snippet:
                    output_lines.append(f"\n[摘要] {snippet}")
                else:
                    output_lines = output_lines[:-(3 + bool(source_time))]
                    continue

            fetched += 1
            time.sleep(0.3)

        if fetched == 0:
            return "搜索到新闻链接，但无法获取任何内容（可能被拦截或需要登录）。"

        output_lines.append('=' * 60)
        output_lines.append(f"共返回 {fetched} 条新闻结果。")
        return '\n'.join(output_lines)

    except Exception as e:
        return f"新闻搜索出错: {str(e)}"


# 向后兼容别名
def get_web_search_with_full_content(keyword, max_results=3, timeout=10):
    return get_bing_news(keyword, max_results=max_results, timeout=timeout)


if __name__ == "__main__":
    result = get_bing_news("杭州市食品安全", max_results=3)
    print(result)
