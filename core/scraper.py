from __future__ import annotations

import random
import re
import time
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

import requests
from bs4 import BeautifulSoup

from core.sales_estimator import parse_bought_past_month


USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
]

KEEPA_DOMAIN_MAP = {
    "amazon.com": 1,
    "amazon.co.uk": 2,
    "amazon.de": 3,
    "amazon.fr": 4,
    "amazon.co.jp": 5,
    "amazon.ca": 6,
    "amazon.it": 8,
    "amazon.es": 9,
}


def _parse_number(text: Optional[str]) -> Optional[float]:
    if not text:
        return None
    cleaned = re.sub(r"[^\d.]", "", text.replace(",", ""))
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _build_page_url(base_url: str, page: int) -> str:
    if page <= 1:
        return base_url
    parsed = urlparse(base_url)
    qs = parse_qs(parsed.query)
    if "/zgbs/" in parsed.path or "/new-releases/" in parsed.path or "/movers-and-shakers/" in parsed.path:
        qs["pg"] = [str(page)]
    else:
        qs["page"] = [str(page)]
    new_query = urlencode(qs, doseq=True)
    return urlunparse(parsed._replace(query=new_query))


def parse_amazon_category_html(html: str, base_url: str = "https://www.amazon.com") -> List[Dict[str, Any]]:
    """解析亚马逊搜索结果页 / Best Sellers 类目页 HTML。"""
    soup = BeautifulSoup(html, "html.parser")
    parsed_base = urlparse(base_url)
    origin = f"{parsed_base.scheme or 'https'}://{parsed_base.netloc or 'www.amazon.com'}"
    marketplace = (parsed_base.netloc or "www.amazon.com").replace("www.", "")

    products: List[Dict[str, Any]] = []
    seen_asins = set()

    # 1. 搜索结果页 / 类目节点搜索页
    search_cards = soup.select('div[data-component-type="s-search-result"][data-asin]')
    for card in search_cards:
        asin = (card.get("data-asin") or "").strip().upper()
        if len(asin) != 10 or asin in seen_asins:
            continue
        seen_asins.add(asin)

        title_el = card.select_one("h2 a span, h2 span")
        title = title_el.get_text(strip=True) if title_el else ""
        if not title:
            continue

        link_el = card.select_one('h2 a, a.a-link-normal[href*="/dp/"]')
        href = link_el.get("href") if link_el else f"/dp/{asin}"
        url = href if href.startswith("http") else f"{origin}{href}"

        price = None
        offscreen = card.select_one(".a-price .a-offscreen")
        if offscreen:
            price = _parse_number(offscreen.get_text(strip=True))
        else:
            whole = card.select_one(".a-price-whole")
            frac = card.select_one(".a-price-fraction")
            if whole:
                price = _parse_number(whole.get_text(strip=True) + "." + (frac.get_text(strip=True) if frac else "00"))

        rating = None
        rating_el = card.select_one('[aria-label*="out of 5"], [aria-label*="颗星"], .a-icon-alt')
        if rating_el:
            r_text = rating_el.get("aria-label") or rating_el.get_text(strip=True)
            m = re.search(r"(\d+(?:\.\d+)?)", r_text)
            if m:
                rating = float(m.group(1))

        reviews = None
        rev_el = card.select_one('a[href*="#customerReviews"] span, span[aria-label*="ratings"], .s-underline-text')
        if rev_el:
            rev_num = _parse_number(rev_el.get_text(strip=True))
            if rev_num is not None:
                reviews = int(round(rev_num))

        card_text = card.get_text(" ", strip=True)
        monthly_sales = parse_bought_past_month(card_text)

        img_el = card.select_one("img.s-image")
        image_url = img_el.get("src") if img_el else ""

        products.append({
            "asin": asin,
            "title": title,
            "marketplace": marketplace,
            "price": price,
            "rating": rating,
            "reviews": reviews,
            "bsr_rank": None,
            "monthly_sales": monthly_sales,
            "sales_source": "官方月销标签" if monthly_sales is not None else "",
            "url": url,
            "image_url": image_url,
        })

    # 2. Best Sellers / New Releases 榜单页
    zg_cards = soup.select("div.zg-grid-general-faceout, div[id^='gridItemRoot']")
    for idx, card in enumerate(zg_cards, start=1):
        asin_el = card.select_one("[data-asin]")
        asin = (asin_el.get("data-asin") if asin_el else card.get("data-asin") or "").strip().upper()
        if not asin:
            link = card.select_one('a[href*="/dp/"]')
            if link:
                m = re.search(r"/dp/([A-Z0-9]{10})", link.get("href", ""), re.IGNORECASE)
                if m:
                    asin = m.group(1).upper()
        if len(asin) != 10 or asin in seen_asins:
            continue
        seen_asins.add(asin)

        # 标题
        title_el = card.select_one("div._cDEzb_p13n-sc-css-line-clamp-3_g3dy1, a.a-link-normal span div, img[alt]")
        title = ""
        if title_el:
            title = title_el.get("alt") if title_el.name == "img" else title_el.get_text(strip=True)
        if not title:
            continue

        link_el = card.select_one('a[href*="/dp/"]')
        href = link_el.get("href") if link_el else f"/dp/{asin}"
        url = href if href.startswith("http") else f"{origin}{href}"

        # BSR 排名
        rank_el = card.select_one("span.zg-bdg-text")
        bsr_rank = None
        if rank_el:
            r_num = _parse_number(rank_el.get_text(strip=True))
            if r_num:
                bsr_rank = int(r_num)
        if bsr_rank is None:
            bsr_rank = idx

        # 价格
        price = None
        price_el = card.select_one("span._cDEzb_p13n-sc-price_3mJ9Z, span.p13n-sc-price, .a-price .a-offscreen")
        if price_el:
            price = _parse_number(price_el.get_text(strip=True))

        # 评分与评论
        rating = None
        rating_el = card.select_one(".a-icon-alt")
        if rating_el:
            m = re.search(r"(\d+(?:\.\d+)?)", rating_el.get_text(strip=True))
            if m:
                rating = float(m.group(1))

        reviews = None
        rev_el = card.select_one('a[href*="product-reviews"] span, .a-size-small')
        if rev_el:
            rev_num = _parse_number(rev_el.get_text(strip=True))
            if rev_num is not None:
                reviews = int(round(rev_num))

        card_text = card.get_text(" ", strip=True)
        monthly_sales = parse_bought_past_month(card_text)

        img_el = card.select_one("img")
        image_url = img_el.get("src") if img_el else ""

        products.append({
            "asin": asin,
            "title": title,
            "marketplace": marketplace,
            "price": price,
            "rating": rating,
            "reviews": reviews,
            "bsr_rank": bsr_rank,
            "monthly_sales": monthly_sales,
            "sales_source": "官方月销标签" if monthly_sales is not None else "",
            "url": url,
            "image_url": image_url,
        })

    return products


