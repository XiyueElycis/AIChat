"""
语音聊天模块 - API版
功能流程:
  1. 麦克风语音输入 -> 本地Whisper语音识别
  2. DeepSeek API生成角色化回复 (整合Chat.py人格系统)
  3. Edge TTS / OpenAI TTS 语音合成输出

需要DeepSeek API Key，TTS可选免费的Edge TTS

核心类:
  - APISTT: 语音识别器 (本地Whisper + SpeechRecognition备选)
  - EdgeTTS: 免费Edge TTS语音合成
  - OpenAITTS: OpenAI TTS API语音合成
  - VoiceChatAPI: 语音聊天主控制器

用法:
    python -m voice.voice_chat_api
"""
import sys
import os
import time
import json
import asyncio
import threading
from pathlib import Path

# 将项目根目录加入路径，便于导入Chat模块
sys.path.insert(0, str(Path(__file__).parent.parent))
from Chat import AIGirlfriend, AIGirlfriendPro, AIGirlfriendTimeAware


class APISTT:
    """API版语音识别 - 支持本地Whisper和云端API"""

    def __init__(self, api_key=None, method="local"):
        """
        Args:
            api_key: 云端STT API密钥（暂未使用）
            method: 识别方式 "local" 使用本地Whisper
        """
        self.api_key = api_key
        self.method = method
        if method == "local":
            self._init_local()

    def _init_local(self):
        """初始化本地语音识别引擎"""
        try:
            import whisper
            print("[STT] 加载本地Whisper模型: base")
            self.whisper_model = whisper.load_model("base")
        except ImportError:
            print("[STT] 未安装whisper, 将使用SpeechRecognition")
            try:
                import speech_recognition as sr
                self.sr = sr
                self.recognizer = sr.Recognizer()
            except ImportError:
                print("[STT] 请安装: pip install openai-whisper 或 pip install SpeechRecognition")

    def listen_from_mic(self, duration=5, sample_rate=16000):
        """从麦克风录制并识别语音
        Args:
            duration: 录音时长(秒)
            sample_rate: 采样率
        Returns:
            识别文本，失败返回None
        """
        try:
            import sounddevice as sd
            import numpy as np

            print(f"[STT] 正在听... ({duration}秒)")
            # 录制音频
            audio = sd.rec(
                int(duration * sample_rate),
                samplerate=sample_rate,
                channels=1,
                dtype='float32'
            )
            sd.wait()
            audio = audio.flatten()

            # Whisper识别
            if hasattr(self, 'whisper_model'):
                result = self.whisper_model.transcribe(audio, language="zh")
                text = result["text"].strip()
            # SpeechRecognition备选
            elif hasattr(self, 'recognizer'):
                import io
                import wave
                audio_int16 = (audio * 32767).astype(np.int16)
                buffer = io.BytesIO()
                with wave.open(buffer, 'wb') as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(sample_rate)
                    wf.writeframes(audio_int16.tobytes())
                buffer.seek(0)
                with self.sr.AudioFile(buffer) as source:
                    audio_data = self.recognizer.record(source)
                text = self.recognizer.recognize_google(audio_data, language="zh-CN")
            else:
                return None

            print(f"[STT] 识别: {text}")
            return text if text else None

        except ImportError:
            print("[STT] 缺少音频库: pip install sounddevice numpy")
            return None
        except Exception as e:
            print(f"[STT] 识别失败: {e}")
            return None

    def listen_continuous(self, callback, stop_event=None):
        """持续监听模式 - 自动检测语音并回调
        Args:
            callback: 识别到文本时的回调函数
            stop_event: 停止事件
        """
        try:
            import speech_recognition as sr
            recognizer = sr.Recognizer()
            with sr.Microphone() as source:
                recognizer.adjust_for_ambient_noise(source, duration=1)
                print("[STT] 持续监听已启动")
                while stop_event is None or not stop_event.is_set():
                    try:
                        print("[STT] 等待语音...")
                        audio = recognizer.listen(source, timeout=3, phrase_time_limit=8)
                        text = recognizer.recognize_google(audio, language="zh-CN")
                        print(f"[STT] 识别: {text}")
                        callback(text)
                    except sr.WaitTimeoutError:
                        continue
                    except sr.UnknownValueError:
                        pass
                    except Exception as e:
                        print(f"[STT] 错误: {e}")
        except ImportError:
            print("[STT] 请安装: pip install SpeechRecognition pyaudio")


