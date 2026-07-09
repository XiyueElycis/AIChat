# ✨ AI女友智能体

> 视觉 + 语音 + 文字 三合一 AI 女友聊天系统

基于 DeepSeek API 的角色扮演聊天服务，支持文字/语音/视觉三种交互方式，内置 4 位可切换角色，提供 Web 前端和 Android 客户端。

---

## 📁 项目结构

```
AI女友/
├── main.py                  # 主入口 - 统一菜单界面（命令行）
├── start_server.py          # Web 服务一键启动脚本
├── Chat.py                  # 文字聊天核心模块（3种AI版本）
├── requirements.txt         # Python 依赖
├── config/
│   └── personality.json     # 角色人格配置（可自由添加角色）
├── server/                  # Web 服务后端
│   ├── app.py               # FastAPI 应用主入口
│   ├── routes.py            # REST API 路由
│   ├── websocket_handler.py # WebSocket 聊天处理
│   └── memory_store.py      # 用户记忆持久化存储
├── web/                     # Web 前端
│   ├── index.html           # 响应式聊天界面
│   ├── style.css            # 样式
│   └── chat.js              # 前端逻辑（WebSocket + API）
├── voice/                   # 语音模块
│   ├── voice_chat.py        # 本地版语音聊天
│   ├── voice_chat_api.py    # API版语音聊天
│   ├── train_voice.py       # 本地音色采集
│   └── train_voice_api.py   # Edge TTS 音色配置
├── vision/                  # 视觉模块
│   ├── vision_chat.py       # 本地版视觉聊天
│   ├── vision_chat_api.py   # API版视觉聊天
│   └── train_face.py        # YOLOv8 人脸识别训练
├── android/                 # Android 客户端
├── data/                    # 运行时数据（记忆/语音文件）
│   ├── memory/              # 记忆数据库
│   └── voices/              # 语音样本
└── models/                  # （预留）本地模型存放
```

---

## 🚀 快速开始

### 1. 环境要求

- **Python** 3.9+
- **pip** 最新版本
- （可选）**Android Studio** 用于编译 Android 客户端

### 2. 安装依赖

```bash
# 基础版（文字聊天 + Web 服务 + Edge TTS 语音）
pip install -r requirements.txt

# 完整版（含本地语音克隆 Coqui TTS，需要 GPU 约 1.8GB 模型下载）
pip install -r requirements.txt TTS torch torchaudio
```

### 3. 配置 API Key

编辑 `main.py` 或 `Chat.py`，替换其中的 DeepSeek API Key：

```python
API_KEY = "你的DeepSeek_API_Key"
```

