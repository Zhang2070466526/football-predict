"""采集亚盘(让球)与大小球盘口，补全赔率维度。

用法（项目根目录下）：
    PYTHONPATH=. ./.venv/Scripts/python.exe scripts/crawl_odds_detail.py
"""
from __future__ import annotations

from app.core.config import get_settings
from app.core.http import HttpClient
from app.crawler.odds_detail import OddsDetailCrawler
from app.storage.match_repository import MatchRepository


def main() -> None:
    """只抓未开赛场次的亚盘/大小球（预测用）。"""
    s = get_settings()
    repo = MatchRepository(s.db_path)
    crawler = OddsDetailCrawler(HttpClient(min_interval=1.0))

    matches = repo.load_matches()
    upcoming = matches[matches["status"] == "未开赛"]

    for _, r in upcoming.iterrows():
        mid = r["match_id"]
        try:
            detail = crawler.fetch(mid)
            repo.update_odds_detail(mid, detail["asian_handicap"], detail["over_under"])
            print(f"{r['home_team']} vs {r['away_team']}: 让球={detail['asian_handicap']} 大小球={detail['over_under']}")
        except Exception as exc:
            print(f"{r['home_team']} vs {r['away_team']}: 失败 ({exc})")

    print(f"\n完成 {len(upcoming)} 场")


if __name__ == "__main__":
    main()
