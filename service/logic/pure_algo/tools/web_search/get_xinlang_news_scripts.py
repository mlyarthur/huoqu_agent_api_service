import asyncio
import os
import random
from curl_cffi.requests import AsyncSession   # pip install curl-cffi
from bs4 import BeautifulSoup
import re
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

# ---------------------------------------------------------------------------
# 浏览器指纹池（UA + 对应的 Sec-CH-UA / platform 信息）
# ---------------------------------------------------------------------------
_BROWSER_PROFILES = [
    {
        'User-Agent': (
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
            'AppleWebKit/537.36 (KHTML, like Gecko) '
            'Chrome/124.0.0.0 Safari/537.36'
        ),
        'Sec-CH-UA': '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
        'Sec-CH-UA-Platform': '"Windows"',
        'Sec-CH-UA-Mobile': '?0',
    },
    {
        'User-Agent': (
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) '
            'AppleWebKit/537.36 (KHTML, like Gecko) '
            'Chrome/123.0.0.0 Safari/537.36'
        ),
        'Sec-CH-UA': '"Chromium";v="123", "Google Chrome";v="123", "Not-A.Brand";v="99"',
        'Sec-CH-UA-Platform': '"macOS"',
        'Sec-CH-UA-Mobile': '?0',
    },
    {
        'User-Agent': (
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
            'AppleWebKit/537.36 (KHTML, like Gecko) '
            'Chrome/124.0.0.0 Safari/537.36 Edg/124.0.0.0'
        ),
        'Sec-CH-UA': '"Chromium";v="124", "Microsoft Edge";v="124", "Not-A.Brand";v="99"',
        'Sec-CH-UA-Platform': '"Windows"',
        'Sec-CH-UA-Mobile': '?0',
    },
    {
        'User-Agent': (
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) '
            'Gecko/20100101 Firefox/125.0'
        ),
        'Sec-CH-UA': None,
        'Sec-CH-UA-Platform': None,
        'Sec-CH-UA-Mobile': None,
    },
    {
        'User-Agent': (
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4_1) '
            'AppleWebKit/605.1.15 (KHTML, like Gecko) '
            'Version/17.4.1 Safari/605.1.15'
        ),
        'Sec-CH-UA': None,
        'Sec-CH-UA-Platform': None,
        'Sec-CH-UA-Mobile': None,
    },
]

# 搜索引擎 Referer 池，模拟从搜索引擎跳入
_SEARCH_REFERERS = [
    'https://www.baidu.com/',
    'https://www.google.com/',
    'https://cn.bing.com/',
    'https://www.sogou.com/',
]

# curl_cffi 浏览器指纹模拟配置
# 每个值对应 curl_cffi 内置的 TLS+HTTP/2 指纹集，覆盖 JA3/JA4
_IMPERSONATE_PROFILES = [
    'chrome124', 'chrome123', 'chrome120',
    'edge99', 'safari17_2_ios',
]

# IP 轮换代理池
# 通过环境变量配置，格式：逗号分隔的代理 URL，例如：
#   export NEWS_PROXY_POOL="http://user:pass@1.2.3.4:8080,socks5://5.6.7.8:1080"
# 不配置则直连（无 IP 轮换保护）
_PROXY_POOL = [p.strip() for p in os.getenv('NEWS_PROXY_POOL', '').split(',') if p.strip()]


