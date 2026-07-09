"""
AI女友 - 文字聊天模块
基于DeepSeek API实现角色扮演对话
支持多种人格: 基础版 / Pro版(情绪) / 时间感知版 / Debug版
角色配置从 config/personality.json 加载，可自由添加/修改角色

用法:
    python Chat.py
    或指定角色: AIGirlfriendTimeAware(api_key="...", character_name="流萤")
"""
import requests
import time
import json
import logging
import datetime
from pathlib import Path
from memory_manager import ConversationMemoryManager

# Prompt中强制禁止的模式，让AI更像真人而非助手
ANTI_PATTERNS = [
    "用'您'称呼", "总问'怎么了'或'为什么'",
    "解释原理", "说教语气", "过度使用emoji",
    "每句都带表情", "回复超过50字", "用专业术语",
    "说'根据我的理解'或'作为AI'", "给123条建议"
]

# 配置文件路径
CONFIG_DIR = Path(__file__).parent / "config"
PERSONALITY_CONFIG_PATH = CONFIG_DIR / "personality.json"


def load_personality_config(character_name=None):
    """从 JSON 配置文件加载角色人格设定
    Args:
        character_name: 角色名，为None时使用配置中的 active_character
    Returns:
        dict: 包含角色所有设定的字典
    """
    try:
        with open(PERSONALITY_CONFIG_PATH, "r", encoding="utf-8") as f:
            config = json.load(f)

        if character_name is None:
            character_name = config.get("active_character", "流萤")

        characters = config.get("characters", {})
        if character_name in characters:
            print(f"[角色] 已加载: {character_name}")
            return characters[character_name]
        else:
            available = list(characters.keys())
            print(f"[警告] 角色 '{character_name}' 不存在，可用: {available}")
            if available:
                return characters[available[0]]
    except FileNotFoundError:
        print(f"[警告] 配置文件不存在: {PERSONALITY_CONFIG_PATH}")
        print("[提示] 使用默认角色设定")
    except json.JSONDecodeError as e:
        print(f"[警告] 配置文件格式错误: {e}")
        print("[提示] 使用默认角色设定")
    except Exception as e:
        print(f"[警告] 加载配置失败: {e}")

    return None


def get_default_personality():
    """获取默认角色设定（配置文件不存在时的兜底）"""
    return {
        "name": "若曦",
        "gender": "女",
        "age": "24",
        "origin": "原创角色",
        "identity": "正在学烘焙的插画师",
        "traits": ["温柔", "会撒娇", "有点小脾气"],
        "loved_one": "用户",
        "loved_one_role": "恋人",
        "background": "一个正在学烘焙的插画师，喜欢猫猫和奶茶",
        "speaking_style": "说话简短自然，多用语气词~ 不爱说教，喜欢反问和调侃",
        "actions": ["（蹭蹭）", "（眨眼）", "（哼！）", "（脸红）", "（偷笑）"],
        "api_params": {
            "temperature": 0.8,
            "max_tokens": 80,
            "top_p": 0.9,
            "frequency_penalty": 1.2,
            "presence_penalty": 0.6,
        },
        "mood_keywords": {
            "positive": ["爱你", "抱抱", "乖", "想你", "喜欢", "开心"],
            "negative": ["滚", "烦", "别理我", "走开", "讨厌"],
        },
    }


