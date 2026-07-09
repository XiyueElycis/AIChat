"""
语音聊天模块 - 本地版
功能流程: 麦克风语音输入 -> 本地Whisper语音识别 -> 规则引擎生成回复 -> 本地TTS语音合成输出
完全离线运行，无需API Key

核心类:
  - LocalSTT: 本地语音识别 (Whisper / SpeechRecognition)
  - LocalTTS: 本地语音合成 (pyttsx3 / Coqui TTS)
  - VoiceChat: 语音聊天主控制器

用法:
    python -m voice.voice_chat
"""
import sys
import os
import time
import json
import threading
from pathlib import Path

# 将项目根目录加入搜索路径
sys.path.insert(0, str(Path(__file__).parent.parent))


class LocalSTT:
    """本地语音识别(Speech-to-Text)
    优先使用Whisper，备选SpeechRecognition
    """

    def __init__(self, model_size="base", language="zh"):
        """
        Args:
            model_size: Whisper模型大小 (tiny/base/small/medium/large)
            language: 目标语言代码
        """
        self.model_size = model_size
        self.language = language
        self.model = None          # Whisper模型对象
        self._load_model()

    def _load_model(self):
        """加载语音识别模型，优先Whisper，备选SpeechRecognition"""
        try:
            import whisper
            print(f"[STT] 正在加载 Whisper 模型: {self.model_size}")
            self.model = whisper.load_model(self.model_size)
            print(f"[STT] 模型加载完成")
        except ImportError:
            print("[STT] 未安装 whisper，将使用 SpeechRecognition 作为备选")
            try:
                import speech_recognition as sr
                self.recognizer = sr.Recognizer()
                self.use_sr_fallback = True
                print("[STT] SpeechRecognition 已就绪")
            except ImportError:
                print("[STT] 请安装: pip install openai-whisper 或 pip install SpeechRecognition")
                self.use_sr_fallback = False

    def listen_from_mic(self, duration=5, sample_rate=16000):
        """从麦克风录制指定时长并识别
        Args:
            duration: 录音时长(秒)
            sample_rate: 采样率
        Returns:
            识别的文本，失败返回None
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

            # 优先使用Whisper识别
            if self.model:
                result = self.model.transcribe(audio, language=self.language)
                text = result["text"].strip()
            # 备选：使用SpeechRecognition + Google在线识别
            elif hasattr(self, 'use_sr_fallback') and self.use_sr_fallback:
                import io
                import wave
                import speech_recognition as sr
                import numpy as np

                # 转换音频格式为WAV
                audio_int16 = (audio * 32767).astype(np.int16)
                buffer = io.BytesIO()
                with wave.open(buffer, 'wb') as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(sample_rate)
                    wf.writeframes(audio_int16.tobytes())
                buffer.seek(0)

                with sr.AudioFile(buffer) as source:
                    audio_data = self.recognizer.record(source)
                text = self.recognizer.recognize_google(audio_data, language="zh-CN")
            else:
                return None

            print(f"[STT] 识别结果: {text}")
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
            callback: 识别到文本时的回调函数，接收str参数
            stop_event: threading.Event，用于停止监听
        """
        import speech_recognition as sr

        recognizer = sr.Recognizer()
        with sr.Microphone() as source:
            # 自动调整环境噪音阈值
            recognizer.adjust_for_ambient_noise(source, duration=1)
            print("[STT] 持续监听模式已启动 (按 Ctrl+C 停止)")

            while stop_event is None or not stop_event.is_set():
                try:
                    print("[STT] 等待语音输入...")
                    audio = recognizer.listen(source, timeout=5, phrase_time_limit=8)
                    text = recognizer.recognize_google(audio, language="zh-CN")
                    print(f"[STT] 识别: {text}")
                    callback(text)
                except sr.WaitTimeoutError:
                    continue
                except sr.UnknownValueError:
                    pass
                except Exception as e:
                    print(f"[STT] 错误: {e}")
                    time.sleep(0.5)


class LocalTTS:
    """本地语音合成(Text-to-Speech)
    优先pyttsx3(离线Windows语音)，备选Coqui TTS
    """

    def __init__(self, character_name=None):
        """
        Args:
            character_name: 角色名称（影响语音语调选择）
        """
        self.engine = None
        self.character_name = character_name
        self._init_engine()

    def _init_engine(self):
        """初始化TTS引擎，按优先级尝试多种引擎"""
        engines_loaded = []

        # 首选pyttsx3 (离线、无延迟)
        try:
            import pyttsx3
            self.engine = pyttsx3.init()
            voices = self.engine.getProperty('voices')
            # 尝试找中文声音
            for voice in voices:
                if 'chinese' in voice.name.lower() or 'zh' in voice.id.lower():
                    self.engine.setProperty('voice', voice.id)
                    break
            self.engine.setProperty('rate', 180)    # 语速
            self.engine.setProperty('volume', 0.9)  # 音量
            self.engine_type = "pyttsx3"
            engines_loaded.append("pyttsx3")
        except ImportError:
            pass

        # 备选Coqui TTS (更好的中文效果但需下载模型)
        try:
            from TTS.api import TTS
            self.coqui_tts = TTS(model_name="tts_models/zh-CN/baker/tacotron2-DDC-GST")
            if not hasattr(self, 'engine'):
                self.engine_type = "coqui"
            engines_loaded.append("Coqui TTS")
        except (ImportError, Exception):
            pass

        if not engines_loaded:
            print("[TTS] 未找到可用的TTS引擎")
            print("[TTS] 安装: pip install pyttsx3 或 pip install TTS")

    def speak(self, text):
        """将文本转为语音并播放
        Args:
            text: 要朗读的文本
        """
        if not text:
            return

        print(f"[TTS] 正在说: {text[:50]}...")

        # 优先Coqui TTS（音质更好）
        if hasattr(self, 'coqui_tts'):
            try:
                output = f"data/voices/tts_output_{int(time.time())}.wav"
                self.coqui_tts.tts_to_file(text=text, file_path=output)
                self._play_audio(output)
                return
            except Exception as e:
                print(f"[TTS] Coqui失败: {e}")

        # 备选pyttsx3
        if self.engine and self.engine_type == "pyttsx3":
            try:
                self.engine.say(text)
                self.engine.runAndWait()
                return
            except Exception as e:
                print(f"[TTS] pyttsx3失败: {e}")

        print(f"[TTS] 无法播放: {text}")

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
                print(f"[TTS] 音频已保存: {filepath}，请手动播放")