class EdgeTTS:
    """Edge TTS语音合成 - 微软免费TTS服务
    无需API Key，音质自然，支持多种中文声音
    """

    def __init__(self, voice="zh-CN-XiaoxiaoNeural"):
        """
        Args:
            voice: Edge TTS音色ID
        """
        self.voice = voice

    def speak(self, text):
        """将文本合成为语音并播放
        Args:
            text: 要朗读的文本
        """
        if not text:
            return
        print(f"[TTS] 正在说: {text[:50]}...")
        try:
            output = f"data/voices/tts_{int(time.time())}.mp3"
            asyncio.run(self._speak_async(text, output))
        except Exception as e:
            print(f"[TTS] 失败: {e}")

    async def _speak_async(self, text, output):
        """异步调用Edge TTS API生成语音文件"""
        import edge_tts
        communicate = edge_tts.Communicate(text, self.voice)
        await communicate.save(output)
        self._play_audio(output)  # 生成后立即播放

    def _play_audio(self, filepath):
        """播放音频文件，尝试多种播放方式"""
        try:
            import sounddevice as sd
            import soundfile as sf
            data, samplerate = sf.read(filepath)
            sd.play(data, samplerate)
            sd.wait()
        except ImportError:
            try:
                import playsound
                playsound.playsound(filepath)
            except ImportError:
                print(f"[TTS] 音频保存: {filepath}")


class OpenAITTS:
    """OpenAI TTS API语音合成 - 高质量语音合成
    需要OpenAI API Key，6种音色可选
    """

    def __init__(self, api_key, model="tts-1", voice="nova"):
        """
        Args:
            api_key: OpenAI API密钥
            model: 模型 (tts-1快速 / tts-1-hd高质量)
            voice: 音色 (alloy/echo/fable/nova/onyx/shimmer)
        """
        self.api_key = api_key
        self.model = model
        self.voice = voice
        self.base_url = "https://api.openai.com/v1/audio/speech"

    def speak(self, text):
        """调用OpenAI TTS API合成语音并播放"""
        if not text:
            return
        print(f"[TTS] 正在调用API: {text[:50]}...")
        try:
            import requests
            # 构建API请求
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            }
            payload = {
                "model": self.model,
                "input": text,
                "voice": self.voice,
            }
            response = requests.post(self.base_url, json=payload, headers=headers, timeout=30)
            if response.status_code == 200:
                output = f"data/voices/tts_api_{int(time.time())}.mp3"
                with open(output, "wb") as f:
                    f.write(response.content)
                self._play_audio(output)
            else:
                print(f"[TTS] API错误: {response.status_code}")
        except Exception as e:
            print(f"[TTS] 失败: {e}")

    def _play_audio(self, filepath):
        """播放音频文件"""
        try:
            import sounddevice as sd
            import soundfile as sf
            data, samplerate = sf.read(filepath)
            sd.play(data, samplerate)
            sd.wait()
        except ImportError:
            try:
                import playsound
                playsound.playsound(filepath)
            except ImportError:
                print(f"[TTS] 音频保存: {filepath}")


