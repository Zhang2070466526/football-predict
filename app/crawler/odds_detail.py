"""亚盘(让球)与大小球盘口爬虫 —— 抓取二级页补全赔率维度。"""
from __future__ import annotations

import re
from collections import Counter

from app.core.http import HttpClient

_YAZHI_URL = "https://odds.500.com/fenxi/yazhi-{match_id}.shtml"
_DAXIAO_URL = "https://odds.500.com/fenxi/daxiao-{match_id}.shtml"
_ENCODING = "gb18030"
_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)


class OddsDetailCrawler:
    """抓取一场比赛的亚盘（让球）盘口与大小球盘口。

    参数：
    - http: 统一 HTTP 客户端；不传则默认带 1 秒请求间隔
    """

    def __init__(self, http: HttpClient | None = None) -> None:
        self._http = http or HttpClient(min_interval=1.0)

    def fetch(self, match_id: str) -> dict:
        """抓取一场比赛的亚盘与大小球盘口。

        参数：
        - match_id: 赛事 ID（fid）

        返回：{"asian_handicap": 让球数, "over_under": 大小球盘口}，抓取失败对应值为 None
        """
        return {
            "asian_handicap": self._fetch_handicap(match_id),
            "over_under": self._fetch_over_under(match_id),
        }

    # ── 亚盘（让球） ──

    def _fetch_handicap(self, match_id: str) -> float | None:
        """抓取亚盘盘口（让球数），取众数（多数公司的共识盘口）。"""
        html = self._get(_YAZHI_URL.format(match_id=match_id))
        if not html:
            return None
        # ref="0.250" 为让球数（0=平手、0.25=平手/半球、0.5=半球、1=一球...）
        values = [float(x) for x in re.findall(r'ref="([\d.]+)"', html)]
        return self._mode(values)

    def _fetch_over_under(self, match_id: str) -> float | None:
        """抓取大小球盘口，取众数。"""
        html = self._get(_DAXIAO_URL.format(match_id=match_id))
        if not html:
            return None
        # 大小球盘口形如 2.5 / 2.75 / 3，水位多为 0.x/1.x，用 [23] 开头区分
        values = [float(x) for x in re.findall(r'>([23]\.\d+)<', html)]
        return self._mode(values)

    # ── 通用 ──

    def _get(self, url: str) -> str:
        """GET 页面并按 GB18030 解码，失败返回空串。"""
        try:
            return self._http.get_text(url, headers={"User-Agent": _USER_AGENT}, encoding=_ENCODING)
        except Exception:
            return ""

    @staticmethod
    def _mode(values: list[float]) -> float | None:
        """返回众数（多数值），空列表返回 None。"""
        if not values:
            return None
        return Counter(values).most_common(1)[0][0]