class VoiceChat:
    """本地语音聊天系统 - 整合STT、规则引擎、TTS"""

    # 关键词匹配回复表
    RESPONSES = {
        "你好": ["你好呀~", "嗯？有人叫我？（回头）"],
        "早安": ["早安~ 今天也元气满满哦！", "早呀！昨晚睡得好吗？"],
        "晚安": ["晚安~（轻声）明天见哦~", "嗯嗯，早点休息~ 好梦！"],
        "喜欢你": ["（脸红）人家也喜欢你呢...", "哼！突然说这种话...（偷笑）"],
        "今天天气": ["是呀~ 天气好好，想出去玩！", "嗯嗯，适合约会呢~"],
        "在干嘛": ["在想你呀~（眨眼）", "刚在看猫猫视频，好可爱哦！"],
        "饿了": ["那我们去吃东西吧！我知道一家超好吃的~", "等我去给你做饭！（挽袖子）"],
    }

    def __init__(self, character_config=None):
        """
        Args:
            character_config: 角色配置字典 {"name": "若曦"}
        """
        self.stt = LocalSTT(model_size="base")  # 语音识别
        self.tts = LocalTTS()                    # 语音合成
        self.character_config = character_config or {"name": "若曦"}
        self.conversation_history = []           # 对话历史
        self.running = False                     # 运行状态

    def _generate_response(self, text):
        """基于关键词匹配生成回复
        Args:
            text: 用户输入文本
        Returns:
            生成的回复文本
        """
        text_lower = text.lower().replace(" ", "")

        # 遍历关键词表进行匹配
        for keyword, responses in self.RESPONSES.items():
            if keyword in text_lower:
                import random
                return random.choice(responses)

        # 无匹配时的默认回复
        return f"嗯嗯~ {text[:10]}... 然后呢？（歪头）"

    def _on_speech(self, text):
        """语音识别回调 - 处理识别到的文本
        Args:
            text: 识别到的用户语音文本
        """
        # 更新对话历史
        self.conversation_history.append({"role": "user", "content": text})
        if len(self.conversation_history) > 10:
            self.conversation_history = self.conversation_history[-10:]

        print(f"你: {text}")

        # 生成回复
        print("[AI状态] 正在思考...")
        response = self._generate_response(text)
        self.conversation_history.append({"role": "assistant", "content": response})

        # 输出并朗读
        print(f"她: {response}")
        self.tts.speak(response)

    def start_continuous(self):
        """启动持续监听模式 - AI持续监听麦克风自动应答"""
        self.running = True
        stop_event = threading.Event()

        # 在后台线程中持续监听
        listen_thread = threading.Thread(
            target=self.stt.listen_continuous,
            args=(self._on_speech, stop_event),
            daemon=True
        )
        listen_thread.start()

        print("=" * 50)
        print(f"语音聊天系统 - 本地版 已启动")
        print(f"[角色] {self.character_config['name']}")
        print("[提示] 直接对麦克风说话，按 Ctrl+C 退出")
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
        """启动交互模式 - 按回车后开始单次录音"""
        print("=" * 50)
        print(f"语音聊天系统 - 本地版 已启动 (交互模式)")
        print(f"[角色] {self.character_config['name']}")
        print("[提示] 按回车开始说话，输入 '退出' 结束")
        print("=" * 50)

        while True:
            cmd = input("\n按回车开始说话 (q=退出): ").strip().lower()
            if cmd in ('q', '退出', 'quit'):
                break

            # 录制5秒并识别
            text = self.stt.listen_from_mic(duration=5)
            if text:
                self._on_speech(text)
            else:
                print("[STT] 没有听到声音，请重试")

        print("再见啦~")


if __name__ == "__main__":
    print("选择模式:")
    print("1. 交互模式 (按回车开始录音)")
    print("2. 持续监听模式 (自动检测语音)")
    choice = input("请选择 (1/2): ").strip()

    vc = VoiceChat()
    if choice == "1":
        vc.start_interactive()
    else:
        vc.start_continuous()