class VoiceChatAPI:
    """API版语音聊天系统 - 整合STT + DeepSeek AI + TTS"""

    # 性格类型 -> Edge TTS音色映射
    VOICE_PROFILES = {
        "温柔型": "zh-CN-XiaoxiaoNeural",
        "活泼型": "zh-CN-XiaoyiNeural",
        "傲娇型": "zh-CN-YunxiNeural",
        "高冷型": "zh-CN-YunjianNeural",
    }

    def __init__(self, deepseek_api_key, personality_type="time",
                 tts_provider="edge", tts_voice=None, openai_api_key=None):
        """
        Args:
            deepseek_api_key: DeepSeek API密钥
            personality_type: 人格类型 ("basic"/"pro"/"time")
            tts_provider: TTS提供商 ("edge"免费 / "openai"付费)
            tts_voice: 自定义TTS音色ID
            openai_api_key: OpenAI API密钥 (仅tts_provider="openai"时需要)
        """
        self.deepseek_api_key = deepseek_api_key
        self.tts_provider = tts_provider

        # 创建AI女友实例
        self.girlfriend = self._create_girlfriend(deepseek_api_key, personality_type)

        # 初始化语音识别
        self.stt = APISTT(method="local")

        # 根据提供商初始化TTS
        if tts_provider == "edge":
            voice = tts_voice or self.VOICE_PROFILES.get(personality_type, "zh-CN-XiaoxiaoNeural")
            self.tts = EdgeTTS(voice=voice)
            print(f"[TTS] Edge TTS - 音色: {voice}")
        elif tts_provider == "openai":
            self.tts = OpenAITTS(api_key=openai_api_key, voice=tts_voice or "nova")
            print(f"[TTS] OpenAI TTS - 音色: {tts_voice or 'nova'}")
        else:
            print("[警告] 未知TTS提供商，将禁用语音输出")
            self.tts = None

        print(f"[角色] {self.girlfriend.personality['name']}")
        print(f"[人格] {personality_type}")

    def _create_girlfriend(self, api_key, personality_type):
        """根据人格类型创建AI女友实例"""
        if personality_type == "pro":
            return AIGirlfriendPro(api_key=api_key)
        elif personality_type == "time":
            return AIGirlfriendTimeAware(api_key=api_key)
        else:
            return AIGirlfriend(api_key=api_key)

    def _on_speech(self, text):
        """语音识别回调 - 处理识别到的文本并调用AI生成回复"""
        print(f"\n你: {text}")

        print("[AI状态] 正在生成回复...")
        try:
            # 调用DeepSeek API获取角色化回复
            response = self.girlfriend.chat(text)
            print(f"她: {response}")

            # 如果TTS可用，在后台线程朗读（不阻塞UI）
            if self.tts:
                import threading
                tts_thread = threading.Thread(
                    target=self.tts.speak, args=(response,), daemon=True
                )
                tts_thread.start()
        except Exception as e:
            print(f"[错误] AI回复失败: {e}")

    def start_continuous(self):
        """启动持续监听模式 - AI自动应答"""
        self.running = True
        stop_event = threading.Event()

        # 后台线程持续监听麦克风
        listen_thread = threading.Thread(
            target=self.stt.listen_continuous,
            args=(self._on_speech, stop_event),
            daemon=True
        )
        listen_thread.start()

        print("=" * 50)
        print("语音聊天系统 - API版 已启动")
        print(f"[角色] {self.girlfriend.personality['name']}")
        print(f"[TTS] {self.tts_provider}")
        print("[提示] 直接对麦克风说话")
        print("=" * 50)

        try:
            while self.running:
                time.sleep(0.5)
        except KeyboardInterrupt:
            print("\n[信息] 语音聊天已中断")
        finally:
            self.running = False
            stop_event.set()
            listen_thread.join(timeout=2)
            print("[信息] 语音聊天已关闭")

    def start_interactive(self):
        """启动交互模式 - 按回车后单次录音"""
        print("=" * 50)
        print("语音聊天系统 - API版 已启动 (交互模式)")
        print(f"[角色] {self.girlfriend.personality['name']}")
        print("[提示] 按回车开始说话，输入 'q' 退出")
        print("=" * 50)

        while True:
            cmd = input("\n按回车开始说话: ").strip().lower()
            if cmd in ('q', '退出', 'quit'):
                print("她: 拜拜啦~")
                break

            text = self.stt.listen_from_mic(duration=5)
            if text:
                self._on_speech(text)
            else:
                print("[STT] 没有听到声音")


if __name__ == "__main__":
    API_KEY = "sk-68c4551a55934440a9083484d902bde0"

    print("选择TTS提供商:")
    print("1. Edge TTS (免费，推荐)")
    print("2. OpenAI TTS (需要API Key)")
    tts_choice = input("请选择 (1/2): ").strip()

    if tts_choice == "2":
        openai_key = input("OpenAI API Key: ").strip()
        vc = VoiceChatAPI(
            deepseek_api_key=API_KEY,
            personality_type="time",
            tts_provider="openai",
            openai_api_key=openai_key,
        )
    else:
        vc = VoiceChatAPI(
            deepseek_api_key=API_KEY,
            personality_type="time",
            tts_provider="edge",
        )

    print("\n选择模式:")
    print("1. 交互模式")
    print("2. 持续监听模式")
    mode = input("请选择 (1/2): ").strip()

    if mode == "2":
        vc.start_continuous()
    else:
        vc.start_interactive()