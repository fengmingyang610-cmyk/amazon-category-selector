from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from core.exporter import export_to_csv_bytes, export_to_xlsx_bytes
from core.sales_estimator import FilterCriteria, enrich_and_filter_products
from core.scraper import AmazonCategoryScraper, KeepaCategoryFetcher

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="Amazon 精确类目联网选品工具", version="1.0.0")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class ScanRequest(BaseModel):
    mode: str = "scrape"  # "scrape" or "keepa"
    category_url: str = ""
    max_pages: int = 2
    delay_sec: float = 1.5
    proxy_url: Optional[str] = None
    # Keepa 参数
    keepa_api_key: str = ""
    keepa_domain: str = "amazon.com"
    keepa_category_id: Optional[int] = None
    # 选品标准
    sales_days: int = 7
    min_recent_sales: int = 50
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


class ExportRequest(BaseModel):
    products: List[Dict[str, Any]]
    sales_days: int = 7


@app.get("/")
def index() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.post("/api/scan")
def scan_category(req: ScanRequest) -> Dict[str, Any]:
    criteria = FilterCriteria(
        sales_days=max(1, req.sales_days),
        min_recent_sales=max(0, req.min_recent_sales),
        max_recent_sales=req.max_recent_sales,
        min_price=req.min_price,
        max_price=req.max_price,
        min_rating=req.min_rating,
        max_reviews=req.max_reviews,
        max_bsr=req.max_bsr,
        min_margin_pct=req.min_margin_pct,
        include_keywords=req.include_keywords,
        exclude_keywords=req.exclude_keywords,
        referral_rate=req.referral_rate,
        fba_fee=req.fba_fee,
        cost_ratio=req.cost_ratio,
        shipping_cost=req.shipping_cost,
        acos_rate=req.acos_rate,
    )

    try:
        if req.mode == "keepa":
            if not req.keepa_api_key.strip() or not req.keepa_category_id:
                raise HTTPException(status_code=400, detail="Keepa 模式需要填写 Keepa API Key 和类目 ID。")
            fetcher = KeepaCategoryFetcher(req.keepa_api_key)
            raw = fetcher.fetch_category(req.keepa_domain, req.keepa_category_id)
        else:
            if not req.category_url.strip().startswith("http"):
                raise HTTPException(status_code=400, detail="请输入有效的亚马逊精确类目网址（以 https:// 开头）。")
            scraper = AmazonCategoryScraper(proxy_url=req.proxy_url)
            raw = scraper.fetch_category(req.category_url.strip(), max_pages=req.max_pages, delay_sec=req.delay_sec)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"联网采集失败: {exc}") from exc

    enriched = enrich_and_filter_products(raw["products"], criteria)
    matched_items = [p for p in enriched if p["matched"]]

    return {
        "total": len(enriched),
        "matched_count": len(matched_items),
        "sales_days": criteria.sales_days,
        "warnings": raw.get("warnings", []),
        "products": enriched,
    }


@app.post("/api/export/xlsx")
def export_xlsx(req: ExportRequest) -> Response:
    data = export_to_xlsx_bytes(req.products, sales_days=req.sales_days)
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=amazon-selection.xlsx"},
    )


@app.post("/api/export/csv")
def export_csv(req: ExportRequest) -> Response:
    data = export_to_csv_bytes(req.products)
    return Response(
        content=data,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=amazon-selection.csv"},
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=False)