class AmazonCategoryScraper:
    """联网抓取指定亚马逊精确类目页（支持多页与代理）。"""

    def __init__(self, proxy_url: Optional[str] = None, timeout: int = 20):
        self.session = requests.Session()
        self.timeout = timeout
        if proxy_url and proxy_url.strip():
            p = proxy_url.strip()
            self.session.proxies.update({"http": p, "https": p})

    def fetch_category(
        self,
        category_url: str,
        max_pages: int = 2,
        delay_sec: float = 1.5,
    ) -> Dict[str, Any]:
        all_products: List[Dict[str, Any]] = []
        seen_asins = set()
        warnings: List[str] = []

        for page in range(1, max(1, min(max_pages, 10)) + 1):
            url = _build_page_url(category_url, page)
            headers = {
                "User-Agent": random.choice(USER_AGENTS),
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8",
                "Accept-Encoding": "gzip, deflate, br",
                "Connection": "keep-alive",
            }
            resp = self.session.get(url, headers=headers, timeout=self.timeout)
            if resp.status_code == 503 or "Robot Check" in resp.text or "validateCaptcha" in resp.text:
                warnings.append(f"第 {page} 页触发了亚马逊反爬/验证码拦截（建议配置代理 IP 或改用 Keepa API 模式）。")
                break
            if resp.status_code != 200:
                warnings.append(f"第 {page} 页请求返回状态码 {resp.status_code}。")
                break

            page_items = parse_amazon_category_html(resp.text, base_url=url)
            if not page_items:
                warnings.append(f"第 {page} 页未解析到商品（可能已到末页或页面结构变化）。")
                break

            for item in page_items:
                if item["asin"] not in seen_asins:
                    seen_asins.add(item["asin"])
                    all_products.append(item)

            if page < max_pages:
                time.sleep(max(0.5, delay_sec))

        return {"products": all_products, "warnings": warnings}