> 从 [platform.deepseek.com](https://platform.deepseek.com/) 获取 API Key。

---

## 🎮 使用方式

### 方式一：Web 服务（推荐）

一键启动 WebSocket + REST API + Web UI：

```bash
python start_server.py                  # 默认 0.0.0.0:8080
python start_server.py --port 9000      # 自定义端口
python start_server.py --host 127.0.0.1 # 仅本机访问
python start_server.py --no-reload      # 禁用热重载（生产环境）
```

启动后在浏览器打开：

| 访问方式 | 地址 |
|----------|------|
| 本机浏览器 | `http://localhost:8080` |
| 局域网（手机/平板） | `http://<你的电脑IP>:8080` |
| WebSocket 连接 | `ws://<电脑IP>:8080/ws/chat?character=爱莉希雅` |
| API 文档 (Swagger) | `http://localhost:8080/docs` |

**Web 界面功能：**
- 切换角色（4 位预设角色可选）
- 实时聊天（WebSocket，体验流畅）
- 记忆管理（AI 记住你的信息）
- 自定义昵称
- 适配手机/平板响应式布局

### 方式二：命令行菜单

```bash
python main.py
```

启动后进入统一菜单，可选择：

```
╔══════════════════════════════════════╗
║        ✨ AI女友智能体 ✨            ║
║   视觉 + 语音 + 文字 三合一         ║
╚══════════════════════════════════════╝

主菜单:
1. 文字聊天 (DeepSeek API)
2. 视觉功能 (摄像头 + 人脸识别)
3. 语音功能 (语音识别 + 语音合成)
4. 摄像头测试
5. 人脸识别训练
6. 语音克隆训练 (本地版)
7. 语音克隆配置 (API版)
0. 退出
```

### 方式三：直接运行文字聊天

```bash
python Chat.py
```

直接进入文字聊天模式（默认角色：爱莉希雅），可在代码中修改 `character` 变量切换角色。

---

## 👤 角色列表

在 [config/personality.json](config/personality.json) 中配置，可自由添加/修改：

| 角色 | 来源 | 性格 | 说话风格 |
|------|------|------|----------|
| **爱莉希雅** | 崩坏三 | 优雅神秘、活泼俏皮、浪漫爱美 | 优雅俏皮，用花与星星做比喻，尾音带 ♪ |
| **流萤** | 崩坏：星穹铁道 | 温柔坚强、略带忧郁、渴望普通生活 | 温柔坚定，简短自然，偶尔流露少女害羞 |
| **爱弥斯** | 鸣潮 | 冷静沉稳、外冷内热、不善表达 | 话少精准，平静有力量，不撒娇但温暖 |
| **若曦** | 原创角色 | 温柔撒娇、有小脾气 | 简短自然，多用语气词~，喜欢反问调侃 |

### 添加自定义角色

编辑 [config/personality.json](config/personality.json)，在 `characters` 中添加新条目即可：

```json
"你的角色名": {
    "name": "你的角色名",
    "gender": "女",
    "age": "20",
    "origin": "原创",
    "identity": "角色身份描述",
    "traits": ["性格特征1", "性格特征2"],
    "loved_one": "用户",
    "loved_one_role": "恋人",
    "background": "角色背景故事...",
    "speaking_style": "说话风格描述...",
    "actions": ["（动作1）", "（动作2）"],
    "api_params": {
        "temperature": 0.8,
        "max_tokens": 80,
        "top_p": 0.9,
        "frequency_penalty": 1.2,
        "presence_penalty": 0.6
    },
    "mood_keywords": {
        "positive": ["开心", "喜欢"],
        "negative": ["讨厌", "走开"]
    }
}
```

---

## 🤖 AI 版本说明

聊天模块提供 3 种 AI 版本：

| 版本 | 类名 | 特点 |
|------|------|------|
| **基础版** | `AIGirlfriend` | 纯角色扮演，回复简洁自然 |
| **Pro版** | `AIGirlfriendPro` | 增加情绪系统，根据关键词动态调整情绪值 |
| **时间感知版** | `AIGirlfriendTimeAware` | 根据当前时间段调整语境（早安/晚安提醒等） |

Web 服务默认使用**时间感知版**，命令行可从菜单中自行选择。

---

## 🔊 语音功能

语音模块支持录音采集 → 语音识别 → AI 对话 → 语音合成的完整链路。

### 语音聊天模式

| 模式 | 说明 | 启动方式 |
|------|------|----------|
| 本地版 | Whisper + pyttsx3，无需 API | `main.py` → 语音功能 → 语音聊天-本地版 |
| API版 | Whisper + DeepSeek + Edge TTS / OpenAI TTS | `main.py` → 语音功能 → 语音聊天-API版 |

### 语音合成（TTS）选项

| 方案 | 费用 | 说明 |
|------|------|------|
| **Edge TTS** | 免费 | 微软免费在线 TTS，支持多种中文女声音色 |
| **OpenAI TTS** | 付费 | OpenAI 高质量语音合成（需 API Key） |
| **pyttsx3** | 免费 | 本地离线合成，无需网络 |
| **Coqui TTS** | 免费 | 本地语音克隆，需 GPU，约 1.8GB 模型 |

### 录制声音样本

```bash
python main.py → 3 → 1
# 按提示输入角色名称和样本数量即可开始录制
```

### 配置 Edge TTS 音色

```bash
python main.py → 3 → 2
# 选择性格类型，自动匹配最合适的中文女声音色
```

---

## 📷 视觉功能

基于 OpenCV + YOLOv8，支持人脸检测、采集、训练识别。

### 功能列表

```bash
python main.py → 2
```

| 功能 | 说明 |
|------|------|
| 摄像头测试 | 测试摄像头是否正常工作 |
| 人脸数据采集 | 采集特定人物的人脸图像用于训练 |
| 训练人脸识别模型 | 使用 YOLOv8 训练自定义人脸识别 |
| 视觉聊天-本地版 | 规则引擎生成回复 |
| 视觉聊天-API版 | DeepSeek 根据画面内容生成回复 |

---

## 🌐 REST API

启动 Web 服务后，可通过 HTTP 接口调用：

### 端点列表

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/characters` | 获取所有可用角色列表 |
| `GET` | `/api/characters/{name}` | 获取单个角色详情 |
| `POST` | `/api/chat` | HTTP 方式发送聊天消息 |
| `GET` | `/api/memory` | 获取所有用户记忆 |
| `POST` | `/api/memory` | 手动保存用户记忆 |
| `DELETE` | `/api/memory/{key}` | 删除指定记忆 |
| `GET` | `/api/preferences` | 获取用户偏好 |
| `POST` | `/api/preferences` | 添加用户偏好 |
| `GET` | `/api/history` | 获取聊天历史 |
| `GET` | `/api/health` | 健康检查 |

### 调用示例

```bash
# 获取角色列表
curl http://localhost:8080/api/characters

# 发送聊天消息
curl -X POST http://localhost:8080/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "你好呀", "character": "爱莉希雅"}'

# 保存记忆
curl -X POST http://localhost:8080/api/memory \
  -H "Content-Type: application/json" \
  -d '{"key": "名字", "value": "小明", "category": "basic"}'

# 健康检查
curl http://localhost:8080/api/health
```

---

## 🔌 WebSocket 协议

实时聊天推荐使用 WebSocket，延迟更低、体验更好。

**连接地址：** `ws://<服务器IP>:8080/ws/chat?character=爱莉希雅`

### 消息格式

**发送（客户端 → 服务器）：**

```json
// 聊天消息
{"type": "chat", "content": "今天好累啊"}

// 保存记忆
{"type": "memory_save", "key": "名字", "value": "小明", "category": "basic"}

// 删除记忆
{"type": "memory_delete", "key": "名字"}

// 获取所有记忆
{"type": "memory_get"}

// 心跳
{"type": "ping"}
```

**接收（服务器 → 客户端）：**

```json
// 连接成功
{"type": "connected", "character": {...}, "memory": {...}}

// AI 思考中
{"type": "thinking"}

// AI 回复
{"type": "reply", "content": "辛苦了...要不要休息一下？"}

// 记忆更新
{"type": "memory_updated", "action": "saved", "key": "名字", "facts": {...}}

// 自动提取记忆
{"type": "memory_auto_extracted", "facts": [...]}

// 心跳响应
{"type": "pong"}
```

---

## 📱 Android 客户端

Android 项目位于 [android/AI-Girlfriend/](android/AI-Girlfriend/)，使用 Android Studio 打开编译。

连接方式：
- 确保手机和电脑在**同一局域网**
- 启动服务器后，获取电脑局域网 IP
- 在 Android 客户端中输入服务器地址和端口
- 连接 `ws://<电脑IP>:8080/ws/chat`

---

## ⚙️ 配置说明

### API 参数调优

在 `personality.json` 中为每个角色单独配置 `api_params`：

| 参数 | 说明 | 推荐值 |
|------|------|--------|
| `temperature` | 随机性（越高越跳脱） | 0.65-0.9 |
| `max_tokens` | 回复最大长度 | 60-100 |
| `top_p` | 核采样 | 0.8-0.9 |
| `frequency_penalty` | 重复惩罚 | 1.1-1.4 |
| `presence_penalty` | 话题多样性 | 0.5-0.7 |

### 情绪关键词

`mood_keywords` 控制 Pro 版情绪系统：
- `positive`：包含这些词的对话会**提升** AI 情绪
- `negative`：包含这些词的对话会**降低** AI 情绪

---

## 🔧 常见问题

### Q: 启动时提示端口被占用？
```bash
python start_server.py --port 9000  # 换一个端口
```
或者先查看占用端口的进程：
```bash
netstat -ano | findstr 8080
```

### Q: 手机连不上服务器？
1. 确保手机和电脑在同一 WiFi 下
2. 检查电脑防火墙是否放行对应端口
3. 启动时查看控制台打印的局域网 IP（`[LAN]` 那一行）

### Q: DeepSeek API 调用失败？
1. 检查 API Key 是否正确、是否有余额
2. 检查网络是否能访问 `api.deepseek.com`
3. 查看 `girlfriend_chat.log` 日志文件

### Q: 语音识别/合成不工作？
- 本地版需要安装 `openai-whisper` 和 `pyttsx3`
- Edge TTS 需要网络连接
- 首次使用 Whisper 会自动下载模型（约 1.5GB）

### Q: 摄像头打不开？
- 运行 `python camera_test.py` 测试摄像头
- 检查是否有其他程序占用摄像头

---

## 📄 许可证

仅供个人学习和娱乐使用。
