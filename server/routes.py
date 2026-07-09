"""
AI女友 - REST API 路由模块
提供角色列表、聊天历史、记忆管理等 HTTP 接口
"""
import json
from pathlib import Path
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional

from server.memory_store import MemoryStore

router = APIRouter(prefix="/api", tags=["api"])


# ========== 请求/响应模型 ==========

class ChatRequest(BaseModel):
    message: str
    character: str = "爱莉希雅"

class ChatResponse(BaseModel):
    reply: str
    character: str

class MemorySaveRequest(BaseModel):
    key: str
    value: str
    category: str = "general"

class PreferenceAddRequest(BaseModel):
    category: str
    item: str
    note: str = ""


# ========== 角色 ==========

@router.get("/characters")
async def get_characters():
    """获取所有可用角色列表"""
    config_path = Path(__file__).parent.parent / "config" / "personality.json"
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            config = json.load(f)
        characters = {}
        for name, data in config.get("characters", {}).items():
            characters[name] = {
                "name": data.get("name", name),
                "gender": data.get("gender", ""),
                "age": data.get("age", ""),
                "origin": data.get("origin", ""),
                "identity": data.get("identity", ""),
                "traits": data.get("traits", []),
                # 不返回完整背景和说话风格，前端选择后再加载
            }
        return {
            "active": config.get("active_character", "爱莉希雅"),
            "characters": characters,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"加载角色配置失败: {e}")


@router.get("/characters/{name}")
async def get_character_detail(name: str):
    """获取单个角色的完整信息（含头像风格提示）"""
    config_path = Path(__file__).parent.parent / "config" / "personality.json"
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            config = json.load(f)
        chars = config.get("characters", {})
        if name not in chars:
            raise HTTPException(status_code=404, detail=f"角色 '{name}' 不存在")
        char = chars[name]
        return {
            "name": char.get("name"),
            "identity": char.get("identity"),
            "origin": char.get("origin"),
            "traits": char.get("traits", []),
            "speaking_style": char.get("speaking_style"),
            "background": char.get("background"),
            "actions": char.get("actions", []),
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ========== 聊天 (HTTP 备选) ==========

@router.post("/chat", response_model=ChatResponse)
async def chat_http(req: ChatRequest):
    """HTTP 方式发送聊天消息（WebSocket 推荐用于实时聊天）"""
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from Chat import AIGirlfriendTimeAware

    gf = AIGirlfriendTimeAware(
        api_key="sk-68c4551a55934440a9083484d902bde0",
        character_name=req.character,
    )

    reply = gf.chat(req.message)
    return ChatResponse(reply=reply, character=req.character)


# ========== 记忆管理 ==========

@router.get("/memory")
async def get_memory():
    """获取所有用户画像和偏好"""
    store = MemoryStore()
    return {
        "facts": store.get_all_user_facts(),
        "preferences": store.get_preferences(),
        "extracted_facts": store.get_extracted_facts(),
    }


@router.post("/memory")
async def save_memory(req: MemorySaveRequest):
    """手动保存一条用户信息"""
    store = MemoryStore()
    store.save_user_fact(req.key, req.value, req.category)
    return {"status": "ok", "key": req.key}


@router.delete("/memory/{key}")
async def delete_memory(key: str):
    """删除一条用户信息"""
    store = MemoryStore()
    store.delete_user_fact(key)
    return {"status": "ok", "key": key}


@router.post("/preferences")
async def add_preference(req: PreferenceAddRequest):
    """添加用户偏好"""
    store = MemoryStore()
    store.add_preference(req.category, req.item, req.note)
    return {"status": "ok"}


@router.get("/preferences")
async def get_preferences(category: Optional[str] = None):
    """获取用户偏好"""
    store = MemoryStore()
    return {"preferences": store.get_preferences(category)}


# ========== 聊天历史 ==========

@router.get("/history")
async def get_history(limit: int = 50):
    """获取最近聊天记录"""
    store = MemoryStore()
    return {
        "messages": store.get_recent_history(limit),
        **store.get_history_summary(),
    }


# ========== 健康检查 ==========

@router.get("/health")
async def health_check():
    """健康检查端点（供 Android 客户端测试连接）"""
    import socket
    hostname = socket.gethostname()
    return {
        "status": "ok",
        "service": "AI女友聊天服务",
        "hostname": hostname,
    }
