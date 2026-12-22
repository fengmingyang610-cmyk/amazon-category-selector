from __future__ import annotations

import csv
import io
from typing import Any, Dict, List

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill


EXPORT_HEADERS = [
    ("asin", "ASIN"),
    ("title", "商品标题"),
    ("marketplace", "站点"),
    ("price", "售价"),
    ("rating", "评分"),
    ("reviews", "评论数"),
    ("bsr_rank", "BSR排名"),
    ("recent_sales", "近N天估算销量"),
    ("monthly_sales", "月销量基数"),
    ("sales_source", "销量数据来源"),
    ("net_profit", "预估单件净利润"),
    ("margin_pct", "预估利润率(%)"),
    ("roi_pct", "ROI(%)"),
    ("matched", "是否达标"),
    ("filter_note", "筛选说明"),
    ("url", "商品链接"),
]


def export_to_csv_bytes(products: List[Dict[str, Any]]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([label for _, label in EXPORT_HEADERS])
    for p in products:
        row = []
        for key, _ in EXPORT_HEADERS:
            val = p.get(key)
            if key == "matched":
                val = "是" if val else "否"
            row.append("" if val is None else val)
        writer.writerow(row)
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def export_to_xlsx_bytes(products: List[Dict[str, Any]], sales_days: int = 7) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "选品结果"

    header_fill = PatternFill(start_color="131921", end_color="131921", fill_type="solid")
    header_font = Font(color="FF9900", bold=True, size=11)
    match_fill = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid")

    headers = [
        label.replace("近N天", f"近{sales_days}天")
        for _, label in EXPORT_HEADERS
    ]
    ws.append(headers)

    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for row_idx, p in enumerate(products, start=2):
        for col_idx, (key, _) in enumerate(EXPORT_HEADERS, start=1):
            val = p.get(key)
            if key == "matched":
                val = "是" if val else "否"
            cell = ws.cell(row=row_idx, column=col_idx, value=val)
            if p.get("matched"):
                cell.fill = match_fill

    # 自适应列宽
    for col in ws.columns:
        max_len = 0
        col_letter = col[0].column_letter
        for cell in col:
            text = str(cell.value or "")
            max_len = max(max_len, min(len(text), 45))
        ws.column_dimensions[col_letter].width = max(max_len + 4, 12)

    ws.freeze_panes = "A2"

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