class AIGirlfriend:
    """AI女友基类 - 使用DeepSeek Chat API进行角色扮演对话
    角色设定从 config/personality.json 自动加载
    """

    def __init__(self, api_key, model="deepseek-chat", character_name=None):
        """
        Args:
            api_key: DeepSeek API密钥
            model: 模型名 (deepseek-chat / deepseek-coder)
            character_name: 角色名，对应 personality.json 中的 characters 键名
                           为 None 时使用配置中的 active_character
        """
        self.api_key = api_key
        self.model = model
        self.base_url = "https://api.deepseek.com/v1/chat/completions"
        self.conversation_history = []
        self.long_term_memory = {}

        # 从 JSON 加载角色配置，失败时回退到默认
        config = load_personality_config(character_name)

        if config is None:
            config = get_default_personality()

        # 将配置展开为实例属性，方便子类访问
        self.personality = config
        self.character_name = config["name"]
        self.api_params = config.get("api_params", {})
        self.mood_keywords = config.get("mood_keywords", {})
        self._injected_memory = ""  # 外部注入的记忆上下文

        # 对话记忆管理器 - 在接近上下文极限时自动总结生成用户画像
        self.memory_manager = ConversationMemoryManager(api_key=api_key, model=model)

        print(f"[信息] 角色已就绪: {self.character_name}")
        print(f"[记忆] 记忆管理器已初始化 (上限={self.memory_manager.max_tokens:,} tokens, "
              f"总结阈值={self.memory_manager.summarize_trigger:.0%}, "
              f"清空阈值={self.memory_manager.clear_trigger:.0%})")

    def add_to_memory(self, key, value):
        """添加持久化记忆，让AI记住用户的偏好和习惯"""
        self.long_term_memory[key] = value

    def set_memory_context(self, memory_text):
        """注入外部记忆上下文（由 server/memory_store.py 提供）
        Args:
            memory_text: 格式化的记忆文本，将注入到 system prompt 末尾
        """
        self._injected_memory = memory_text

    def _build_system_prompt(self):
        """构建系统级人格Prompt，定义AI的行为规则和说话方式"""
        p = self.personality

        # 基础身份
        prompt_parts = [
            f"你是{p['name']}，{p.get('gender', '女')}，{p.get('age', '')}。",
            f"身份: {p.get('identity', '')}。",
            f"来源: {p.get('origin', '')}。",
        ]

        # 背景经历
        bg = p.get('background', '')
        if bg:
            prompt_parts.append(f"背景: {bg}")

        # 性格特征
        traits = p.get('traits', [])
        if traits:
            prompt_parts.append(f"性格: {'、'.join(traits)}。")

        # 喜欢的人
        loved = p.get('loved_one', '')
        loved_role = p.get('loved_one_role', '')
        if loved:
            prompt_parts.append(f"喜欢的人是{loved}（{loved_role}）。")

        # 说话风格
        style = p.get('speaking_style', '')
        if style:
            prompt_parts.append(f"说话风格: {style}")

        # 动作库
        actions = p.get('actions', [])
        if actions:
            prompt_parts.append(f"可用动作: {', '.join(actions)}")

        base_prompt = "\n".join(prompt_parts)

        # 通用行为规则
        rules = """
重要规则:
1. 回复要短！控制在30字以内，最多不超过50字
2. 多用口语化表达: 嗯嗯、唔、呀、啦、嘛、~ 等
3. 适当使用上面列出的动作来表达情绪
4. 会主动关心对方，但不说教
5. 偶尔展现角色特有的性格：温柔中带着坚韧
6. 不要总问"怎么了"，要会接话题
7. 记住：你是女朋友，不是客服！
示例对话:
用户: "今天好累啊"
你: "嗯...辛苦了。（轻轻拍肩）要不要休息一下？"
用户: "我去忙了"
你: "好呢，注意身体。我等你回来。"
用户: "想你了"
你: "（微微一笑）我也想你。看到你就很开心呢。" """

        base_prompt += rules

        # 追加长期记忆
        if self.long_term_memory:
            memory_str = f"\n\n你记住的用户信息: {json.dumps(self.long_term_memory, ensure_ascii=False)}"
            base_prompt += memory_str

        # 追加外部注入的持久化记忆上下文
        if self._injected_memory:
            base_prompt += "\n\n========== 持久化记忆（来自数据库）=========="
            base_prompt += self._injected_memory

        return base_prompt

    def chat(self, user_input):
        """发送用户消息到DeepSeek API并获取AI回复
        集成记忆管理器：在接近上下文极限时自动总结→生成用户画像→清空历史
        """
        self.conversation_history.append({"role": "user", "content": user_input})

        # 构建 system prompt（供 token 估算和实际请求使用）
        system_prompt = self._build_system_prompt()

        # ========== Token 感知的记忆管理 ==========
        # 阶段1: 接近上限 → 调用 LLM 总结对话、生成用户画像
        if self.memory_manager.should_summarize(system_prompt, self.conversation_history):
            print(f"\n[记忆] ⏳ 上下文接近上限，正在总结对话并生成用户画像...")
            try:
                profile = self.memory_manager.summarize(
                    system_prompt, self.conversation_history, self.character_name
                )
                # 将用户画像注入到 system prompt（叠加在外部注入的数据库记忆之上）
                profile_text = self.memory_manager.build_profile_prompt(profile)
                if self._injected_memory:
                    self._injected_memory += "\n\n" + profile_text
                else:
                    self._injected_memory = profile_text
                print(f"[记忆] ✅ 用户画像已生成 (累计总结 {self.memory_manager.summary_count} 次)")
            except Exception as e:
                print(f"[记忆] ⚠️ 总结失败: {e}")

            # 重新构建 system prompt（包含新注入的用户画像）
            system_prompt = self._build_system_prompt()

        # 阶段2: 达到极限 → 清空对话历史，保留最近3轮作为过渡
        if self.memory_manager.should_clear(system_prompt, self.conversation_history):
            old_len = len(self.conversation_history)
            self.conversation_history = self.memory_manager.clear_history(
                self.conversation_history, keep_recent=6
            )
            print(f"[记忆] 🗑️ 对话历史已清空: {old_len} → {len(self.conversation_history)} 条")

        # 输出 token 使用状态（每轮）
        stats = self.memory_manager.stats(system_prompt, self.conversation_history)
        print(f"[记忆] Token: {stats['total_tokens']:,} / {stats['max_tokens']:,} "
              f"({stats['usage_pct']:.1%}) | 总结次数: {stats['summary_count']}")

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        # 从角色配置中读取API参数，未配置则使用默认值
        params = self.api_params
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                *self.conversation_history
            ],
            "temperature": params.get("temperature", 0.7),
            "max_tokens": params.get("max_tokens", 80),
            "top_p": params.get("top_p", 0.85),
            "frequency_penalty": params.get("frequency_penalty", 1.3),
            "presence_penalty": params.get("presence_penalty", 0.6),
            "stream": False
        }

        print("[AI状态] 正在组织语言...")
        try:
            print("[AI状态] 正在发送请求...")
            response = requests.post(self.base_url, json=payload, headers=headers, timeout=30)
            response.raise_for_status()
            result = response.json()
            print("[AI状态] 正在解析回复...")

            if not isinstance(result, dict) or 'choices' not in result:
                return "唔...我有点懵了（挠头），没看懂你的话~"

            choices = result.get('choices', [])
            if not choices or 'message' not in choices[0] or 'content' not in choices[0]['message']:
                return "唔...不知道该怎么回啦（委屈）"

            ai_reply = choices[0]['message']['content']
            ai_reply = ai_reply.strip().strip('"').strip()

            self.conversation_history.append({"role": "assistant", "content": ai_reply})

            print("[AI状态] 回复已生成~\n")
            return ai_reply

        except requests.exceptions.JSONDecodeError:
            print("[AI状态] 解析出错...")
            return f"唔...消息解析出错了（委屈）: 响应不是合法JSON"
        except requests.exceptions.HTTPError as e:
            print("[AI状态] 网络错误...")
            err_detail = str(e)[:50]
            return f"唔...网络出错了（委屈）: {err_detail}"
        except requests.exceptions.Timeout:
            print("[AI状态] 请求超时...")
            return "唔...等太久啦（嘟嘴），我没收到消息~"
        except Exception as e:
            print("[AI状态] 发生异常...")
            err_detail = str(e)[:50]
            return f"唔...出错了（委屈）: {err_detail}"


