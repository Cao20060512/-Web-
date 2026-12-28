from __future__ import annotations

import ipaddress
import socket
from collections import Counter
from urllib.parse import urljoin, urlsplit

import requests
import streamlit as st
from bs4 import BeautifulSoup
from pyecharts import options as opts
from pyecharts.charts import Bar, Funnel, Line, Pie, Radar, Scatter, TreeMap, WordCloud
from pyecharts.commons.utils import JsCode
import streamlit.components.v1 as components

from text_proc import tokenize


APP_TITLE = "文章词频分析与可视化"
MAX_RESPONSE_BYTES = 5 * 1024 * 1024
MAX_REDIRECTS = 5
MAX_CHART_WORDS = 50
CHART_TYPES = [
    "词云",
    "柱状图",
    "折线图",
    "饼图",
    "散点图",
    "雷达图",
    "漏斗图",
    "矩形树图",
]


class FetchError(Exception):
    """网页抓取或解析失败。"""


def _validate_public_http_url(url: str) -> str:
    """只允许 HTTP(S) 公网地址，避免将应用用作内网请求代理。"""
    try:
        parsed = urlsplit(url.strip())
    except ValueError as error:
        raise FetchError("请输入格式正确的文章网址。") from error
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise FetchError("请输入有效的 http:// 或 https:// 文章网址。")
    if parsed.username or parsed.password:
        raise FetchError("网址中不能包含用户名或密码。")

    host = parsed.hostname.rstrip(".")
    if host.lower() == "localhost":
        raise FetchError("不允许请求本机或内网地址。")
    try:
        addresses = {ipaddress.ip_address(host)}
    except ValueError:
        try:
            addresses = {
                ipaddress.ip_address(result[4][0])
                for result in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
            }
        except (OSError, ValueError) as error:
            raise FetchError("无法解析该网址的主机名，请检查网址后重试。") from error

    if not addresses or any(not address.is_global for address in addresses):
        raise FetchError("出于安全考虑，不允许请求本机、内网或非公网地址。")
    return url.strip()


def _download_html(url: str) -> tuple[str, str]:
    current_url = url
    headers = {"User-Agent": "Mozilla/5.0 (compatible; ArticleWordAnalyzer/1.0)"}

    for redirect_count in range(MAX_REDIRECTS + 1):
        current_url = _validate_public_http_url(current_url)
        try:
            with requests.get(
                current_url,
                headers=headers,
                timeout=(5, 15),
                stream=True,
                allow_redirects=False,
            ) as response:
                if response.is_redirect:
                    location = response.headers.get("Location")
                    if not location or redirect_count >= MAX_REDIRECTS:
                        raise FetchError("网页重定向次数过多或目标无效。")
                    current_url = urljoin(current_url, location)
                    continue

                response.raise_for_status()
                content_type = response.headers.get("Content-Type", "").lower()
                if content_type and not any(
                    allowed in content_type for allowed in ("text/html", "text/plain", "application/xhtml")
                ):
                    raise FetchError("目标网址不是可读取的网页或纯文本内容。")

                content_length = response.headers.get("Content-Length")
                if content_length and int(content_length) > MAX_RESPONSE_BYTES:
                    raise FetchError("网页内容超过 5 MB，已停止抓取。")

                chunks: list[bytes] = []
                total_bytes = 0
                for chunk in response.iter_content(chunk_size=64 * 1024):
                    if not chunk:
                        continue
                    total_bytes += len(chunk)
                    if total_bytes > MAX_RESPONSE_BYTES:
                        raise FetchError("网页内容超过 5 MB，已停止抓取。")
                    chunks.append(chunk)

                response._content = b"".join(chunks)
                response.encoding = response.apparent_encoding or response.encoding
                html = response.text
                soup = BeautifulSoup(html, "html.parser")
                for element in soup.select(
                    "script, style, noscript, svg, header, footer, nav, form, iframe"
                ):
                    element.decompose()
                body = soup.body or soup
                text = body.get_text(separator="\n", strip=True)
                title = soup.title.get_text(" ", strip=True) if soup.title else current_url
                if not text:
                    raise FetchError("网页中没有提取到正文文本。")
                return title, text
        except FetchError:
            raise
        except (requests.RequestException, UnicodeError, ValueError) as error:
            raise FetchError(f"抓取失败：{error}") from error

    raise FetchError("网页重定向次数过多。")


@st.cache_data(ttl=600, show_spinner=False)
def fetch_article(url: str) -> tuple[str, str]:
    return _download_html(url)


