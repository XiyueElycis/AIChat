"""
AI女友 - WebSocket 聊天处理模块
处理实时双向聊天，注入记忆上下文到 AI Prompt
"""
import json
import sys
from pathlib import Path

# 确保项目根目录在 path 中
sys.path.insert(0, str(Path(__file__).parent.parent))

from fastapi import WebSocket, WebSocketDisconnect
from Chat import AIGirlfriendTimeAware, load_personality_config


class ChatSession:
    """单个聊天会话 - 封装角色实例和WebSocket连接"""

    def __init__(self, websocket: WebSocket, character_name: str, memory_store):
        self.websocket = websocket
        self.character_name = character_name
        self.memory_store = memory_store

        # 复用 DeepSeek API Key（从配置文件或环境变量读取）
        api_key = "sk-68c4551a55934440a9083484d902bde0"
        self.girlfriend = AIGirlfriendTimeAware(api_key=api_key, character_name=character_name)
        self.message_count = 0

    async def handle(self):
        """主消息循环"""
        await self.websocket.accept()
        await self._send_json({
            "type": "connected",
            "character": {
                "name": self.girlfriend.personality.get("name", self.character_name),
                "identity": self.girlfriend.personality.get("identity", ""),
                "traits": self.girlfriend.personality.get("traits", []),
            },
            "memory": self.memory_store.get_all_user_facts(),
        })

        try:
            while True:
                data = await self.websocket.receive_text()
                msg = json.loads(data)
                msg_type = msg.get("type", "chat")

                if msg_type == "chat":
                    await self._handle_chat(msg)
                elif msg_type == "memory_save":
                    await self._handle_memory_save(msg)
                elif msg_type == "memory_delete":
                    await self._handle_memory_delete(msg)
                elif msg_type == "memory_get":
                    await self._handle_memory_get()
                elif msg_type == "ping":
                    await self._send_json({"type": "pong"})
                else:
                    await self._send_json({"type": "error", "content": f"未知消息类型: {msg_type}"})

        except WebSocketDisconnect:
            print(f"[WebSocket] 客户端断开连接")
        except Exception as e:
            print(f"[WebSocket] 错误: {e}")
            try:
                await self._send_json({"type": "error", "content": str(e)})
            except Exception:
                pass

    async def _handle_chat(self, msg):
        """处理聊天消息"""
        user_input = msg.get("content", "").strip()
        if not user_input:
            return

        # 记录用户消息
        self.memory_store.add_chat_message("user", user_input)
        self.message_count += 1

        # 注入记忆上下文
        memory_ctx = self.memory_store.build_memory_context(self.character_name)
        if hasattr(self.girlfriend, 'set_memory_context'):
            self.girlfriend.set_memory_context(memory_ctx)
        elif memory_ctx:
            # 直接在long_term_memory中注入
            self.girlfriend.long_term_memory["_memory_context"] = memory_ctx

        # 发送思考中状态
        await self._send_json({"type": "thinking"})

        # 调用 AI 生成回复
        try:
            reply = self.girlfriend.chat(user_input)
        except Exception as e:
            reply = f"唔...出错了（委屈）: {str(e)[:80]}"

        # 记录AI回复
        self.memory_store.add_chat_message("assistant", reply)

        # 发送回复
        await self._send_json({"type": "reply", "content": reply})

        # 检查是否需要自动提取事实
        pending = self.memory_store.get_pending_messages()
        if len(pending) >= 5:
            await self._auto_extract_facts(pending)

    async def _handle_memory_save(self, msg):
        """手动保存记忆"""
        key = msg.get("key", "")
        value = msg.get("value", "")
        category = msg.get("category", "general")
        if key and value:
            self.memory_store.save_user_fact(key, value, category)
            await self._send_json({
                "type": "memory_updated",
                "action": "saved",
                "key": key,
                "facts": self.memory_store.get_all_user_facts(),
            })

    async def _handle_memory_delete(self, msg):
        """删除记忆"""
        key = msg.get("key", "")
        if key:
            self.memory_store.delete_user_fact(key)
            await self._send_json({
                "type": "memory_updated",
                "action": "deleted",
                "key": key,
                "facts": self.memory_store.get_all_user_facts(),
            })

    async def _handle_memory_get(self):
        """获取所有记忆"""
        await self._send_json({
            "type": "memory_data",
            "facts": self.memory_store.get_all_user_facts(),
            "preferences": self.memory_store.get_preferences(),
            "extracted": self.memory_store.get_extracted_facts(),
        })

    async def _auto_extract_facts(self, messages):
        """自动从对话中提取用户信息"""
        import requests

        combined = "\n".join(messages[-5:])
        prompt = f"""分析以下对话，提取关于用户的基本信息和喜好。只提取明确提到的内容，不要猜测。

对话:
{combined}

请以JSON格式返回，格式如下（没有提取到的字段返回空数组）:
{{
    "basic_info": [{{"key": "字段名", "value": "字段值"}}],
    "preferences": [{{"category": "分类(如食物/爱好/习惯)", "item": "具体内容"}}]
}}

只返回JSON，不要其他内容。如果没有可提取的信息，返回空对象。"""

        try:
            response = requests.post(
                "https://api.deepseek.com/v1/chat/completions",
                headers={
                    "Authorization": "Bearer sk-68c4551a55934440a9083484d902bde0",
                    "Content-Type": "application/json",
                },
                json={
                    "model": "deepseek-chat",
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.1,
                    "max_tokens": 300,
                },
                timeout=15,
            )
            result = response.json()
            content = result["choices"][0]["message"]["content"].strip()

            # 清理 markdown 代码块标记
            if content.startswith("```"):
                content = content.split("\n", 1)[1]
                if content.endswith("```"):
                    content = content[:-3]

            data = json.loads(content)

            # 保存提取结果
            facts_saved = []
            for info in data.get("basic_info", []):
                self.memory_store.save_user_fact(info["key"], info["value"])
                facts_saved.append(info)

            for pref in data.get("preferences", []):
                self.memory_store.add_preference(
                    pref["category"], pref["item"]
                )
                facts_saved.append(pref)

            self.memory_store.clear_pending_messages()

            if facts_saved:
                await self._send_json({
                    "type": "memory_auto_extracted",
                    "facts": facts_saved,
                })

        except Exception:
            # 静默失败，不影响正常聊天
            pass

    async def _send_json(self, data):
        """安全发送JSON消息"""
        try:
            await self.websocket.send_text(json.dumps(data, ensure_ascii=False))
        except Exception:
            pass


async def websocket_endpoint(websocket: WebSocket, character: str = "爱莉希雅"):
    """WebSocket端点入口 - 由FastAPI路由调用"""
    from server.memory_store import MemoryStore

    store = MemoryStore()
    session = ChatSession(websocket, character, store)
    await session.handle()