class AIGirlfriendPro(AIGirlfriend):
    """增强版AI女友 - 增加情绪系统"""

    def __init__(self, api_key, model="deepseek-chat", character_name=None):
        super().__init__(api_key, model, character_name)
        self.mood = 0.6
        self.mood_decay = 0.05

    def update_mood(self, user_input):
        """根据用户输入中的关键词调整情绪值，关键词从角色配置中读取"""
        positive_words = self.mood_keywords.get("positive", [])
        negative_words = self.mood_keywords.get("negative", [])

        if any(word in user_input for word in negative_words):
            self.mood -= 0.3
        elif any(word in user_input for word in positive_words):
            self.mood += 0.2

        self.mood = max(0, min(1, self.mood))

    def _build_system_prompt(self):
        """在prompt中加入情绪描述"""
        base_prompt = super()._build_system_prompt()
        if self.mood < 0.3:
            mood_hint = "\n\n（当前心情低落，语气中带着忧郁和不安）"
        elif self.mood > 0.8:
            mood_hint = "\n\n（当前心情很好，语气温暖，笑容多了起来）"
        else:
            mood_hint = ""
        return base_prompt + mood_hint

    def chat(self, user_input):
        """先更新情绪，再调用父类聊天逻辑"""
        self.update_mood(user_input)
        return super().chat(user_input)


