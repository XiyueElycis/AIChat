"""
AI女友 - 对话记忆管理器
独立的运行时上下文窗口管理模块，负责:
  1. 估算对话的 token 数量（中英文混合）
  2. 在接近模型上下文极限时自动触发 LLM 总结
  3. 生成结构化用户画像，清空历史后继续推理

不依赖 Chat.py 或 server/，可被两者独立引用。

用法:
    from memory_manager import ConversationMemoryManager

    manager = ConversationMemoryManager(api_key="sk-xxx")
    if manager.should_summarize(system_prompt, history):
        profile = manager.summarize(system_prompt, history)
        injected = manager.build_profile_prompt(profile)
"""
import re
import json
import logging
import requests


logger = logging.getLogger("memory_manager")


class TokenEstimator:
    """Token 数量估算器
    DeepSeek tokenizer 对中文约 1 字符 ≈ 1.5-2 tokens，英文约 1 单词 ≈ 1-1.3 tokens
    使用偏保守的系数（略高估），确保不会超过实际限制
    """

    # 估算系数
    CHINESE_CHAR_RATIO = 1.8   # 1个中文字符 ≈ 1.8 tokens（偏保守）
    ENGLISH_WORD_RATIO = 1.3   # 1个英文单词 ≈ 1.3 tokens
    PUNCTUATION_RATIO = 1.0    # 标点 ≈ 1 token

    @classmethod
    def estimate(cls, text: str) -> int:
        """估算单段文本的 token 数

        Args:
            text: 输入文本

        Returns:
            估算的 token 数量
        """
        if not text:
            return 0

        tokens = 0.0

        # 1. 统计中文字符（含中文标点）
        chinese_chars = len(re.findall(r'[一-鿿　-〿＀-￯]', text))
        tokens += chinese_chars * cls.CHINESE_CHAR_RATIO

        # 2. 统计英文单词（连续字母序列）
        english_text = re.findall(r'[a-zA-Z]+', text)
        english_words = len(english_text)
        tokens += english_words * cls.ENGLISH_WORD_RATIO

        # 3. 剩余字符（数字、符号、空白等）按 1:1 估算
        remaining = len(text) - chinese_chars - sum(len(w) for w in english_text)
        # 不计算纯空白
        non_space_remaining = len(re.sub(r'\s', '', text)) - chinese_chars - sum(len(w) for w in english_text)
        if non_space_remaining > 0:
            tokens += non_space_remaining * cls.PUNCTUATION_RATIO

        # 4. 加上 message 结构开销（role 字段等，约4 tokens/条）
        return int(tokens)

    @classmethod
    def estimate_messages(cls, messages: list) -> int:
        """估算消息列表的总 token 数

        Args:
            messages: [{"role": "user", "content": "..."}, ...]

        Returns:
            估算的 token 总数（含消息结构开销）
        """
        total = 0
        for msg in messages:
            content = msg.get("content", "")
            total += cls.estimate(content)
            # 每条消息的 role 字段等结构开销 ≈ 4 tokens
            total += 4
        return total


