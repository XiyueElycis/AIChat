"""
语音克隆配置模块 - API版
使用云端TTS服务进行语音合成，无需本地GPU

核心类:
  - VoiceClonerAPI: API版语音克隆配置 (Edge TTS / OpenAI TTS)
  - EdgeTTSHelper: Edge TTS辅助工具 (音色列表 / 语音测试)

Edge TTS: 微软免费TTS服务，无需API Key，音质自然
OpenAI TTS: 需要API Key，6种音色可选，质量极高

用法:
    python -m voice.train_voice_api    # 交互式菜单
"""
import json
import time
from pathlib import Path


class VoiceClonerAPI:
    """API版语音克隆配置 - 使用云端TTS服务
    支持Edge TTS (免费) 和 OpenAI TTS
    """

    def __init__(self, api_key=None):
        """
        Args:
            api_key: OpenAI API密钥 (仅OpenAI TTS时需要)
        """
        self.api_key = api_key

    def clone_via_edge_tts(self, character_name, voice_profile="zh-CN-XiaoxiaoNeural"):
        """配置Edge TTS音色，根据角色性格匹配合适的声音
        Args:
            character_name: 角色名称/性格类型 ("温柔型"/"活泼型"/"傲娇型"/"高冷型")
            voice_profile: Edge TTS音色ID
        Returns:
            匹配的音色ID字符串
        """
        try:
            import edge_tts
        except ImportError:
            print("[错误] 请安装: pip install edge-tts")
            print("[提示] Edge TTS免费使用，无需API Key")
            return None

        print(f"[信息] 使用Edge TTS")
        print(f"[信息] 音色: {voice_profile}")
        print(f"[信息] 角色: {character_name}")

        # 性格类型 -> Edge TTS音色映射表
        profiles = {
            "温柔型": "zh-CN-XiaoxiaoNeural",
            "活泼型": "zh-CN-XiaoyiNeural",
            "傲娇型": "zh-CN-YunxiNeural",
            "高冷型": "zh-CN-YunjianNeural",
        }
        voice = profiles.get(character_name, voice_profile)

        print("[信息] 可用的中文女性声音:")
        print("  温柔: zh-CN-XiaoxiaoNeural")
        print("  活泼: zh-CN-XiaoyiNeural")
        print("  傲娇: zh-CN-YunxiNeural")
        print("  高冷: zh-CN-YunjianNeural")
        print("  自然: zh-CN-XiaochenNeural")
        return voice

    def clone_via_openai_tts(self, api_key, model="tts-1", voice="nova"):
        """配置OpenAI TTS API
        Args:
            api_key: OpenAI API密钥
            model: TTS模型 (tts-1快速 / tts-1-hd高质量)
            voice: 音色 (alloy/echo/fable/nova/onyx/shimmer)
        Returns:
            配置字典
        """
        print(f"[信息] 使用 OpenAI TTS API")
        print(f"[信息] 模型: {model}")
        print(f"[信息] 音色: {voice}")
        print(f"[信息] 可用音色: alloy, echo, fable, nova, onyx, shimmer")
        return {
            "api_key": api_key,
            "model": model,
            "voice": voice,
            "base_url": "https://api.openai.com/v1/audio/speech",
        }


class EdgeTTSHelper:
    """Edge TTS辅助工具类 - 提供音色浏览和测试功能"""

    @staticmethod
    def list_chinese_female_voices():
        """列出Edge TTS所有可用的中文女性声音
        Returns:
            list[dict]: 声音信息列表
        """
        try:
            import edge_tts
            import asyncio

            async def _list():
                voices = await edge_tts.list_voices()
                zh_female = []
                for v in voices:
                    if "zh-CN" in v["Locale"] and v["Gender"] == "Female":
                        zh_female.append({
                            "name": v["ShortName"],
                            "friendly_name": v.get("FriendlyName", ""),
                            "locale": v["Locale"],
                        })

                print("中文女性声音:")
                for v in zh_female:
                    print(f"  {v['name']}: {v['friendly_name']}")
                return zh_female

            return asyncio.run(_list())
        except ImportError:
            print("[错误] 请安装: pip install edge-tts")
            return []
        except Exception as e:
            print(f"[错误] {e}")
            return []

    @staticmethod
    def test_voice(text, voice="zh-CN-XiaoxiaoNeural", output="test_voice.mp3"):
        """测试指定音色的语音合成效果
        Args:
            text: 要合成的文本
            voice: Edge TTS音色ID
            output: 输出文件路径
        Returns:
            生成的音频文件路径
        """
        try:
            import edge_tts
            import asyncio

            async def _tts():
                communicate = edge_tts.Communicate(text, voice)
                await communicate.save(output)
                print(f"[完成] 测试语音已保存: {output}")

            asyncio.run(_tts())
            return output
        except Exception as e:
            print(f"[错误] {e}")
            return None


# 交互式命令行菜单 - API版功能
if __name__ == "__main__":
    print("=" * 40)
    print("语音克隆工具 - API版")
    print("=" * 40)
    print("1. 配置Edge TTS音色")
    print("2. 列出Edge TTS可用声音")
    print("3. 测试语音合成")
    choice = input("请选择 (1-3): ").strip()

    if choice == "1":
        name = input("角色名称: ").strip()
        cloner = VoiceClonerAPI()
        voice = cloner.clone_via_edge_tts(name)
        print(f"[配置] 角色={name}, 音色={voice}")

    elif choice == "2":
        EdgeTTSHelper.list_chinese_female_voices()

    elif choice == "3":
        text = input("测试文本: ").strip()
        voice = input("音色 (默认zh-CN-XiaoxiaoNeural): ").strip() or "zh-CN-XiaoxiaoNeural"
        EdgeTTSHelper.test_voice(text, voice)