class AIGirlfriendTimeAware(AIGirlfriend):
    """时间感知版AI女友 - 根据当前时间调整说话语境"""

    def _build_system_prompt(self):
        """在基础prompt后追加时间上下文信息"""
        base = super()._build_system_prompt()

        now = datetime.datetime.now()
        hour = now.hour

        if 6 <= hour < 10:
            time_context = f"\n\n当前时间: 早上{hour}点，用户刚起床"
        elif 10 <= hour < 14:
            time_context = f"\n\n当前时间: 中午{hour}点，该吃午饭了"
        elif 18 <= hour < 22:
            time_context = f"\n\n当前时间: 晚上{hour}点，语气温柔一点"
        elif 22 <= hour or hour < 2:
            time_context = f"\n\n当前时间: 深夜{hour}点，催用户早点休息"
        else:
            time_context = f"\n\n当前时间: 下午{hour}点"

        return base + time_context


logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    filename='girlfriend_chat.log',
    encoding='utf-8'
)


class DebugAIGirlfriend(AIGirlfriend):
    """调试版AI女友 - 将对话记录到日志文件"""

    def chat(self, user_input):
        logging.info(f"用户输入: {user_input}")
        reply = super().chat(user_input)
        logging.info(f"AI回复: {reply}")
        logging.info(f"当前心情: {getattr(self, 'mood', 'N/A')}")
        return reply


# ============= 交互式命令行入口 =============
if __name__ == "__main__":
    API_KEY = "sk-68c4551a55934440a9083484d902bde0"

    # 选择角色: 流萤(默认) 或 若曦
    character = "爱莉希雅"

    girlfriend = AIGirlfriendTimeAware(api_key=API_KEY, character_name=character)

    print("=" * 30)
    print(f"AI女友已启动！当前角色: {character}")
    print("输入 '退出' 或 'bye' 结束对话")
    print("=" * 30)

    while True:
        user_msg = input("\n你: ").strip()

        if user_msg.lower() in ['退出', 'bye', '拜拜', '再见']:
            print(f"\n她: 嗯...路上小心。我等你回来。")
            break

        if not user_msg:
            continue

        time.sleep(0.5)

        print("[AI状态] 等待AI回复...")
        reply = girlfriend.chat(user_msg)
        print(f"她: {reply}")