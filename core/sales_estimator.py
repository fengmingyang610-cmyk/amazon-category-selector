from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class FilterCriteria:
    sales_days: int = 7                 # 按近 N 天销量计算
    min_recent_sales: int = 50          # 近 N 天最低销量
    max_recent_sales: Optional[int] = None
    min_price: float = 15.0
    max_price: float = 100.0
    min_rating: float = 4.0
    max_reviews: Optional[int] = 300
    max_bsr: Optional[int] = None
    min_margin_pct: Optional[float] = None
    include_keywords: str = ""
    exclude_keywords: str = ""
    # 利润参数
    referral_rate: float = 15.0
    fba_fee: float = 4.5
    cost_ratio: float = 25.0
    shipping_cost: float = 1.5
    acos_rate: float = 10.0


def parse_bought_past_month(text: str) -> Optional[int]:
    """解析亚马逊页面上的销量标签，如 '500+ bought in past month' / '1.5K+ bought in past month'"""
    if not text:
        return None
    m = re.search(r"([\d,.]+)\s*([KkMm])?\+?\s*bought\s+in\s+past\s+month", text, re.IGNORECASE)
    if not m:
        # 兼容部分中文或简写格式，如 "过去一个月购买了 500+"
        m = re.search(r"(?:过去一个月|past\s+month).*?([\d,.]+)\s*([KkMm])?\+?", text, re.IGNORECASE)
    if not m:
        return None
    num = float(m.group(1).replace(",", ""))
    suffix = (m.group(2) or "").upper()
    if suffix == "K":
        num *= 1000
    elif suffix == "M":
        num *= 1_000_000
    return int(round(num))


def estimate_monthly_sales_from_bsr(bsr_rank: Optional[int]) -> Optional[int]:
    """当页面没有官方月销标签时，基于 BSR 排名的通用经验估算模型（仅作参考）。"""
    if not bsr_rank or bsr_rank <= 0:
        return None
    if bsr_rank <= 10:
        return 6000
    # 幂律衰减近似：Rank 100 ~ 1500/月, Rank 1000 ~ 350/月, Rank 10000 ~ 70/月
    est = 22000 * (bsr_rank ** -0.58)
    return max(1, int(round(est)))


def compute_recent_sales(
    monthly_sales: Optional[int],
    sales_days: int = 7,
) -> Optional[int]:
    """将月销量（或 Keepa 30天销量）按比例折算为近 N 天销量。"""
    if monthly_sales is None or sales_days <= 0:
        return None
    return max(0, int(round(monthly_sales * (sales_days / 30.0))))


def calculate_profit(
    price: Optional[float],
    referral_rate: float = 15.0,
    fba_fee: float = 4.5,
    cost_ratio: float = 25.0,
    shipping_cost: float = 1.5,
    acos_rate: float = 10.0,
) -> Dict[str, Optional[float]]:
    if price is None or price <= 0:
        return {
            "net_profit": None,
            "margin_pct": None,
            "roi_pct": None,
            "break_even_acos": None,
        }
    product_cost = price * (cost_ratio / 100.0)
    referral_fee = price * (referral_rate / 100.0)
    ad_cost = price * (acos_rate / 100.0)
    total_cost = product_cost + shipping_cost + referral_fee + fba_fee + ad_cost
    net_profit = price - total_cost
    margin_pct = (net_profit / price) * 100.0
    invest = product_cost + shipping_cost
    roi_pct = (net_profit / invest) * 100.0 if invest > 0 else 0.0
    be_acos = ((price - product_cost - shipping_cost - referral_fee - fba_fee) / price) * 100.0

    return {
        "net_profit": round(net_profit, 2),
        "margin_pct": round(margin_pct, 2),
        "roi_pct": round(roi_pct, 2),
        "break_even_acos": round(be_acos, 2),
    }


def enrich_and_filter_products(
    products: List[Dict[str, Any]],
    criteria: FilterCriteria,
) -> List[Dict[str, Any]]:
    """补全近期销量与利润指标，并按标准品条件过滤。"""
    include_terms = [t.strip().lower() for t in criteria.include_keywords.split(",") if t.strip()]
    exclude_terms = [t.strip().lower() for t in criteria.exclude_keywords.split(",") if t.strip()]

    results: List[Dict[str, Any]] = []
    for raw in products:
        item = dict(raw)
        monthly_sales = item.get("monthly_sales")
        sales_source = item.get("sales_source") or ""

        if monthly_sales is None and item.get("bsr_rank"):
            monthly_sales = estimate_monthly_sales_from_bsr(item.get("bsr_rank"))
            sales_source = "BSR估算"

        recent_sales = compute_recent_sales(monthly_sales, criteria.sales_days)
        profit = calculate_profit(
            price=item.get("price"),
            referral_rate=criteria.referral_rate,
            fba_fee=criteria.fba_fee,
            cost_ratio=criteria.cost_ratio,
            shipping_cost=criteria.shipping_cost,
            acos_rate=criteria.acos_rate,
        )

        item["monthly_sales"] = monthly_sales
        item["recent_sales"] = recent_sales
        item["sales_days"] = criteria.sales_days
        item["sales_source"] = sales_source or ("无销量数据" if monthly_sales is None else "官方月销标签")
        item.update(profit)

        # 检查是否符合标准品条件
        matched = True
        reasons: List[str] = []

        price = item.get("price")
        if price is None or price < criteria.min_price or price > criteria.max_price:
            matched = False
            reasons.append("价格不符")

        rating = item.get("rating")
        if criteria.min_rating > 0 and (rating is None or rating < criteria.min_rating):
            matched = False
            reasons.append("评分偏低")

        reviews = item.get("reviews")
        if criteria.max_reviews is not None and reviews is not None and reviews > criteria.max_reviews:
            matched = False
            reasons.append("评论过多")

        if criteria.max_bsr is not None:
            bsr = item.get("bsr_rank")
            if bsr is None or bsr > criteria.max_bsr:
                matched = False
                reasons.append("BSR不符")

        if criteria.min_recent_sales > 0:
            if recent_sales is None or recent_sales < criteria.min_recent_sales:
                matched = False
                reasons.append(f"近{criteria.sales_days}天销量不足")

        if criteria.max_recent_sales is not None and recent_sales is not None:
            if recent_sales > criteria.max_recent_sales:
                matched = False
                reasons.append(f"近{criteria.sales_days}天销量超上限")

        if criteria.min_margin_pct is not None:
            if item["margin_pct"] is None or item["margin_pct"] < criteria.min_margin_pct:
                matched = False
                reasons.append("利润率不足")

        title_lower = (item.get("title") or "").lower()
        if include_terms and not all(term in title_lower for term in include_terms):
            matched = False
            reasons.append("缺少必含词")
        if exclude_terms and any(term in title_lower for term in exclude_terms):
            matched = False
            reasons.append("命中排除词")

        item["matched"] = matched
        item["filter_note"] = "符合标准品" if matched else "、".join(reasons)
        results.append(item)

    return results