class KeepaCategoryFetcher:
    """Keepa API 精确类目与近 N 天销量获取模式。"""

    def __init__(self, api_key: str):
        self.api_key = api_key.strip()

    def fetch_category(
        self,
        domain_host: str,
        category_id: int,
        per_page: int = 30,
    ) -> Dict[str, Any]:
        domain_id = KEEPA_DOMAIN_MAP.get(domain_host.replace("www.", ""), 1)
        query_url = "https://api.keepa.com/query"
        selection = {
            "rootCategory": int(category_id),
            "sort": [["current_SALES", "asc"]],
            "perPage": min(max(10, per_page), 100),
            "page": 0,
        }
        import json as _json
        r = requests.get(
            query_url,
            params={
                "key": self.api_key,
                "domain": domain_id,
                "selection": _json.dumps(selection),
            },
            timeout=25,
        )
        r.raise_for_status()
        data = r.json()
        asin_list = data.get("asinList") or []
        if not asin_list:
            return {"products": [], "warnings": ["Keepa 未返回该类目下的 ASIN。"]}

        prod_url = "https://api.keepa.com/product"
        pr = requests.get(
            prod_url,
            params={
                "key": self.api_key,
                "domain": domain_id,
                "asin": ",".join(asin_list[:50]),
                "stats": 30,
            },
            timeout=30,
        )
        pr.raise_for_status()
        pdata = pr.json()
        products: List[Dict[str, Any]] = []
        for p in pdata.get("products", []):
            asin = p.get("asin")
            stats = p.get("stats") or {}
            current = stats.get("current") or []
            # Keepa current[1]=Amazon price (cents), current[18]=BuyBox/New, current[3]=SalesRank, current[16]=Rating*10, current[17]=Reviews
            price_cents = current[18] if len(current) > 18 and current[18] > 0 else (current[1] if len(current) > 1 and current[1] > 0 else None)
            price = round(price_cents / 100.0, 2) if price_cents else None
            bsr_rank = current[3] if len(current) > 3 and current[3] > 0 else None
            rating = round(current[16] / 10.0, 1) if len(current) > 16 and current[16] > 0 else None
            reviews = current[17] if len(current) > 17 and current[17] >= 0 else None
            monthly_bought = p.get("monthlySold")
            drops_30 = stats.get("salesRankDrops30")
            monthly_sales = monthly_bought if monthly_bought else (drops_30 if drops_30 and drops_30 > 0 else None)

            products.append({
                "asin": asin,
                "title": p.get("title") or asin,
                "marketplace": domain_host.replace("www.", ""),
                "price": price,
                "rating": rating,
                "reviews": reviews,
                "bsr_rank": bsr_rank,
                "monthly_sales": monthly_sales,
                "sales_source": "Keepa数据",
                "url": f"https://www.{domain_host.replace('www.', '')}/dp/{asin}",
                "image_url": "",
            })

        return {"products": products, "warnings": []}
