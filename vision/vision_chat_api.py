"""
视觉聊天模块 - API版
通过摄像头实时人脸识别，识别到指定人物后调用DeepSeek API生成自然回应
整合Chat.py中的AIGirlfriend人格系统，支持多种角色人格

核心类:
  - VisionChatAPI: 整合人脸识别 + DeepSeek API + 人格系统

用法:
    python -m vision.vision_chat_api
"""
import sys
import os
import cv2
import time
import json
from pathlib import Path

# 将项目根目录加入路径，便于导入Chat模块
sys.path.insert(0, str(Path(__file__).parent.parent))
from Chat import AIGirlfriend, AIGirlfriendPro, AIGirlfriendTimeAware
from .train_face import FaceRecognizer


class VisionChatAPI:
    """API版视觉聊天系统 - 人脸识别 + DeepSeek API生成角色化回应"""

    def __init__(self, api_key, model_path=None, personality_type=None,
                 camera_index=0, model_name="deepseek-chat"):
        """
        Args:
            api_key: DeepSeek API密钥
            model_path: YOLOv8人脸识别模型路径
            personality_type: 人格类型 ("basic", "pro", "time")
            camera_index: 摄像头设备索引
            model_name: DeepSeek模型名称
        """
        self.recognizer = FaceRecognizer(model_path)     # 人脸识别器
        self.api_key = api_key
        self.model_name = model_name
        self.camera_index = camera_index
        self.cap = None              # 摄像头对象
        self.running = False         # 运行状态
        self.last_seen = {}          # 记录每人最后出现时间戳
        self.greet_cooldown = {}     # 问候冷却时间记录
        self.cooldown_seconds = 20   # 冷却间隔(秒)

        # 根据类型创建对应的AI女友实例
        self.girlfriend = self._create_girlfriend(api_key, personality_type)
        print(f"[信息] AI角色: {self.girlfriend.personality['name']}")

    def _create_girlfriend(self, api_key, personality_type):
        """根据人格类型创建对应的AI女友实例
        Args:
            api_key: API密钥
            personality_type: "basic" | "pro" | "time"
        """
        if personality_type == "pro":
            return AIGirlfriendPro(api_key=api_key)
        elif personality_type == "time":
            return AIGirlfriendTimeAware(api_key=api_key)
        else:
            return AIGirlfriend(api_key=api_key)

    def start(self):
        """启动API版视觉聊天系统主循环"""
        self.cap = cv2.VideoCapture(self.camera_index, cv2.CAP_DSHOW)
        if not self.cap.isOpened():
            print("[错误] 无法打开摄像头")
            return

        self.running = True
        print("=" * 50)
        print("视觉聊天系统 - API版 已启动")
        print(f"[角色] {self.girlfriend.personality['name']}")
        print("[提示] 按 'q' 退出")
        print("=" * 50)

        detected_people = set()  # 当前帧检测到的人物集合

        try:
            while self.running:
                ret, frame = self.cap.read()
                if not ret:
                    break

                # 人脸识别
                results = self.recognizer.recognize(frame)
                frame = self.recognizer.draw_results(frame, results)

                current_people = set()

                for r in results:
                    name = r["name"]
                    conf = r["confidence"]
                    current_people.add(name)

                    # 过滤低置信度结果
                    if conf < 0.6:
                        continue

                    # 检查冷却时间
                    now = time.time()
                    last_greet = self.greet_cooldown.get(name, 0)
                    if now - last_greet < self.cooldown_seconds:
                        continue

                    self.greet_cooldown[name] = now

                    # 构建视觉上下文，让AI知道看到了谁
                    context = self._build_vision_context(name, conf)
                    print(f"\n[视觉] 检测到: {name} (置信度: {conf:.2f})")
                    print("[AI状态] 正在生成回应...")

                    try:
                        # 调用DeepSeek API生成角色化回复
                        response = self.girlfriend.chat(context)
                        print(f"她: {response}")
                    except Exception as e:
                        print(f"[错误] API调用失败: {e}")

                    self.last_seen[name] = time.time()

                # 检测新出现/离开的人物
                new_people = current_people - detected_people
                if new_people:
                    print(f"[视觉] 新出现: {', '.join(new_people)}")

                left_people = detected_people - current_people
                if left_people:
                    for p in left_people:
                        print(f"[视觉] {p} 已离开视野")

                detected_people = current_people

                # 显示状态栏
                status = f"Detected: {len(current_people)} | API Mode"
                cv2.putText(frame, status, (10, frame.shape[0] - 10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

                cv2.imshow("Vision Chat - API", frame)

                if cv2.waitKey(1) & 0xFF == ord('q'):
                    break

        except KeyboardInterrupt:
            print("\n[信息] 视觉聊天已中断")
        finally:
            self.stop()

    def _build_vision_context(self, person_name, confidence):
        """构建视觉识别上下文，作为发送给AI的系统消息
        告诉AI当前看到了谁、什么时间、距上次见面多久
        """
        hour = time.localtime().tm_hour
        time_desc = ""
        if 6 <= hour < 10:
            time_desc = "现在是早上"
        elif 10 <= hour < 14:
            time_desc = "现在是中午"
        elif 14 <= hour < 18:
            time_desc = "现在是下午"
        elif 18 <= hour < 22:
            time_desc = "现在是傍晚"
        else:
            time_desc = "现在是深夜"

        if person_name in self.last_seen:
            elapsed = time.time() - self.last_seen[person_name]
            if elapsed > 300:
                # 超过5分钟没见
                return f"（摄像头看到{person_name}出现了，{time_desc}，你很久没见到他了，跟他打招呼吧）"
            else:
                return f"（摄像头看到{person_name}还在你面前）"
        else:
            # 首次见到
            return f"（摄像头看到{person_name}第一次出现在你面前，{time_desc}，跟他打招呼吧）"

    def stop(self):
        """停止视觉聊天系统，释放资源"""
        self.running = False
        if self.cap:
            self.cap.release()
        cv2.destroyAllWindows()
        print("[信息] 视觉聊天已关闭")

    def capture_and_recognize(self):
        """单帧捕获并识别，供外部程序调用"""
        if self.cap is None:
            self.cap = cv2.VideoCapture(self.camera_index, cv2.CAP_DSHOW)
        ret, frame = self.cap.read()
        if not ret:
            return [], frame
        results = self.recognizer.recognize(frame)
        return results, frame


if __name__ == "__main__":
    API_KEY = "sk-68c4551a55934440a9083484d902bde0"
    vc = VisionChatAPI(api_key=API_KEY, personality_type="time")
    vc.start()