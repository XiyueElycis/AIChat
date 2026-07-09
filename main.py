"""
AI女友智能体 - 主入口程序
整合三大功能模块的统一菜单界面:
  - 文字聊天 (基于Chat.py)
  - 视觉功能 (摄像头 + YOLOv8人脸识别)
  - 语音功能 (语音识别 + 语音合成)
支持本地模式和API模式切换

用法:
    python main.py        # 启动统一菜单
    python Chat.py        # 直接进入文字聊天
"""
import sys
import os
import json
from pathlib import Path

# 将项目根目录加入Python搜索路径，确保子模块可以相互导入
sys.path.insert(0, str(Path(__file__).parent))

# DeepSeek API密钥 - 从 https://platform.deepseek.com/ 获取
API_KEY = "sk-68c4551a55934440a9083484d902bde0"


def show_banner():
    """显示程序启动横幅"""
    print("""
╔══════════════════════════════════════╗
║        ✨ AI女友智能体 ✨            ║
║   视觉 + 语音 + 文字 三合一         ║
╚══════════════════════════════════════╝
""")


def mode_text():
    """文字聊天模式 - 使用DeepSeek API进行角色扮演对话
    支持三种AI人格版本切换: 基础版 / Pro版(情绪) / 时间感知版
    角色从 config/personality.json 加载
    """
    from Chat import AIGirlfriend, AIGirlfriendPro, AIGirlfriendTimeAware, load_personality_config

    # 读取可用角色列表
    config = load_personality_config("流萤")  # 触发配置加载
    available_source = Path(__file__).parent / "config" / "personality.json"
    if available_source.exists():
        try:
            with open(available_source, "r", encoding="utf-8") as f:
                raw = json.load(f)
            chars = list(raw.get("characters", {}).keys())
        except Exception:
            chars = ["流萤", "若曦"]
    else:
        chars = ["流萤", "若曦"]

    print("选择角色:")
    for i, name in enumerate(chars, 1):
        print(f"  {i}. {name}")
    char_choice = input(f"请选择 (1-{len(chars)}，默认1): ").strip() or "1"
    try:
        character_name = chars[int(char_choice) - 1]
    except (ValueError, IndexError):
        character_name = chars[0]

    print(f"\n选择AI版本:")
    print("1. 基础版")
    print("2. Pro版 (情绪系统)")
    print("3. 时间感知版")
    choice = input("请选择 (1/2/3): ").strip()

    # 版本映射: 选择->(名称, 工厂函数)
    version_map = {
        "1": ("基础版", lambda: AIGirlfriend(api_key=API_KEY, character_name=character_name)),
        "2": ("Pro版", lambda: AIGirlfriendPro(api_key=API_KEY, character_name=character_name)),
        "3": ("时间感知版", lambda: AIGirlfriendTimeAware(api_key=API_KEY, character_name=character_name)),
    }

    name, factory = version_map.get(choice, version_map["3"])
    gf = factory()
    print(f"[{name}] {gf.personality['name']} 已就绪")
    print("输入 '退出' 或 'bye' 结束对话")

    while True:
        user_msg = input("\n你: ").strip()
        if user_msg.lower() in ['退出', 'bye', '拜拜', '再见']:
            print("\n她: 唔...要走了嘛？拜拜啦~")
            break
        if not user_msg:
            continue
        import time
        time.sleep(0.3)  # 模拟思考延迟
        reply = gf.chat(user_msg)
        print(f"她: {reply}")


def mode_vision():
    """视觉功能模式 - 包含摄像头测试、人脸采集、模型训练、视觉聊天等"""
    print("选择视觉模式:")
    print("1. 摄像头测试")
    print("2. 人脸数据采集")
    print("3. 训练人脸识别模型")
    print("4. 视觉聊天 - 本地版")
    print("5. 视觉聊天 - API版")
    choice = input("请选择 (1-5): ").strip()

    if choice == "1":
        from camera_test import test_camera, list_cameras
        print("a. 列出所有摄像头")
        print("b. 测试默认摄像头")
        sub = input("请选择 (a/b): ").strip().lower()
        if sub == "a":
            list_cameras()
        else:
            test_camera()

    elif choice == "2":
        # 采集人脸数据用于YOLOv8训练
        from vision.train_face import FaceDataCollector
        name = input("人物名称: ").strip()
        count = int(input("采集数量 (默认100): ").strip() or "100")
        collector = FaceDataCollector()
        collector.collect_samples(name, count)

    elif choice == "3":
        # 训练YOLOv8人脸识别模型
        from vision.train_face import FaceTrainer
        trainer = FaceTrainer()
        trainer.train()

    elif choice == "4":
        # 本地版视觉聊天：规则引擎生成回复
        from vision.vision_chat import VisionChat
        vc = VisionChat()
        vc.start()

    elif choice == "5":
        # API版视觉聊天：DeepSeek生成回复
        from vision.vision_chat_api import VisionChatAPI
        print("选择AI版本:")
        print("1. 基础版  2. Pro版(情绪)  3. 时间感知版")
        pt = input("请选择 (1/2/3): ").strip()
        pt_map = {"1": "basic", "2": "pro", "3": "time"}
        vc = VisionChatAPI(
            api_key=API_KEY,
            personality_type=pt_map.get(pt, "time"),
        )
        vc.start()


