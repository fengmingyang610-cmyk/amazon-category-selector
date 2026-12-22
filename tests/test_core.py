import io
from openpyxl import load_workbook

from core.exporter import export_to_csv_bytes, export_to_xlsx_bytes
from core.sales_estimator import (
    FilterCriteria,
    compute_recent_sales,
    enrich_and_filter_products,
    parse_bought_past_month,
)
from core.scraper import parse_amazon_category_html


def test_parse_bought_past_month():
    assert parse_bought_past_month("500+ bought in past month") == 500
    assert parse_bought_past_month("1.5K+ bought in past month") == 1500
    assert parse_bought_past_month("10K+ bought in past month") == 10000
    assert parse_bought_past_month("No badge here") is None


def test_compute_recent_sales():
    assert compute_recent_sales(300, sales_days=7) == 70
    assert compute_recent_sales(1000, sales_days=15) == 500
    assert compute_recent_sales(None, sales_days=7) is None


def test_parse_search_and_bestseller_html():
    html = """
    <html><body>
      <div data-component-type="s-search-result" data-asin="B0TEST0001">
        <h2><a href="/dp/B0TEST0001"><span>Silicone Kitchen Spatula Set</span></a></h2>
        <span class="a-price"><span class="a-offscreen">$24.99</span></span>
        <span aria-label="4.5 out of 5 stars">4.5 out of 5 stars</span>
        <a href="/dp/B0TEST0001#customerReviews"><span class="s-underline-text">120</span></a>
        <span>600+ bought in past month</span>
      </div>
      <div class="zg-grid-general-faceout">
        <div data-asin="B0TEST0002">
          <span class="zg-bdg-text">#3</span>
          <a href="/dp/B0TEST0002"><img alt="Stainless Garlic Press" src="https://example.com/a.jpg" /></a>
          <span class="p13n-sc-price">$19.99</span>
          <span class="a-icon-alt">4.6 out of 5 stars</span>
          <a href="/product-reviews/B0TEST0002"><span>85</span></a>
          <span>1K+ bought in past month</span>
        </div>
      </div>
    </body></html>
    """
    items = parse_amazon_category_html(html, "https://www.amazon.com/s?k=kitchen")
    assert len(items) == 2
    assert items[0]["asin"] == "B0TEST0001"
    assert items[0]["price"] == 24.99
    assert items[0]["reviews"] == 120
    assert items[0]["monthly_sales"] == 600

    assert items[1]["asin"] == "B0TEST0002"
    assert items[1]["bsr_rank"] == 3
    assert items[1]["monthly_sales"] == 1000


def test_enrich_filter_and_export():
    products = [
        {
            "asin": "B0MATCH001",
            "title": "Silicone Baking Mat Set",
            "marketplace": "amazon.com",
            "price": 25.0,
            "rating": 4.6,
            "reviews": 150,
            "bsr_rank": 1200,
            "monthly_sales": 600,
            "sales_source": "官方月销标签",
            "url": "https://www.amazon.com/dp/B0MATCH001",
        },
        {
            "asin": "B0EXCLD002",
            "title": "Ninja Kitchen Blender",
            "marketplace": "amazon.com",
            "price": 79.0,
            "rating": 4.8,
            "reviews": 200,
            "bsr_rank": 50,
            "monthly_sales": 3000,
            "sales_source": "官方月销标签",
            "url": "https://www.amazon.com/dp/B0EXCLD002",
        },
    ]
    criteria = FilterCriteria(
        sales_days=7,
        min_recent_sales=100,
        min_price=15.0,
        max_price=90.0,
        min_rating=4.0,
        max_reviews=300,
        exclude_keywords="Ninja, KitchenAid",
    )
    res = enrich_and_filter_products(products, criteria)
    assert res[0]["recent_sales"] == 140
    assert res[0]["matched"] is True
    assert res[1]["matched"] is False
    assert "排除词" in res[1]["filter_note"]

    xlsx_bytes = export_to_xlsx_bytes(res, sales_days=7)
    wb = load_workbook(io.BytesIO(xlsx_bytes))
    ws = wb.active
    assert ws.cell(row=1, column=8).value == "近7天估算销量"
    assert ws.cell(row=2, column=1).value == "B0MATCH001"

    csv_bytes = export_to_csv_bytes(res)
    assert csv_bytes.startswith(b"\xef\xbb\xbf")
