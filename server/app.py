"""
AI女友 - FastAPI 应用主入口
启动 WebSocket 聊天服务和 REST API

用法:
    uvicorn server.app:app --host 0.0.0.0 --port 8080
    或运行 start_server.py
"""
import sys
from pathlib import Path

# 将项目根目录加入路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from fastapi import FastAPI, WebSocket
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from server.routes import router
from server.websocket_handler import websocket_endpoint

# 创建 FastAPI 应用
app = FastAPI(
    title="AI女友聊天服务",
    description="基于DeepSeek API的AI女友角色扮演聊天服务",
    version="2.0.0",
)

# CORS 允许跨域（Android WebView / 局域网浏览器）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册 REST API 路由
app.include_router(router)

# WebSocket 端点
@app.websocket("/ws/chat")
async def ws_chat(websocket: WebSocket, character: str = "爱莉希雅"):
    """WebSocket 聊天端点
    连接: ws://<ip>:8080/ws/chat?character=爱莉希雅
    可用角色: 流萤, 爱莉希雅, 爱弥斯, 若曦
    """
    await websocket_endpoint(websocket, character)


# ========== 静态文件服务（Web前端） ==========

WEB_DIR = Path(__file__).parent.parent / "web"


@app.get("/")
async def serve_index():
    """提供前端主页"""
    return FileResponse(WEB_DIR / "index.html")


# 挂载静态资源（CSS, JS）
if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")


# ========== 启动入口 ==========

if __name__ == "__main__":
    import uvicorn
    print("=" * 44)
    print("     *  AI女友聊天服务 v2.0  *")
    print("   WebSocket + REST API + Web UI")
    print("=" * 44)
    uvicorn.run(
        "server.app:app",
        host="0.0.0.0",
        port=8080,
        reload=True,
        log_level="info",
    )
