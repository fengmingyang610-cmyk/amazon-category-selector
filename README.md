# Amazon 精确类目联网选品工具（Python Web UI）

一款面向亚马逊卖家的开源联网选品工具：支持输入**精确亚马逊类目 URL**（或使用 **Keepa API**），按 **最近 N 天销量（如近 7 天 / 15 天 / 30 天）**、价格、评分、评论数、BSR 排名、关键词与预估利润率自动筛选出符合您标准的商品，并支持一键导出 **Excel (`.xlsx`)** 与 **CSV**。

## ✨ 核心特性

- **双模式联网获取**
  - **网页直采模式（免 API Key）**：输入任意亚马逊精确类目链接（如 Best Sellers `zgbs/...`、New Releases 或带类目节点 `node=` 的搜索结果页），支持多页抓取与可选 HTTP/SOCKS5 代理。
  - **Keepa API 模式**：填入 Keepa API Key 与精确类目 ID，直接拉取高稳定性的类目榜单与销量下降（Sales Rank Drops）数据。
- **按“最近 N 天销量”筛选**
  - 自动解析亚马逊官方月销标签（如 `500+ bought in past month`、`2.5K+ bought in past month`），或结合 Keepa 数据 / BSR 经验模型，按您设定的天数 `N`（例如近 7 天、15 天、30 天）折算近期销量并过滤。
- **标准品多维度过滤**
  - 价格区间、最低评分、最大评论数、BSR 上限、最低利润率、标题必含词与排除词（过滤大牌）。
- **一键导出 Excel / CSV**
  - 自动生成带表头样式、冻结首行与高亮达标行的 `.xlsx` 文件，以及 UTF-8 BOM 格式的 `.csv` 文件。

## 🚀 本地运行方法

```bash
git clone https://github.com/fengmingyang610-cmyk/amazon-category-selector.git
cd amazon-category-selector
pip install -r requirements.txt
python app.py
```

启动后在浏览器打开：http://127.0.0.1:8000 即可使用。