def mode_voice():
    """语音功能模式 - 包含录音采集、音色配置、语音聊天等
    本地版和API版已拆分为独立文件
    """
    print("选择语音模式:")
    print("1. 录制声音样本")
    print("2. 配置Edge TTS音色 (API版)")
    print("3. 列出Edge TTS可用声音 (API版)")
    print("4. 语音聊天 - 本地版")
    print("5. 语音聊天 - API版")
    choice = input("请选择 (1-5): ").strip()

    if choice == "1":
        # 录制角色声音样本 - 本地采集
        from voice.train_voice import VoiceSampleCollector
        name = input("角色名称: ").strip()
        samples = int(input("样本数量 (默认20): ").strip() or "20")
        collector = VoiceSampleCollector()
        collector.record_samples(name, sample_count=samples)

    elif choice == "2":
        # API版: 根据性格类型配置Edge TTS音色
        from voice.train_voice_api import VoiceClonerAPI
        print("选择性格类型:")
        print("1. 温柔型  2. 活泼型  3. 傲娇型  4. 高冷型")
        pt = input("请选择 (1-4): ").strip()
        pt_map = {"1": "温柔型", "2": "活泼型", "3": "傲娇型", "4": "高冷型"}
        name = pt_map.get(pt, "温柔型")
        cloner = VoiceClonerAPI()
        cloner.clone_via_edge_tts(name)

    elif choice == "3":
        # API版: 列出Edge TTS所有可用中文女声音色
        from voice.train_voice_api import EdgeTTSHelper
        EdgeTTSHelper.list_chinese_female_voices()

    elif choice == "4":
        # 本地版语音聊天：Whisper + pyttsx3
        from voice.voice_chat import VoiceChat
        vc = VoiceChat()
        print("1. 交互模式  2. 持续监听模式")
        m = input("请选择 (1/2): ").strip()
        if m == "2":
            vc.start_continuous()
        else:
            vc.start_interactive()

    elif choice == "5":
        # API版语音聊天：Whisper + DeepSeek + Edge TTS/OpenAI TTS
        from voice.voice_chat_api import VoiceChatAPI
        print("选择性格类型:")
        print("1. 温柔型  2. 活泼型  3. 傲娇型  4. 高冷型")
        pt = input("请选择 (1-4): ").strip()
        pt_map = {"1": "温柔型", "2": "活泼型", "3": "傲娇型", "4": "高冷型"}
        persona = pt_map.get(pt, "温柔型")

        print("TTS提供商: 1. Edge TTS (免费)  2. OpenAI TTS")
        tts = input("请选择 (1/2): ").strip()

        if tts == "2":
            openai_key = input("OpenAI API Key: ").strip()
            vc = VoiceChatAPI(
                deepseek_api_key=API_KEY,
                personality_type="time",
                tts_provider="openai",
                tts_voice="nova",
                openai_api_key=openai_key,
            )
        else:
            vc = VoiceChatAPI(
                deepseek_api_key=API_KEY,
                personality_type="time",
                tts_provider="edge",
            )

        vc.start_interactive()


def mode_all_in_one():
    """一体模式（预留接口，后续可实现三合一实时交互）"""
    pass


def main():
    """主菜单循环"""
    show_banner()

    while True:
        print("\n" + "=" * 40)
        print("主菜单:")
        print("1. 文字聊天 (DeepSeek API)")
        print("2. 视觉功能 (摄像头 + 人脸识别)")
        print("3. 语音功能 (语音识别 + 语音合成)")
        print("4. 摄像头测试")
        print("5. 人脸识别训练")
        print("6. 语音克隆训练 (本地版)")
        print("7. 语音克隆配置 (API版)")
        print("0. 退出")
        print("=" * 40)

        choice = input("请选择: ").strip()

        if choice == "0":
            print("再见啦~")
            break
        elif choice == "1":
            mode_text()
        elif choice == "2":
            mode_vision()
        elif choice == "3":
            mode_voice()
        elif choice == "4":
            from camera_test import test_camera
            test_camera()
        elif choice == "5":
            from vision.train_face import FaceTrainer
            trainer = FaceTrainer()
            trainer.train()
        elif choice == "6":
            # 本地版语音克隆训练
            from voice.train_voice import VoiceSampleCollector
            name = input("角色名称: ").strip()
            samples = int(input("样本数量 (默认20): ").strip() or "20")
            collector = VoiceSampleCollector()
            collector.record_samples(name, sample_count=samples)
        elif choice == "7":
            # API版语音克隆配置
            from voice.train_voice_api import EdgeTTSHelper
            EdgeTTSHelper.list_chinese_female_voices()
        else:
            print("无效选择")


if __name__ == "__main__":
    main()