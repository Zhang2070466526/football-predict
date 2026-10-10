"""数据采集服务 —— 提供一次性的完整采集流程（供网页按钮触发）。"""
from __future__ import annotations

from pathlib import Path

from app.core.config import get_settings
from app.core.http import HttpClient
from app.crawler.odds_detail import OddsDetailCrawler
from app.crawler.team_resolver import TeamNameResolver
from app.crawler.zucai_500 import Zucai500Crawler
from app.storage.match_repository import MatchRepository


def crawl_recent(periods: list[str]) -> dict:
    """采集指定期号的比赛与赔率，并补未来赛事的亚盘/大小球。

    参数：
    - periods: 足彩期号列表（从新到旧）

    返回：{"matches": 入库比赛总数, "odds_detail": 更新的盘口数}
    """
    s = get_settings()
    http = HttpClient(min_interval=1.0)
    crawler = Zucai500Crawler(http)
    resolver = TeamNameResolver(http, str(Path(s.data_dir) / "team_names.json"))
    repo = MatchRepository(s.db_path)

    # 1. 比赛 + 欧赔（球队名用 ID 解析为完整名）
    for period in periods:
        try:
            rows = crawler.fetch_period(period)
            for r in rows:
                r["home_team"] = resolver.resolve(r["home_team_id"]) or r["home_team"]
                r["away_team"] = resolver.resolve(r["away_team_id"]) or r["away_team"]
            repo.save_matches(crawler.to_matches(rows))
            repo.save_odds(crawler.to_odds(rows))
        except Exception:
            continue

    # 2. 未来赛事的亚盘/大小球盘口
    odds_crawler = OddsDetailCrawler(http)
    updated = 0
    upcoming = repo.load_matches()
    upcoming = upcoming[upcoming["status"] == "未开赛"]
    for _, r in upcoming.iterrows():
        try:
            d = odds_crawler.fetch(r["match_id"])
            repo.update_odds_detail(r["match_id"], d["asian_handicap"], d["over_under"])
            updated += 1
        except Exception:
            continue

    return {"matches": repo.count(), "odds_detail": updated}