class ConversationMemoryManager:
    """对话记忆管理器 — 追踪对话 token 数，在接近上下文极限时自动总结生成用户画像

    工作流程:
      should_summarize() → True → summarize() 生成用户画像 → build_profile_prompt() 注入
      should_clear()    → True → 清空 conversation_history，保留最近 N 轮过渡
    """

    # 默认阈值
    DEFAULT_MAX_TOKENS = 900_000       # 安全上限（DeepSeek 上限为 1M，留 10% 余量）
    DEFAULT_SUMMARIZE_TRIGGER = 0.70   # 达到 70% 时触发总结
    DEFAULT_CLEAR_TRIGGER = 0.92       # 达到 92% 时强制清空

    def __init__(
        self,
        api_key: str,
        model: str = "deepseek-chat",
        max_tokens: int = None,
        summarize_trigger: float = None,
        clear_trigger: float = None,
    ):
        """
        Args:
            api_key: DeepSeek API 密钥
            model: 使用的模型名
            max_tokens: 上下文 token 上限，默认 900,000
            summarize_trigger: 触发总结的阈值（占 max_tokens 的比例），默认 0.70
            clear_trigger: 触发清空历史的阈值，默认 0.92
        """
        self.api_key = api_key
        self.model = model
        self.base_url = "https://api.deepseek.com/v1/chat/completions"

        self.max_tokens = max_tokens or self.DEFAULT_MAX_TOKENS
        self.summarize_trigger = summarize_trigger or self.DEFAULT_SUMMARIZE_TRIGGER
        self.clear_trigger = clear_trigger or self.DEFAULT_CLEAR_TRIGGER

        # 运行时状态
        self.user_profile = {}          # 累积的用户画像
        self.summary_count = 0          # 总结次数
        self._last_summary_at_tokens = 0  # 上次总结时的 token 数
        self._summarized = False        # 当前轮是否已经总结过

    # ========== Token 估算 ==========

    def estimate_total(self, system_prompt: str, history: list) -> int:
        """估算当前上下文的总 token 数（system_prompt + 对话历史）

        Args:
            system_prompt: 系统提示词
            history: conversation_history 列表

        Returns:
            估算的总 token 数
        """
        total = TokenEstimator.estimate(system_prompt)
        total += TokenEstimator.estimate_messages(history)
        return total

    def estimate_current(self, system_prompt: str, history: list) -> dict:
        """详细估算当前上下文 token 分布

        Returns:
            {
                "system_tokens": int,
                "history_tokens": int,
                "total_tokens": int,
                "max_tokens": int,
                "usage_pct": float,        # 使用比例 0.0-1.0
                "should_summarize": bool,
                "should_clear": bool,
                "remaining": int,
            }
        """
        system_tokens = TokenEstimator.estimate(system_prompt)
        history_tokens = TokenEstimator.estimate_messages(history)
        total = system_tokens + history_tokens
        usage_pct = total / self.max_tokens

        return {
            "system_tokens": system_tokens,
            "history_tokens": history_tokens,
            "total_tokens": total,
            "max_tokens": self.max_tokens,
            "usage_pct": round(usage_pct, 4),
            "should_summarize": self._check_summarize(total, usage_pct),
            "should_clear": self._check_clear(total, usage_pct),
            "remaining": self.max_tokens - total,
        }

    # ========== 阈值判断 ==========

    def _check_summarize(self, total: int, usage_pct: float) -> bool:
        """判断是否应该触发总结"""
        return usage_pct >= self.summarize_trigger and not self._summarized

    def _check_clear(self, total: int, usage_pct: float) -> bool:
        """判断是否应该清空历史"""
        return usage_pct >= self.clear_trigger

    def should_summarize(self, system_prompt: str, history: list) -> bool:
        """检查是否达到总结阈值

        Args:
            system_prompt: 当前 system prompt
            history: 当前对话历史

        Returns:
            True 表示应该触发总结
        """
        total = self.estimate_total(system_prompt, history)
        usage_pct = total / self.max_tokens
        return self._check_summarize(total, usage_pct)

    def should_clear(self, system_prompt: str, history: list) -> bool:
        """检查是否达到清空阈值

        Args:
            system_prompt: 当前 system prompt
            history: 当前对话历史

        Returns:
            True 表示应该清空对话历史
        """
        total = self.estimate_total(system_prompt, history)
        usage_pct = total / self.max_tokens
        return self._check_clear(total, usage_pct)

    # ========== 核心：调用 LLM 总结 + 生成用户画像 ==========

    def summarize(
        self,
        system_prompt: str,
        history: list,
        character_name: str = "",
    ) -> dict:
        """调用 LLM 对当前对话进行总结，提取/更新用户画像

        将 system_prompt + conversation_history 发给 LLM，
        要求输出结构化的用户画像 JSON。

        Args:
            system_prompt: 角色的 system prompt
            history: 完整的 conversation_history
            character_name: 角色名称（用于标注上下文）

        Returns:
            {
                "user_profile": {
                    "name": "对方称呼",
                    "personality_traits": ["性格特征"],
                    "interests": ["兴趣爱好"],
                    "relationship_context": "与角色的关系描述",
                    "important_memories": ["用户提到的重要事件/信息"],
                    "preferences": {"分类": ["具体偏好"]},
                    "communication_style": "用户的交流风格"
                },
                "conversation_summary": "最近对话的内容总结",
                "key_topics": ["话题1", "话题2"],
                "mood_notes": "用户当前情绪状态备注"
            }
        """
        self.summary_count += 1

        # 构建总结专用提示词
        summarize_prompt = self._build_summarize_prompt(
            system_prompt, history, character_name
        )

        logger.info(
            f"[MemoryManager] 第 {self.summary_count} 次总结，"
            f"对话历史约 {TokenEstimator.estimate_messages(history)} tokens"
        )

        try:
            profile = self._call_llm_for_summary(summarize_prompt)

            # 合并到已有用户画像
            if self.user_profile:
                profile = self._merge_profiles(self.user_profile, profile)

            self.user_profile = profile
            self._summarized = True
            self._last_summary_at_tokens = TokenEstimator.estimate_messages(history)

            logger.info(f"[MemoryManager] 用户画像已更新: {json.dumps(profile, ensure_ascii=False)[:200]}...")
            return profile

        except Exception as e:
            logger.error(f"[MemoryManager] 总结失败: {e}")
            # 失败时返回已有画像（如果存在）
            return self.user_profile or self._empty_profile()

    def _build_summarize_prompt(
        self,
        system_prompt: str,
        history: list,
        character_name: str,
    ) -> str:
        """构建发送给 LLM 的总结 prompt"""
        # 截取对话历史的关键部分（取最近30轮对话，避免总结 prompt 本身过大）
        recent_history = history[-60:] if len(history) > 60 else history
        history_text = "\n".join(
            f"[{m['role']}]: {m['content']}" for m in recent_history
        )

        return f"""你是一个对话分析助手。请分析以下对话记录，提取关于「用户」的信息并生成用户画像。

== 角色设定（供参考）==
{system_prompt[:1500]}

== 对话记录 ==
{history_text[:8000]}

== 任务 ==
请根据以上对话，分析用户（对话中 role 为 user 的一方）的特征，输出 JSON：

{{
    "user_profile": {{
        "name": "对方的名字/称呼（未知填'未提及'）",
        "personality_traits": ["性格特征列表，如内向/外向/幽默/严肃等"],
        "interests": ["兴趣爱好列表"],
        "relationship_context": "用户与{character_name}的关系描述",
        "important_memories": ["用户提到的值得记住的重要事件、经历、计划"],
        "preferences": {{"分类名": ["具体偏好"]}},
        "communication_style": "用户的交流风格描述"
    }},
    "conversation_summary": "最近对话的简要总结（200字以内）",
    "key_topics": ["最近主要聊了哪些话题"],
    "mood_notes": "用户当前的情绪状态简短备注"
}}

要求:
1. 只提取对话中明确出现的信息，不要猜测
2. 对话总结要精炼，突出用户表达的关键信息和情感
3. important_memories 记录对未来对话可能有帮助的信息
4. 严格输出 JSON 格式，不要有 markdown 代码块标记"""

    def _call_llm_for_summary(self, prompt: str) -> dict:
        """调用 DeepSeek API 执行总结"""
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": "你是一个精确的对话分析助手。请严格按照要求输出 JSON 格式，不要添加任何其他内容。",
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.1,      # 低温度保证一致性
            "max_tokens": 1500,      # 足够输出完整的用户画像 JSON
            "top_p": 0.8,
            "stream": False,
        }

        response = requests.post(
            self.base_url, json=payload, headers=headers, timeout=60
        )
        response.raise_for_status()
        result = response.json()

        if "choices" not in result or not result["choices"]:
            raise ValueError("API 返回格式异常: 缺少 choices")

        content = result["choices"][0]["message"]["content"].strip()

        # 清理可能的 markdown 代码块标记
        if content.startswith("```"):
            # 去掉 ```json 或 ``` 开头
            content = re.sub(r"^```\w*\n?", "", content)
            # 去掉结尾的 ```
            content = re.sub(r"\n?```\s*$", "", content)

        # 尝试找到 JSON 对象的起止位置
        start = content.find("{")
        end = content.rfind("}")
        if start != -1 and end != -1 and end > start:
            content = content[start:end + 1]

        try:
            return json.loads(content)
        except json.JSONDecodeError:
            # 如果解析失败，返回原始内容作为摘要
            logger.warning(f"[MemoryManager] JSON 解析失败，使用原始输出: {content[:200]}")
            return {
                "user_profile": self.user_profile or {},
                "conversation_summary": content[:500],
                "key_topics": [],
                "mood_notes": "",
            }

    def _merge_profiles(self, old: dict, new: dict) -> dict:
        """合并新旧用户画像，新信息覆盖旧信息，列表合并去重"""
        if not old:
            return new

        merged = {}

        # 合并 user_profile
        old_up = old.get("user_profile", {})
        new_up = new.get("user_profile", {})

        merged_up = {}
        # 简单值：用新的覆盖
        for key in ["name", "relationship_context", "communication_style"]:
            new_val = new_up.get(key, "")
            old_val = old_up.get(key, "")
            merged_up[key] = new_val if new_val and new_val != "未提及" else old_val

        # 列表字段：合并去重
        for key in ["personality_traits", "interests", "important_memories"]:
            old_list = old_up.get(key, [])
            new_list = new_up.get(key, [])
            # 保序去重
            seen = set()
            merged_list = []
            for item in new_list + old_list:
                if item and item not in seen:
                    seen.add(item)
                    merged_list.append(item)
            merged_up[key] = merged_list

        # dict 字段（preferences）：深度合并
        old_prefs = old_up.get("preferences", {})
        new_prefs = new_up.get("preferences", {})
        merged_prefs = {}
        all_cats = set(list(old_prefs.keys()) + list(new_prefs.keys()))
        for cat in all_cats:
            old_items = old_prefs.get(cat, [])
            new_items = new_prefs.get(cat, [])
            seen = set()
            merged_items = []
            for item in new_items + old_items:
                if item and item not in seen:
                    seen.add(item)
                    merged_items.append(item)
            merged_prefs[cat] = merged_items
        merged_up["preferences"] = merged_prefs

        merged["user_profile"] = merged_up
        merged["conversation_summary"] = new.get("conversation_summary", "")
        merged["key_topics"] = new.get("key_topics", [])
        merged["mood_notes"] = new.get("mood_notes", "")

        return merged

    @staticmethod
    def _empty_profile() -> dict:
        return {
            "user_profile": {},
            "conversation_summary": "",
            "key_topics": [],
            "mood_notes": "",
        }

    # ========== 用户画像 → System Prompt 注入 ==========

    def build_profile_prompt(self, profile: dict = None) -> str:
        """将用户画像格式化为可注入 system prompt 的自然语言文本

        Args:
            profile: 用户画像 dict，为 None 时使用 self.user_profile

        Returns:
            格式化的画像文本，可直接拼接到 system prompt 末尾
        """
        p = profile or self.user_profile
        if not p:
            return ""

        up = p.get("user_profile", {})
        parts = []

        # 标题
        parts.append("=" * 40)
        parts.append("【持久化用户画像 — 以下信息来自对历史对话的总结】")

        # 基本信息
        name = up.get("name", "")
        if name and name != "未提及":
            parts.append(f"对方称呼: {name}")

        # 性格特征
        traits = up.get("personality_traits", [])
        if traits:
            parts.append(f"对方性格: {', '.join(traits[:8])}")

        # 兴趣爱好
        interests = up.get("interests", [])
        if interests:
            parts.append(f"对方爱好: {', '.join(interests[:10])}")

        # 关系描述
        rel = up.get("relationship_context", "")
        if rel:
            parts.append(f"与你的关系: {rel}")

        # 沟通风格
        style = up.get("communication_style", "")
        if style:
            parts.append(f"对方交流风格: {style}")

        # 重要记忆
        memories = up.get("important_memories", [])
        if memories:
            parts.append("对方提到的重要信息:")
            for mem in memories[-10:]:  # 最多10条
                parts.append(f"  · {mem}")

        # 偏好
        prefs = up.get("preferences", {})
        if prefs:
            prefs_lines = []
            for cat, items in prefs.items():
                if items:
                    prefs_lines.append(f"  {cat}: {', '.join(items[:8])}")
            if prefs_lines:
                parts.append("对方偏好:")
                parts.extend(prefs_lines)

        # 最近对话总结
        summary = p.get("conversation_summary", "")
        if summary:
            parts.append(f"\n最近对话回顾: {summary}")

        # 最近话题
        topics = p.get("key_topics", [])
        if topics:
            parts.append(f"最近聊天话题: {', '.join(topics[:8])}")

        # 情绪备注
        mood = p.get("mood_notes", "")
        if mood:
            parts.append(f"对方当前状态: {mood}")

        parts.append("（请自然地将以上信息融入对话，不要逐条复述或刻意提及）")
        parts.append("=" * 40)

        return "\n".join(parts)

    # ========== 清空管理 ==========

    def clear_history(self, history: list, keep_recent: int = 6) -> list:
        """清空对话历史，保留最近 N 条作为过渡

        Args:
            history: 当前 conversation_history
            keep_recent: 保留最近的消息条数（默认6条 = 3轮对话）

        Returns:
            裁切后的 conversation_history
        """
        self._summarized = False  # 重置标记，下一轮可再次触发总结

        if len(history) <= keep_recent:
            return history

        cleared = history[-keep_recent:]

        logger.info(
            f"[MemoryManager] 对话历史已清空: {len(history)} 条 → {len(cleared)} 条"
            f"（保留最近 {keep_recent} 条作为过渡）"
        )

        return cleared

    # ========== 便捷方法 ==========

    def stats(self, system_prompt: str, history: list) -> dict:
        """获取当前记忆管理器的完整状态"""
        info = self.estimate_current(system_prompt, history)
        info["summary_count"] = self.summary_count
        info["has_profile"] = bool(self.user_profile)
        info["profile_keys"] = list(self.user_profile.get("user_profile", {}).keys()) if self.user_profile else []
        return info

    def reset(self):
        """重置所有状态（用于新会话）"""
        self.user_profile = {}
        self.summary_count = 0
        self._last_summary_at_tokens = 0
        self._summarized = False