def _build_headers(referer=None, is_navigation=True):
    """
    从浏览器指纹池随机选取一个 profile，组装完整的现代浏览器请求头。
    """
    profile = random.choice(_BROWSER_PROFILES)
    is_firefox_or_safari = profile['Sec-CH-UA'] is None

    headers = {
        'User-Agent': profile['User-Agent'],
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
        'Accept-Language': random.choice([
            'zh-CN,zh;q=0.9,en;q=0.8',
            'zh-CN,zh;q=0.8,zh-TW;q=0.7,en-US;q=0.5,en;q=0.3',
            'zh-CN,zh;q=0.9,en-US;q=0.8,en;q=0.7',
        ]),
        'Accept-Encoding': 'gzip, deflate, br',
        'Connection': 'keep-alive',
        'Upgrade-Insecure-Requests': '1',
        'DNT': random.choice(['1', '1', None]),
    }

    if is_navigation:
        headers.update({
            'Sec-Fetch-Dest': 'document',
            'Sec-Fetch-Mode': 'navigate',
            'Sec-Fetch-Site': 'cross-site' if referer else 'none',
            'Sec-Fetch-User': '?1',
            'Cache-Control': 'max-age=0',
        })

    if not is_firefox_or_safari:
        headers['Sec-CH-UA'] = profile['Sec-CH-UA']
        headers['Sec-CH-UA-Mobile'] = profile['Sec-CH-UA-Mobile']
        headers['Sec-CH-UA-Platform'] = profile['Sec-CH-UA-Platform']

    if referer:
        headers['Referer'] = referer

    return {k: v for k, v in headers.items() if v is not None}


# ---------------------------------------------------------------------------
# 工具函数（纯计算，无 I/O，保持同步）
# ---------------------------------------------------------------------------

def _is_js_heavy(url):
    try:
        host = urlparse(url).netloc.lower().lstrip('www.')
        return any(host == d or host.endswith('.' + d) for d in _JS_HEAVY_DOMAINS)
    except Exception:
        return False


def _parse_days_ago(source_time_str):
    """将新浪新闻的时间字符串解析为"距今天数"（浮点）。"""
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
    """返回 (hard_score, soft_score)。"""
    kw = keyword.lower().strip()
    title_l = title.lower()
    snip_l = snippet.lower()
    combined = title_l + ' ' + snip_l

    hard = title_l.count(kw) * 3 + snip_l.count(kw)
    for token in kw.split():
        if len(token) >= 2:
            hard += title_l.count(token) * 2 + snip_l.count(token) * 0.5

    ngrams = set()
    for n in range(2, min(len(kw) + 1, 5)):
        for i in range(len(kw) - n + 1):
            ngrams.add(kw[i:i + n])
    soft = sum(1 for ng in ngrams if ng in combined) / len(ngrams) if ngrams else 0.0

    return hard, soft


def _filter_and_rank(raw_items, keyword, max_days):
    """筛选时间窗口内的新闻，按硬匹配优先、软匹配次之排序。"""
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


def _extract_content_from_html(html_text):
    """从 HTML 字符串中提取正文（纯 CPU 操作，同步）。"""
    soup = BeautifulSoup(html_text, 'html.parser')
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


# ---------------------------------------------------------------------------
# 异步 I/O 函数
# ---------------------------------------------------------------------------

async def _async_fetch_article_content(session, url, semaphore, search_url=None, start_delay=0.0):
    """
    异步抓取单篇文章正文。
    - semaphore：限制同时在飞的请求数，避免并发风暴。
    - start_delay：各协程按索引错开启动时间，模拟非线性点击行为。
    - 每次请求随机选择 impersonate 指纹 + proxy，避免固定特征。

    【动态渲染说明】
    对于依赖 JS 渲染的页面（_is_js_heavy 返回 True 的域名已过滤），
    aiohttp/curl_cffi 均无法执行 JS，需引入 Playwright 才能完整解决，
    超出本文件范围。当前策略：JS 重站点跳过正文抓取，回退至摘要。
    """
    await asyncio.sleep(start_delay)
    async with semaphore:
        try:
            referer = search_url or random.choice(_SEARCH_REFERERS)
            headers = _build_headers(referer=referer, is_navigation=True)
            impersonate = random.choice(_IMPERSONATE_PROFILES)
            proxy = random.choice(_PROXY_POOL) if _PROXY_POOL else None

            resp = await session.get(
                url,
                headers=headers,
                impersonate=impersonate,
                proxy=proxy,
                allow_redirects=True,
            )
            html_text = resp.text   # curl_cffi 自动处理编码与解压
            return _extract_content_from_html(html_text)
        except Exception:
            return ''


