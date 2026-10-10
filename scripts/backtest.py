"""回测脚本 —— 用历史真实数据验证预测准确率。

做法：按时间排序，逐场用「该场之前」的历史比赛预测，再与真实结果对比，
避免未来数据泄漏。同时对比「纯泊松」与「泊松+赔率融合」两种方案。

用法：PYTHONPATH=. ./.venv/Scripts/python.exe scripts/backtest.py
"""
from __future__ import annotations

import numpy as np

from app.core.config import get_settings
from app.predict.poisson import PoissonPredictor
from app.storage.match_repository import MatchRepository

_MIN_HISTORY = 30  # 每场至少需要的历史场次数（预热，保证球队强度有意义）


def _outcome(home_goals: int, away_goals: int) -> str:
    """比分 → 胜负结果标签。"""
    if home_goals > away_goals:
        return "主队胜"
    if home_goals < away_goals:
        return "客队胜"
    return "平局"


def _evaluate(rows: list[dict]) -> dict:
    """评估一批预测结果，返回 {n, accuracy, log_loss}。"""
    n = len(rows)
    correct = sum(1 for r in rows if r["predicted"] == r["actual"])
    accuracy = correct / n if n else 0.0

    # 对数损失：-mean(log(实际结果对应的预测概率))
    probs = []
    for r in rows:
        if r["actual"] == "主队胜":
            p = r["home_prob"]
        elif r["actual"] == "平局":
            p = r["draw_prob"]
        else:
            p = r["away_prob"]
        probs.append(max(p, 1e-6))
    log_loss = -np.mean(np.log(probs)) if probs else 0.0

    return {"n": n, "correct": correct, "accuracy": accuracy, "log_loss": log_loss}


def main() -> None:
    repo = MatchRepository(get_settings().db_path)
    matches = repo.load_matches()
    finished = matches[matches["status"] == "完场"].sort_values("date").reset_index(drop=True)
    odds = repo.load_odds()

    predictor = PoissonPredictor()
    pure_rows: list[dict] = []
    fusion_rows: list[dict] = []

    for i in range(_MIN_HISTORY, len(finished)):
        row = finished.iloc[i]
        history = finished.iloc[:i]  # 只用该场之前的比赛

        # 纯泊松
        pred = predictor.predict(row["home_team"], row["away_team"], history)
        if pred.get("home_win_prob") is None:
            continue
        actual = _outcome(row["home_goals"], row["away_goals"])
        pure_rows.append({
            "actual": actual, "predicted": pred["prediction"],
            "home_prob": pred["home_win_prob"],
            "draw_prob": pred["draw_prob"],
            "away_prob": pred["away_win_prob"],
        })

        # 泊松 + 赔率融合（该场有完整欧赔才评估）
        o = odds[odds["match_id"] == row["match_id"]]
        if not o.empty:
            o = o.iloc[0]
            if o["home_win"] and o["draw"] and o["away_win"]:
                pred2 = predictor.predict(
                    row["home_team"], row["away_team"], history,
                    odds=[o["home_win"], o["draw"], o["away_win"]],
                )
                fusion_rows.append({
                    "actual": actual, "predicted": pred2["prediction"],
                    "home_prob": pred2["home_win_prob"],
                    "draw_prob": pred2["draw_prob"],
                    "away_prob": pred2["away_win_prob"],
                })

    print(f"总完赛场次: {len(finished)}（预热跳过 {_MIN_HISTORY} 场）")
    r1 = _evaluate(pure_rows)
    r2 = _evaluate(fusion_rows)
    print(f"\n纯泊松    : {r1['n']:>4} 场, 准确率 {r1['accuracy']:.3f}, 对数损失 {r1['log_loss']:.3f}")
    print(f"泊松+赔率 : {r2['n']:>4} 场, 准确率 {r2['accuracy']:.3f}, 对数损失 {r2['log_loss']:.3f}")

    # 基线：总是预测主队胜（足球主场胜率通常最高）
    home_wins = sum(1 for r in pure_rows if r["actual"] == "主队胜")
    baseline = home_wins / len(pure_rows) if pure_rows else 0
    print(f"\n基线(总是主队胜): 准确率 {baseline:.3f}")


if __name__ == "__main__":
    main()
