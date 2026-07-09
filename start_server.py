"""
AI女友聊天服务 - 一键启动脚本
用法:
    python start_server.py                      # 默认 WebUI 模式 (0.0.0.0:8080)
    python start_server.py --mode cli           # 命令行聊天模式
    python start_server.py --port 9000          # 自定义端口
    python start_server.py --host 127.0.0.1     # 仅本机访问

启动后在浏览器打开 http://localhost:8080
Android 客户端连接: ws://<电脑IP>:8080/ws/chat
"""
import sys
import os
import argparse
import socket
import subprocess
from pathlib import Path

# 确保项目根目录在 path 中
PROJECT_ROOT = str(Path(__file__).parent)
sys.path.insert(0, PROJECT_ROOT)

# AIchat conda 环境 Python 路径
AICHAT_PYTHON = r"D:\Anaconda\envs\AIchat\python.exe"


def check_packages():
    """检查当前 Python 环境是否有必要的包，没有则尝试切换到 AIchat 环境"""
    try:
        import fastapi
        import uvicorn
        import websockets
        return True
    except ImportError:
        return False


def rerun_with_aichat():
    """使用 AIchat conda 环境重新运行当前脚本"""
    if not os.path.exists(AICHAT_PYTHON):
        print("[错误] AIchat conda 环境未找到:", AICHAT_PYTHON)
        print("[提示] 请先创建 conda 环境: conda create -n AIchat python=3.9")
        return False

    print(f"[信息] 切换到 AIchat 环境 (Python 3.9)...")
    print(f"[信息] 当前 Python: {sys.version}")
    print(f"[信息] 目标 Python: {AICHAT_PYTHON}")
    print()

    # 重新执行当前脚本，传递相同的参数
    cmd = [AICHAT_PYTHON, __file__] + sys.argv[1:]
    try:
        result = subprocess.run(cmd, cwd=PROJECT_ROOT)
        sys.exit(result.returncode)
    except KeyboardInterrupt:
        sys.exit(0)
    except Exception as e:
        print(f"[错误] 无法启动 AIchat 环境: {e}")
        return False


def get_lan_ip():
    """获取本机局域网 IP 地址"""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def is_port_available(host, port):
    """检查端口是否可用"""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind((host, port))
            return True
    except OSError:
        return False


def find_available_port(host, start_port, max_attempts=20):
    """查找可用端口，从 start_port 开始递增尝试"""
    for offset in range(max_attempts):
        port = start_port + offset
        if is_port_available(host, port):
            return port
    return None


def print_banner(host, port, original_port=None):
    """打印启动横幅和连接信息"""
    lan_ip = get_lan_ip()
    port_changed = original_port and original_port != port

    line = "=" * 50
    print(line, flush=True)
    print("       *  AI女友聊天服务 v2.0  *", flush=True)
    print("     WebSocket + REST API + Web UI", flush=True)
    print(line, flush=True)

    if port_changed:
        # 端口被占用时，醒目提示
        print(f"", flush=True)
        print(f"  ⚠️  端口 {original_port} 已被占用!", flush=True)
        print(f"  ⚠️  已自动切换到新端口 → {port}", flush=True)
        print(f"", flush=True)

    print(f"  ✅ 服务已启动!", flush=True)
    print(f"  🌐 本地访问: http://localhost:{port}", flush=True)
    print(f"  📱 局域网:   http://{lan_ip}:{port}", flush=True)
    print(f"  🔌 WebSocket: ws://{lan_ip}:{port}/ws/chat", flush=True)
    print(f"", flush=True)
    print(f"  👧 角色: 爱莉希雅 | 流萤 | 爱弥斯 | 若曦", flush=True)
    print(f"  💡 手机浏览器打开局域网地址即可聊天", flush=True)
    print(f"", flush=True)
    print(f"  Ctrl+C 停止服务", flush=True)
    print(line, flush=True)


def open_browser(url):
    """在默认浏览器中打开 URL"""
    try:
        import webbrowser
        webbrowser.open(url)
        print(f"  🚀 浏览器已自动打开: {url}", flush=True)
    except Exception:
        pass


