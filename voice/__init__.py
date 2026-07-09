# 语音模块包 - 提供语音识别、语音合成和语音聊天功能
from .voice_chat import VoiceChat
from .voice_chat_api import VoiceChatAPI
from .train_voice import VoiceSampleCollector, VoiceCloner
from .train_voice_api import VoiceClonerAPI, EdgeTTSHelper