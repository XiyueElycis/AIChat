"""
视觉聊天模块 - 本地版
通过摄像头实时人脸识别，识别到指定人物后由规则引擎生成回应
无需API调用，完全离线运行

核心类:
  - LocalResponder: 本地规则引擎，根据时间、识别对象生成对应回复
  - VisionChat: 视觉聊天主类，整合人脸识别和回复生成

用法:
    python -m vision.vision_chat
"""
import cv2
import time
import json
from pathlib import Path
from .train_face import FaceRecognizer


# 预定义的问候语模板，按时间段和场景分类
GREETINGS = {
    "default": "诶？有人来了~ 你好呀！",
    "morning": "早上好呀~ 今天也要元气满满哦！",
    "afternoon": "下午好~ 有没有好好吃饭呀？",
    "evening": "晚上好~ 辛苦一天啦，休息一下吧~",
    "night": "这么晚还不睡呀~ 早点休息哦！",
    "welcome_back": "你回来啦~ 人家好想你（蹭蹭）",
    "first_time": "初次见面~ 我是若曦，请多关照呀！",
}


class LocalResponder:
    """本地回应生成器 - 使用规则引擎根据场景选择合适的回复
    优势: 零延迟、无需API、完全离线
    """

    def __init__(self, personality_config=None):
        """初始化回应生成器
        Args:
            personality_config: 角色设定字典，包含name, age, traits等
        """
        self.config = personality_config or {
            "name": "若曦",
            "age": 24,
            "traits": ["温柔", "会撒娇", "有点小脾气"],
        }
        self.greet_cooldown = {}    # 每人物的问候冷却时间
        self.cooldown_seconds = 30  # 冷却间隔，避免频繁问候

    def get_time_greeting(self):
        """根据当前时间返回合适的问候语"""
        hour = time.localtime().tm_hour
        if 6 <= hour < 10:
            return GREETINGS["morning"]
        elif 10 <= hour < 14:
            return GREETINGS["afternoon"]
        elif 14 <= hour < 18:
            return GREETINGS["afternoon"]
        elif 18 <= hour < 22:
            return GREETINGS["evening"]
        elif 22 <= hour or hour < 6:
            return GREETINGS["night"]
        return GREETINGS["default"]

    def generate_response(self, person_name, confidence, last_seen_seconds):
        """根据识别结果生成合适的回应
        Args:
            person_name: 识别到的人物名称
            confidence: 识别置信度
            last_seen_seconds: 上次见到此人的时间间隔(秒)，None=首次
        Returns:
            str or None: 生成的回复文本，None表示在冷却中不回复
        """
        # 置信度太低不打招呼
        if confidence < 0.6:
            return "嗯？好像有人？（揉眼睛）不太确定呢~"

        # 检查冷却时间，避免短时间重复问候
        now = time.time()
        last_greet = self.greet_cooldown.get(person_name, 0)
        if now - last_greet < self.cooldown_seconds:
            return None

        self.greet_cooldown[person_name] = now

        # 根据场景选择回复类型
        if last_seen_seconds is None or last_seen_seconds > 300:
            # 首次见面或超过5分钟没见 -> 按时段问候
            return self.get_time_greeting()
        elif last_seen_seconds > 60:
            # 1分钟以上没见 -> 欢迎回来
            return GREETINGS["welcome_back"]
        else:
            # 短时间内再次看到
            return f"嗯？{person_name}~ 人家看到你啦！"


class VisionChat:
    """视觉聊天主类 - 整合人脸识别和本地回复生成"""

    def __init__(self, model_path=None, personality_config=None, camera_index=0):
        """
        Args:
            model_path: YOLOv8模型路径
            personality_config: 角色设定
            camera_index: 摄像头设备索引
        """
        self.recognizer = FaceRecognizer(model_path)     # 人脸识别器
        self.responder = LocalResponder(personality_config)  # 回复生成器
        self.camera_index = camera_index
        self.cap = None           # 摄像头对象
        self.last_seen = {}       # 记录每人最后出现时间
        self.running = False      # 运行状态

    def start(self):
        """启动视觉聊天系统主循环"""
        # 打开摄像头
        self.cap = cv2.VideoCapture(self.camera_index, cv2.CAP_DSHOW)
        if not self.cap.isOpened():
            print("[错误] 无法打开摄像头")
            return

        self.running = True
        print("=" * 50)
        print("视觉聊天系统 - 本地版 已启动")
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

                current_people = set()  # 当前帧检测到的人物
                for r in results:
                    name = r["name"]
                    conf = r["confidence"]
                    current_people.add(name)

                    # 计算距上次见面的时间
                    last_seen_time = self.last_seen.get(name)
                    elapsed = time.time() - last_seen_time if last_seen_time else None

                    # 生成并输出回复
                    response = self.responder.generate_response(name, conf, elapsed)
                    if response:
                        print(f"\n[视觉] 检测到: {name} (置信度: {conf:.2f})")
                        print(f"她: {response}")
                        self.last_seen[name] = time.time()

                # 检测新出现的人
                new_people = current_people - detected_people
                if new_people:
                    print(f"[视觉] 新出现: {', '.join(new_people)}")

                # 检测离开的人
                left_people = detected_people - current_people
                if left_people:
                    for p in left_people:
                        print(f"[视觉] {p} 已离开视野")
                        self.last_seen[p] = time.time()

                detected_people = current_people

                # 在画面底部显示状态栏
                status = f"Detected: {len(current_people)} | Running..."
                cv2.putText(frame, status, (10, frame.shape[0] - 10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

                cv2.imshow("Vision Chat - Local", frame)

                # 按q键退出
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    break

        except KeyboardInterrupt:
            print("\n[信息] 视觉聊天已中断")
        finally:
            self.stop()

    def stop(self):
        """停止视觉聊天系统，释放资源"""
        self.running = False
        if self.cap:
            self.cap.release()
        cv2.destroyAllWindows()
        print("[信息] 视觉聊天已关闭")

    def capture_and_recognize(self):
        """单帧捕获并识别，供外部程序调用
        Returns:
            (results, frame): 识别结果列表和图像帧
        """
        if self.cap is None:
            self.cap = cv2.VideoCapture(self.camera_index, cv2.CAP_DSHOW)

        ret, frame = self.cap.read()
        if not ret:
            return [], frame

        results = self.recognizer.recognize(frame)
        return results, frame


if __name__ == "__main__":
    vc = VisionChat()
    vc.start()