def run_webui(args):
    """启动 WebUI 模式 - Web 服务器（自动处理端口冲突）"""
    host = args.host
    port = args.port

    if not is_port_available(host, port):
        new_port = find_available_port(host, port)
        if new_port is None:
            print(f"[错误] 端口 {port}~{port + 19} 全部被占用，无法启动服务")
            sys.exit(1)
        print(f"\n  ⚠️  端口 {port} 已被占用，自动切换到端口 {new_port}\n", flush=True)
        port = new_port

    print_banner(host, port, original_port=args.port)

    # 自动打开浏览器
    local_url = f"http://localhost:{port}"
    if args.open_browser:
        import threading
        threading.Thread(target=open_browser, args=(local_url,), daemon=True).start()

    import uvicorn
    uvicorn.run(
        "server.app:app",
        host=host,
        port=port,
        reload=not args.no_reload,
        log_level="info",
    )


def run_cli(args):
    """启动 CLI 模式 - 命令行聊天"""
    from Chat import AIGirlfriendTimeAware

    API_KEY = "sk-68c4551a55934440a9083484d902bde0"
    character = args.character

    girlfriend = AIGirlfriendTimeAware(api_key=API_KEY, character_name=character)

    print("=" * 44)
    print("     *  AI女友聊天 v2.0 (CLI模式)  *")
    print("=" * 44)
    print(f"  当前角色: {character}")
    print(f"  输入 '退出' 或 'bye' 结束对话")
    print()
    print(f"  Tip: 使用 --mode webui 切换到 Web 界面模式")
    print("=" * 44)

    while True:
        try:
            user_msg = input("\n你: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n\n她: 嗯...路上小心。我等你回来。")
            break

        if user_msg.lower() in ['退出', 'bye', '拜拜', '再见']:
            print(f"\n她: 嗯...路上小心。我等你回来。")
            break

        if not user_msg:
            continue

        print("[AI状态] 等待AI回复...")
        try:
            reply = girlfriend.chat(user_msg)
            print(f"她: {reply}")
        except Exception as e:
            print(f"她: 唔...网络好像有点问题（委屈），等会儿再试试吧~")
            print(f"[错误] {e}")


def main():
    parser = argparse.ArgumentParser(description="AI女友聊天服务")
    parser.add_argument(
        "--mode", default="webui", choices=["webui", "cli"],
        help="运行模式: webui (默认Web界面) | cli (命令行聊天)"
    )
    parser.add_argument("--host", default="0.0.0.0", help="绑定地址 (默认: 0.0.0.0, 仅webui模式)")
    parser.add_argument("--port", type=int, default=8080, help="端口 (默认: 8080, 仅webui模式, 被占用时自动递增)")
    parser.add_argument("--no-reload", action="store_true", help="禁用热重载 (仅webui模式)")
    parser.add_argument("--no-open", action="store_true", help="不自动打开浏览器 (仅webui模式)")
    parser.add_argument("--character", default="爱莉希雅", help="角色名称 (默认: 爱莉希雅, 仅cli模式)")
    parser.add_argument("--skip-env-check", action="store_true", help="跳过 Python 环境检查")
    args = parser.parse_args()

    # 将 --no-open 转为 open_browser 布尔值
    args.open_browser = not args.no_open

    # ========== Python 环境检查 ==========
    # 自动检测并切换到 AIchat conda 环境（如果当前环境缺少依赖）
    if not args.skip_env_check and not check_packages():
        print("[警告] 当前 Python 环境缺少必要依赖 (fastapi/uvicorn/websockets)")
        if os.path.exists(AICHAT_PYTHON):
            rerun_with_aichat()
            return
        else:
            print("[错误] 未找到 AIchat conda 环境")
            print("[提示] 请先安装依赖: pip install fastapi uvicorn websockets")
            print("[提示] 或跳过检查: python start_server.py --skip-env-check")
            sys.exit(1)

    # 确保数据目录存在
    os.makedirs("data/memory", exist_ok=True)
    os.makedirs("data/voices", exist_ok=True)

    if args.mode == "webui":
        run_webui(args)
    elif args.mode == "cli":
        run_cli(args)


if __name__ == "__main__":
    main()