# ========== 自测入口 ==========

if __name__ == "__main__":
    print("=== TokenEstimator 测试 ===")
    test_texts = [
        "你好，今天天气真好",
        "Hello, how are you doing today?",
        "我喜欢吃火锅和烧烤，你呢？I also like pizza!",
        "嗯...今天工作好累啊。（叹气）",
    ]
    for t in test_texts:
        tokens = TokenEstimator.estimate(t)
        print(f"  [{tokens:>6} tokens] {t[:50]}")

    print("\n=== 消息列表估算测试 ===")
    test_msgs = [
        {"role": "system", "content": "你是流萤，一个温柔的女孩。"},
        {"role": "user", "content": "今天好累啊"},
        {"role": "assistant", "content": "嗯...辛苦了。（轻轻拍肩）要不要休息一下？"},
        {"role": "user", "content": "好的，你陪我说说话吧"},
        {"role": "assistant", "content": "好呢。（微微一笑）你想聊什么呢？"},
    ]
    msg_tokens = TokenEstimator.estimate_messages(test_msgs)
    print(f"  消息列表 total: {msg_tokens} tokens")

    print("\n=== ConversationMemoryManager 状态检查 ===")
    manager = ConversationMemoryManager(api_key="test-key")
    system_prompt = "你是流萤，一个温柔的女孩。" * 100  # 模拟较长的 system prompt
    history = test_msgs[1:]  # 不含 system 的历史

    stats = manager.stats(system_prompt, history)
    print(f"  System tokens: {stats['system_tokens']}")
    print(f"  History tokens: {stats['history_tokens']}")
    print(f"  Total: {stats['total_tokens']} / {stats['max_tokens']}")
    print(f"  Usage: {stats['usage_pct']:.2%}")
    print(f"  Should summarize: {stats['should_summarize']}")
    print(f"  Should clear: {stats['should_clear']}")

    print("\n=== 用户画像格式化测试 ===")
    test_profile = {
        "user_profile": {
            "name": "小明",
            "personality_traits": ["温柔", "有点害羞", "喜欢开玩笑"],
            "interests": ["打游戏", "看动漫", "吃火锅"],
            "relationship_context": "小明是流萤的恋人",
            "important_memories": ["小明上周生日", "小明喜欢猫咪", "小明最近在学编程"],
            "preferences": {
                "食物": ["火锅", "奶茶", "烧烤"],
                "爱好": ["原神", "崩铁"],
            },
            "communication_style": "说话比较随意，偶尔会撒娇",
        },
        "conversation_summary": "最近聊了小明的工作压力、周末计划去看电影、以及小明的生日派对。",
        "key_topics": ["工作压力", "周末计划", "生日派对"],
        "mood_notes": "最近工作比较累，但心情还不错",
    }
    profile_text = manager.build_profile_prompt(test_profile)
    print(profile_text)

    print("\n=== 清除历史测试 ===")
    long_history = [{"role": "user", "content": f"消息{i}"} for i in range(20)]
    long_history += [{"role": "assistant", "content": f"回复{i}"} for i in range(20)]
    print(f"  清空前: {len(long_history)} 条")
    cleared = manager.clear_history(long_history, keep_recent=6)
    print(f"  清空后: {len(cleared)} 条")
    print(f"  保留内容: {[m['content'] for m in cleared]}")
