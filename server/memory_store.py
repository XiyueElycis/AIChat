"""
AI女友 - SQLite 记忆存储模块
持久化存储用户信息、偏好、聊天历史和AI自动提取的事实
让AI能记住对方的基本信息和喜好

用法:
    store = MemoryStore()
    store.save_user_fact("名字", "小明")
    store.add_chat_message("user", "我喜欢吃火锅")
    store.add_chat_message("assistant", "嗯嗯，记住啦~你喜欢吃火锅")
    ctx = store.build_memory_context()  # 注入到system prompt
"""
import sqlite3
import json
import os
import time
import re
from pathlib import Path
from datetime import datetime


DB_DIR = Path(__file__).parent.parent / "data" / "memory"
DB_PATH = DB_DIR / "girlfriend_memory.db"


class MemoryStore:
    """SQLite持久化记忆存储 - 管理用户画像、偏好、聊天历史和AI提取的事实"""

    def __init__(self, db_path=None):
        self.db_path = db_path or str(DB_PATH)
        DB_DIR.mkdir(parents=True, exist_ok=True)
        self._init_db()
        self._pending_messages = []  # 攒够N条后触发自动提取
        self._auto_extract_threshold = 5  # 每5条用户消息触发一次事实提取

    # ========== 数据库初始化 ==========

    def _init_db(self):
        """创建所有必需的表"""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS user_profile (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    key TEXT UNIQUE NOT NULL,
                    value TEXT NOT NULL,
                    category TEXT DEFAULT 'general',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS preferences (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT NOT NULL,
                    item TEXT NOT NULL,
                    note TEXT DEFAULT '',
                    confidence REAL DEFAULT 1.0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS chat_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    role TEXT NOT NULL CHECK(role IN ('user', 'assistant', 'system')),
                    content TEXT NOT NULL,
                    token_count INTEGER DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS extracted_facts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT NOT NULL,
                    fact TEXT NOT NULL,
                    source_message TEXT,
                    confidence REAL DEFAULT 1.0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(category, fact)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS conversation_summaries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    summary TEXT NOT NULL,
                    message_range_start INTEGER,
                    message_range_end INTEGER,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_chat_created ON chat_history(created_at)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_facts_category ON extracted_facts(category)")
            conn.commit()

    # ========== 用户画像 ==========

    def save_user_fact(self, key, value, category="general"):
        """保存或更新一条用户信息"""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT INTO user_profile (key, value, category, updated_at)
                VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    category = excluded.category,
                    updated_at = CURRENT_TIMESTAMP
            """, (key, str(value), category))
            conn.commit()

    def get_user_fact(self, key):
        """获取单条用户信息"""
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT value FROM user_profile WHERE key = ?", (key,)
            ).fetchone()
            return row[0] if row else None

    def get_all_user_facts(self):
        """获取所有用户画像"""
        with sqlite3.connect(self.db_path) as conn:
            rows = conn.execute(
                "SELECT key, value, category FROM user_profile ORDER BY category, key"
            ).fetchall()
        return [{"key": r[0], "value": r[1], "category": r[2]} for r in rows]

    def delete_user_fact(self, key):
        """删除一条用户信息"""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM user_profile WHERE key = ?", (key,))
            conn.commit()

    # ========== 偏好管理 ==========

    def add_preference(self, category, item, note=""):
        """添加用户偏好，如 ('食物', '火锅'), ('爱好', '打游戏')"""
        with sqlite3.connect(self.db_path) as conn:
            try:
                conn.execute(
                    "INSERT INTO preferences (category, item, note) VALUES (?, ?, ?)",
                    (category, item, note)
                )
                conn.commit()
            except sqlite3.IntegrityError:
                pass  # 已存在则跳过

    def get_preferences(self, category=None):
        """获取偏好列表，可按分类筛选"""
        with sqlite3.connect(self.db_path) as conn:
            if category:
                rows = conn.execute(
                    "SELECT category, item, note FROM preferences WHERE category = ? ORDER BY created_at",
                    (category,)
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT category, item, note FROM preferences ORDER BY category, created_at"
                ).fetchall()
        result = {}
        for r in rows:
            cat = r[0]
            if cat not in result:
                result[cat] = []
            result[cat].append({"item": r[1], "note": r[2]})
        return result

    # ========== 聊天历史 ==========

    def add_chat_message(self, role, content):
        """记录一条聊天消息"""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT INTO chat_history (role, content) VALUES (?, ?)",
                (role, content)
            )
            conn.commit()

        # 收集用户消息用于自动提取
        if role == "user":
            self._pending_messages.append(content)
            if len(self._pending_messages) >= self._auto_extract_threshold:
                self._pending_messages = self._pending_messages[-self._auto_extract_threshold:]

    def get_recent_history(self, limit=50):
        """获取最近N条聊天记录"""
        with sqlite3.connect(self.db_path) as conn:
            rows = conn.execute(
                "SELECT role, content, created_at FROM chat_history ORDER BY id DESC LIMIT ?",
                (limit,)
            ).fetchall()
        return [{"role": r[0], "content": r[1], "time": r[2]} for r in reversed(rows)]

    def get_history_summary(self):
        """获取对话摘要"""
        with sqlite3.connect(self.db_path) as conn:
            total = conn.execute("SELECT COUNT(*) FROM chat_history").fetchone()[0]
            last_msg = conn.execute(
                "SELECT created_at FROM chat_history ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return {
            "total_messages": total,
            "last_message_at": last_msg[0] if last_msg else None
        }

    # ========== AI提取事实 ==========

    def save_extracted_fact(self, category, fact, source_message="", confidence=1.0):
        """保存AI自动提取的事实"""
        with sqlite3.connect(self.db_path) as conn:
            try:
                conn.execute(
                    """INSERT INTO extracted_facts (category, fact, source_message, confidence)
                       VALUES (?, ?, ?, ?)""",
                    (category, fact, source_message, confidence)
                )
                conn.commit()
            except sqlite3.IntegrityError:
                # 已存在就更新置信度
                conn.execute(
                    """UPDATE extracted_facts SET confidence = ?, updated_at = CURRENT_TIMESTAMP
                       WHERE category = ? AND fact = ?""",
                    (confidence, category, fact)
                )
                conn.commit()

    def get_extracted_facts(self, category=None):
        """获取AI提取的事实"""
        with sqlite3.connect(self.db_path) as conn:
            if category:
                rows = conn.execute(
                    "SELECT category, fact, confidence FROM extracted_facts WHERE category = ? ORDER BY created_at DESC",
                    (category,)
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT category, fact, confidence FROM extracted_facts ORDER BY category, created_at DESC"
                ).fetchall()
        result = {}
        for r in rows:
            cat = r[0]
            if cat not in result:
                result[cat] = []
            result[cat].append({"fact": r[1], "confidence": r[2]})
        return result

    def get_pending_messages(self):
        """获取待提取的用户消息（供外部AI提取使用）"""
        msgs = self._pending_messages[:]
        return msgs

    def clear_pending_messages(self):
        """清空待提取队列"""
        self._pending_messages = []

    # ========== 对话摘要 ==========

    def save_conversation_summary(self, summary, range_start=None, range_end=None):
        """保存对话摘要（用于长期记忆压缩）"""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT INTO conversation_summaries (summary, message_range_start, message_range_end) VALUES (?, ?, ?)",
                (summary, range_start, range_end)
            )
            conn.commit()

    def get_latest_summary(self):
        """获取最近一条对话摘要"""
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT summary FROM conversation_summaries ORDER BY id DESC LIMIT 1"
            ).fetchone()
            return row[0] if row else None

    # ========== 构建记忆上下文 ==========

    def build_memory_context(self, character_name=None):
        """构建注入到AI system prompt中的记忆上下文文本"""
        parts = []

        # 1. 用户基本信息
        facts = self.get_all_user_facts()
        if facts:
            lines = ["【你了解的用户信息】"]
            for f in facts:
                lines.append(f"  - {f['key']}: {f['value']}")
            parts.append("\n".join(lines))

        # 2. 用户偏好
        prefs = self.get_preferences()
        if prefs:
            lines = ["【用户的喜好】"]
            for cat, items in prefs.items():
                item_str = "、".join(i["item"] for i in items)
                lines.append(f"  - {cat}: {item_str}")
            parts.append("\n".join(lines))

        # 3. AI提取的事实
        extracted = self.get_extracted_facts()
        if extracted:
            lines = ["【你之前注意到的】"]
            for cat, items in extracted.items():
                for item in items:
                    lines.append(f"  - [{cat}] {item['fact']}")
            parts.append("\n".join(lines))

        # 4. 对话摘要
        summary = self.get_latest_summary()
        if summary:
            parts.append(f"【上次对话摘要】{summary}")

        # 5. 最近对话（精简版）
        recent = self.get_recent_history(limit=10)
        if recent and len(recent) > 0:
            lines = ["【最近对话（供参考，自然融入不要逐条引用）】"]
            for msg in recent[-6:]:  # 只取最后6条
                role_label = "对方" if msg["role"] == "user" else "你"
                short = msg["content"][:60] + ("..." if len(msg["content"]) > 60 else "")
                lines.append(f"  {role_label}: {short}")
            parts.append("\n".join(lines))

        if not parts:
            return ""

        return "\n\n" + "\n\n".join(parts)
