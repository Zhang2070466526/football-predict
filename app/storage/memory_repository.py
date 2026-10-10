"""Agent 记忆仓库 —— 对话历史与用户偏好的 SQLite 持久化。"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator


class MemoryRepository:
    """持久化 agent 的对话历史与用户偏好。

    参数：
    - db_path: SQLite 文件路径（与比赛数据同库，独立两张表）
    """

    def __init__(self, db_path: str) -> None:
        self._db_path = db_path
        self._init_schema()

    # ── 连接 / 建表 ──

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        """数据库连接上下文管理器：写入自动 commit、退出必 close。"""
        conn = sqlite3.connect(self._db_path)
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        """建表（幂等）：conversations 存对话、memory 存偏好/事实。"""
        Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id  TEXT NOT NULL,
                    role        TEXT NOT NULL,
                    content     TEXT NOT NULL,
                    created_at  TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS memory (
                    key         TEXT PRIMARY KEY,
                    value       TEXT,
                    category    TEXT,
                    updated_at  TEXT
                )
                """
            )

    @staticmethod
    def _now() -> str:
        """当前时间戳字符串。"""
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # ── 对话记忆 ──

    def save_message(self, session_id: str, role: str, content: str) -> None:
        """保存一条对话消息。

        参数：
        - session_id: 会话标识（如 "default"）
        - role: user / assistant
        - content: 消息内容
        """
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO conversations (session_id, role, content, created_at) VALUES (?, ?, ?, ?)",
                (session_id, role, content, self._now()),
            )

    def load_conversations(self, session_id: str, limit: int = 50) -> list[dict]:
        """加载某个会话最近的对话（按时间正序返回）。

        参数：
        - session_id: 会话标识
        - limit: 最多返回最近多少条
        """
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT role, content FROM conversations WHERE session_id = ? ORDER BY id DESC LIMIT ?",
                (session_id, limit),
            ).fetchall()
        return [{"role": r[0], "content": r[1]} for r in reversed(rows)]

    def clear_conversations(self, session_id: str) -> None:
        """清空某个会话的对话记录。"""
        with self._conn() as conn:
            conn.execute("DELETE FROM conversations WHERE session_id = ?", (session_id,))

    # ── 用户偏好 / 事实 ──

    def save_memory(self, key: str, value: str, category: str = "preference") -> None:
        """保存一条长期记忆（偏好/事实），键存在则覆盖。"""
        with self._conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO memory (key, value, category, updated_at) VALUES (?, ?, ?, ?)",
                (key, value, category, self._now()),
            )

    def load_memory(self) -> dict[str, str]:
        """加载全部长期记忆为 {key: value}。"""
        with self._conn() as conn:
            rows = conn.execute("SELECT key, value FROM memory").fetchall()
        return {k: v for k, v in rows}