def _make_chart(chart_type: str, items: list[tuple[str, int]]):
    words = [word for word, _ in items]
    counts = [count for _, count in items]
    chart_title = f"词频{chart_type}（前 {len(items)} 项）"

    if chart_type == "词云":
        chart = WordCloud()
        chart.add("词频", items, word_size_range=[14, 80])
        chart.set_global_opts(title_opts=opts.TitleOpts(title="文章关键词词云"))
    elif chart_type == "柱状图":
        chart = Bar()
        chart.add_xaxis(words)
        chart.add_yaxis("词频", counts, category_gap="35%")
        chart.set_global_opts(
            title_opts=opts.TitleOpts(title=chart_title),
            xaxis_opts=opts.AxisOpts(axislabel_opts=opts.LabelOpts(rotate=35)),
            yaxis_opts=opts.AxisOpts(name="出现次数"),
            datazoom_opts=[opts.DataZoomOpts()],
        )
    elif chart_type == "折线图":
        chart = Line()
        chart.add_xaxis(words)
        chart.add_yaxis("词频", counts, is_smooth=True, is_symbol_show=True)
        chart.set_global_opts(
            title_opts=opts.TitleOpts(title=chart_title),
            xaxis_opts=opts.AxisOpts(axislabel_opts=opts.LabelOpts(rotate=35)),
            yaxis_opts=opts.AxisOpts(name="出现次数"),
            datazoom_opts=[opts.DataZoomOpts()],
        )
    elif chart_type == "饼图":
        chart = Pie()
        chart.add("词频", items, radius=["35%", "70%"])
        chart.set_global_opts(title_opts=opts.TitleOpts(title=chart_title))
        chart.set_series_opts(label_opts=opts.LabelOpts(formatter="{b}: {c}"))
    elif chart_type == "散点图":
        chart = Scatter()
        chart.add_xaxis(list(range(1, len(items) + 1)))
        chart.add_yaxis("词频", counts, symbol_size=12)
        chart.set_global_opts(
            title_opts=opts.TitleOpts(title="词频散点图（横轴为排名）"),
            xaxis_opts=opts.AxisOpts(name="排名"),
            yaxis_opts=opts.AxisOpts(name="出现次数"),
            tooltip_opts=opts.TooltipOpts(
                formatter=JsCode(
                    "function (params) { return '排名：' + params.value[0] + '<br/>词频：' + params.value[1]; }"
                )
            ),
        )
    elif chart_type == "雷达图":
        chart = Radar()
        chart.add_schema(
            schema=[
                opts.RadarIndicatorItem(name=word, max_=max(counts) * 1.2 or 1)
                for word in words
            ],
            splitarea_opt=opts.SplitAreaOpts(is_show=True, areastyle_opts=opts.AreaStyleOpts(opacity=0.1)),
        )
        chart.add("词频", [counts], areastyle_opts=opts.AreaStyleOpts(opacity=0.25))
        chart.set_global_opts(title_opts=opts.TitleOpts(title="词频雷达图（前 20 项）"))
    elif chart_type == "漏斗图":
        chart = Funnel()
        chart.add("词频", items, sort_="descending", gap=3)
        chart.set_global_opts(title_opts=opts.TitleOpts(title=chart_title))
        chart.set_series_opts(label_opts=opts.LabelOpts(position="inside"))
    else:
        chart = TreeMap()
        chart.add("词频", [{"name": word, "value": count} for word, count in items])
        chart.set_global_opts(title_opts=opts.TitleOpts(title=chart_title))

    return chart


def main() -> None:
    st.set_page_config(page_title=APP_TITLE, page_icon="📊", layout="wide")
    st.title("📚 文章词频分析与可视化")
    st.caption("输入公开文章网址，自动抓取正文、中文分词并查看词频图表。")

    with st.sidebar:
        st.header("分析设置")
        chart_type = st.selectbox("选择图表类型", CHART_TYPES, index=0)
        min_frequency = st.number_input(
            "最低词频（低于此值的词不显示）",
            min_value=1,
            max_value=1000,
            value=1,
            step=1,
        )
        st.divider()
        st.caption("支持词云、柱状图、折线图、饼图、散点图、雷达图、漏斗图和矩形树图。")
        st.caption("仅抓取公开 HTTP(S) 网页；不支持需登录或浏览器脚本动态加载的正文。")

    with st.form("article_url_form"):
        url = st.text_input(
            "文章 URL",
            placeholder="https://example.com/article",
            help="请输入以 http:// 或 https:// 开头的公开文章网址。",
        )
        submitted = st.form_submit_button("抓取并分析", type="primary", use_container_width=True)

    if submitted:
        if not url.strip():
            st.warning("请先输入文章 URL。")
        else:
            try:
                with st.spinner("正在抓取网页并分析文本…"):
                    title, article_text = fetch_article(url.strip())
                    tokens = list(tokenize(article_text))
                    frequency = Counter(tokens)
                st.session_state["analysis_result"] = {
                    "url": url.strip(),
                    "title": title,
                    "text": article_text,
                    "tokens": tokens,
                    "frequency": frequency,
                }
            except FetchError as error:
                st.error(str(error))
                st.session_state.pop("analysis_result", None)

    result = st.session_state.get("analysis_result")
    if not result:
        st.info("输入文章网址并点击“抓取并分析”开始。")
        return

    frequency: Counter[str] = result["frequency"]
    filtered_items = [
        (word, count)
        for word, count in frequency.most_common()
        if count >= min_frequency
    ]
    chart_items = filtered_items[:MAX_CHART_WORDS]
    top_items = filtered_items[:20]

    st.subheader(result["title"] or "文章分析结果")
    st.caption(result["url"])
    metric_cols = st.columns(3)
    metric_cols[0].metric("正文字符数", f"{len(result['text']):,}")
    metric_cols[1].metric("分词总数", f"{len(result['tokens']):,}")
    metric_cols[2].metric("过滤后词汇数", f"{len(filtered_items):,}")

    if not filtered_items:
        st.warning("当前最低词频条件下没有词汇，请调低侧边栏阈值。")
        return

    chart_column, ranking_column = st.columns([1.5, 1])
    with chart_column:
        st.subheader(chart_type)
        chart = _make_chart(chart_type, chart_items)
        components.html(chart.render_embed(), height=560, scrolling=True)
        if len(filtered_items) > MAX_CHART_WORDS:
            st.caption(f"图表展示词频最高的 {MAX_CHART_WORDS} 项；排名表展示前 20 项。")

    with ranking_column:
        st.subheader("词频排名前 20")
        st.dataframe(
            [{"排名": rank, "词汇": word, "词频": count} for rank, (word, count) in enumerate(top_items, 1)],
            hide_index=True,
            use_container_width=True,
        )
        with st.expander("查看抓取到的正文"):
            st.text(result["text"][:12000])
            if len(result["text"]) > 12000:
                st.caption("正文预览已截断至 12,000 个字符。")


if __name__ == "__main__":
    main()