async def get_bing_news(keyword, max_results=3, fetch_full_content=True,
                        max_content_len=_MAX_CONTENT_LEN, timeout=10):
    """
    异步版：自适应时间窗口搜索新闻，优先返回当天最相关结果。

    参数:
        keyword:            搜索关键词
        max_results:        最多返回条数（默认 3）
        fetch_full_content: 是否抓取原文正文（默认 True）
        max_content_len:    每条新闻正文展示的最大字符数（默认 800）
        timeout:            单次请求超时秒数
    """
    try:
        search_url = (
            f"https://search.sina.com.cn/"
            f"?q={quote(keyword)}&c=news&count=20&ie=utf-8"
        )
        search_referer = random.choice(_SEARCH_REFERERS)
        search_headers = _build_headers(referer=search_referer, is_navigation=True)

        search_proxy = random.choice(_PROXY_POOL) if _PROXY_POOL else None
        search_impersonate = random.choice(_IMPERSONATE_PROFILES)

        async with AsyncSession() as session:
            # ── 1. 异步获取搜索结果页 ──────────────────────────────────────
            resp = await session.get(
                search_url,
                headers=search_headers,
                impersonate=search_impersonate,
                proxy=search_proxy,
                allow_redirects=True,
                timeout=timeout,
            )
            html = resp.text

            soup = BeautifulSoup(html, 'html.parser')
            raw_items = _parse_sina_news(soup)

            if not raw_items:
                return f"未找到关于「{keyword}」的新闻，请检查网络或尝试其他关键词。"

            # ── 2. 自适应时间窗口 ──────────────────────────────────────────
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

            top_candidates = candidates[:max_results * 2]

            # ── 3. 限速并发抓取：模拟用户逐条点开，而非瞬时爆发 ────────────
            # semaphore(2)：最多同时 2 个请求在飞，类似用户开 2 个标签页
            # start_delay 按索引线性错开：第 i 条等待 i * (0.5~1.0)s 后才开始
            content_map = {}
            if fetch_full_content:
                urls_to_fetch = [
                    item['url'] for item in top_candidates
                    if not _is_js_heavy(item['url'])
                ]
                semaphore = asyncio.Semaphore(2)

                # 模拟扫完搜索结果列表再开始点击
                await asyncio.sleep(random.uniform(0.8, 1.8))

                tasks = {
                    url: asyncio.create_task(
                        _async_fetch_article_content(
                            session, url, semaphore, search_url,
                            start_delay=i * random.uniform(0.5, 1.0),
                        )
                    )
                    for i, url in enumerate(urls_to_fetch)
                }
                results = await asyncio.gather(*tasks.values(), return_exceptions=True)
                for url, result in zip(tasks.keys(), results):
                    content_map[url] = result if isinstance(result, str) else ''

        # ── 4. 格式化输出 ──────────────────────────────────────────────────
        output_lines = [f"新闻搜索：{keyword}（{window_label} · 按相关度排序）\n"]
        fetched = 0

        for item in top_candidates:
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
                raw_content = content_map.get(url, '')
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

        if fetched == 0:
            return "搜索到新闻链接，但无法获取任何内容（可能被拦截或需要登录）。"

        output_lines.append('=' * 60)
        output_lines.append(f"共返回 {fetched} 条新闻结果。")
        return '\n'.join(output_lines)

    except Exception as e:
        return f"新闻搜索出错: {str(e)}"


# 向后兼容别名
async def get_web_search_with_full_content(keyword, max_results=3, timeout=10):
    return await get_bing_news(keyword, max_results=max_results, timeout=timeout)


if __name__ == "__main__":
    result = asyncio.run(get_bing_news("杭州市食品安全", max_results=3))
    print(result)
