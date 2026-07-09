"""
YOLOv8人脸识别训练模块
使用YOLOv8分类模型实现人脸识别功能
工作流程: 采集样本 -> 准备数据集 -> 训练模型 -> 推理识别

核心类:
  - FaceDataCollector: 摄像头采集人脸样本
  - FaceTrainer: 训练YOLOv8分类模型
  - FaceRecognizer: 加载模型进行实时人脸识别

用法:
    python -m vision.train_face    # 交互式菜单
"""
import cv2
import os
import json
import time
from pathlib import Path


class FaceDataCollector:
    """人脸数据采集器 - 通过摄像头自动/手动采集人脸图像用于YOLOv8训练"""

    def __init__(self, save_dir="data/faces"):
        """初始化采集器
        Args:
            save_dir: 样本保存目录，每个人物一个子文件夹
        """
        self.save_dir = Path(save_dir)
        self.save_dir.mkdir(parents=True, exist_ok=True)
        # 使用OpenCV Haar级联分类器进行人脸检测
        self.face_cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        )

    def collect_samples(self, person_name, sample_count=100):
        """采集指定人物的人脸样本
        Args:
            person_name: 人物名称，将作为分类标签
            sample_count: 目标采集数量

        操作说明:
            - 按 'c' 切换自动采集开关 (每0.3秒自动截取)
            - 按 空格 手动采集当前帧
            - 按 'q' 退出采集
        """
        # 创建人物专属目录
        person_dir = self.save_dir / person_name
        person_dir.mkdir(parents=True, exist_ok=True)

        # 检查已有样本数，支持断点续采
        existing = len(list(person_dir.glob("*.jpg")))
        print(f"[信息] 人物: {person_name}")
        print(f"[信息] 已有样本: {existing} 张")
        print(f"[信息] 目标采集: {sample_count} 张")
        print("[提示] 按 'q' 退出，按 'c' 开始自动采集")
        print("-" * 40)

        # 打开默认摄像头
        cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
        if not cap.isOpened():
            print("[错误] 无法打开摄像头")
            return

        collected = existing      # 当前已采集数
        auto_collect = False       # 自动采集开关
        last_capture = time.time() # 上次采集时间，用于控制采样频率

        while collected < sample_count:
            ret, frame = cap.read()
            if not ret:
                break

            # 转为灰度图进行人脸检测
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = self.face_cascade.detectMultiScale(
                gray, scaleFactor=1.1, minNeighbors=5, minSize=(80, 80)
            )

            # 绘制人脸框并采集
            for (x, y, w, h) in faces:
                cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 255, 0), 2)

                # 自动采集模式: 每隔0.3秒截取一张
                if auto_collect and time.time() - last_capture > 0.3:
                    face_img = frame[y:y + h, x:x + w]  # 裁剪人脸区域
                    face_img = cv2.resize(face_img, (224, 224))  # 缩放到统一尺寸
                    collected += 1
                    filename = person_dir / f"{person_name}_{collected:04d}.jpg"
                    cv2.imwrite(str(filename), face_img)
                    last_capture = time.time()

            # 屏幕显示采集状态
            status = f"Collecting: {collected}/{sample_count} (Auto: {'ON' if auto_collect else 'OFF'})"
            cv2.putText(frame, status, (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            cv2.putText(frame, f"Person: {person_name}", (10, 60),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 0, 0), 2)

            cv2.imshow("Face Data Collection", frame)

            # 键盘控制
            key = cv2.waitKey(1) & 0xFF
            if key == ord('q'):
                break
            elif key == ord('c'):
                auto_collect = not auto_collect
                print(f"[信息] 自动采集: {'开启' if auto_collect else '关闭'}")
            elif key == ord(' '):  # 空格键手动采集
                face_img = frame[y:y + h, x:x + w] if len(faces) > 0 else frame[100:324, 100:324]
                face_img = cv2.resize(face_img, (224, 224))
                collected += 1
                filename = person_dir / f"{person_name}_{collected:04d}.jpg"
                cv2.imwrite(str(filename), face_img)
                print(f"[信息] 手动采集: {collected}/{sample_count}")

        cap.release()
        cv2.destroyAllWindows()
        print(f"[完成] 共采集 {collected} 张样本")
        print(f"[路径] {person_dir}")


class FaceTrainer:
    """YOLOv8人脸识别训练器 - 使用采集的样本训练分类模型"""

    def __init__(self, data_dir="data/faces", model_dir="models"):
        """
        Args:
            data_dir: 人脸样本根目录 (每个子目录=一个人物)
            model_dir: 模型输出目录
        """
        self.data_dir = Path(data_dir)
        self.model_dir = Path(model_dir)
        self.model_dir.mkdir(parents=True, exist_ok=True)

    def prepare_dataset(self):
        """准备训练数据集: 扫描样本目录，按8:2划分训练集和验证集
        Returns:
            train_images, train_labels, val_images, val_labels, labels(标签映射字典)
        """
        labels = {}          # index->name 映射
        label_index = {}     # name->index 映射
        current_idx = 0

        train_images = []
        train_labels = []
        val_images = []
        val_labels = []

        # 遍历每个人物文件夹
        for person_dir in self.data_dir.iterdir():
            if not person_dir.is_dir():
                continue
            person_name = person_dir.name
            if person_name not in label_index:
                label_index[person_name] = current_idx
                current_idx += 1

            # 收集该人物的所有图片
            images = list(person_dir.glob("*.jpg")) + list(person_dir.glob("*.png"))
            if len(images) == 0:
                continue

            # 按80%训练、20%验证划分
            split_idx = int(len(images) * 0.8)
            for img_path in images[:split_idx]:
                train_images.append(str(img_path))
                train_labels.append(label_index[person_name])
            for img_path in images[split_idx:]:
                val_images.append(str(img_path))
                val_labels.append(label_index[person_name])

            labels[label_index[person_name]] = person_name

        # 保存标签映射到JSON文件，供识别时使用
        labels_path = self.model_dir / "face_labels.json"
        with open(labels_path, "w", encoding="utf-8") as f:
            json.dump(labels, f, ensure_ascii=False, indent=2)

        print(f"[数据准备] 人物标签: {labels}")
        print(f"[数据准备] 训练集: {len(train_images)} 张")
        print(f"[数据准备] 验证集: {len(val_images)} 张")

        return train_images, train_labels, val_images, val_labels, labels

    def train(self, epochs=50, imgsz=224):
        """训练YOLOv8人脸识别分类模型
        Args:
            epochs: 训练轮数
            imgsz: 输入图像尺寸
        Returns:
            训练好的YOLO模型对象
        """
        try:
            from ultralytics import YOLO
        except ImportError:
            print("[错误] 请先安装 ultralytics: pip install ultralytics")
            return None

        # 准备数据集
        train_images, train_labels, val_images, val_labels, labels = self.prepare_dataset()

        if len(train_images) == 0:
            print("[错误] 没有训练数据，请先使用 FaceDataCollector 采集人脸样本")
            return None

        # 生成YOLO训练配置文件
        data_yaml_path = self.model_dir / "face_data.yaml"
        import yaml
        data_config = {
            "path": str(self.data_dir.parent.absolute()),
            "train": str(self.data_dir.absolute()),
            "val": str(self.data_dir.absolute()),
            "nc": len(labels),           # 类别数
            "names": list(labels.values()),  # 类别名称列表
        }
        with open(data_yaml_path, "w", encoding="utf-8") as f:
            yaml.dump(data_config, f, allow_unicode=True)

        print(f"[训练] 开始训练 YOLOv8 人脸识别模型...")
        print(f"[训练] 类别数: {len(labels)}")
        print(f"[训练] 类别名: {list(labels.values())}")

        # 加载预训练模型并开始训练
        model = YOLO("yolov8n-cls.pt")

        results = model.train(
            data=str(data_yaml_path),
            epochs=epochs,
            imgsz=imgsz,
            project=str(self.model_dir),
            name="face_recognition",
            exist_ok=True,
        )

        print(f"[完成] 模型已保存到: {self.model_dir / 'face_recognition'}")
        return model

    def export_onnx(self):
        """将训练好的模型导出为ONNX格式，便于跨平台部署"""
        onnx_path = self.model_dir / "face_recognition" / "weights" / "best.onnx"
        model = YOLO(str(onnx_path.parent / "best.pt"))
        model.export(format="onnx")
        print(f"[完成] ONNX模型已导出")


class FaceRecognizer:
    """人脸识别器 - 使用训练好的YOLOv8模型进行实时人脸识别"""

    def __init__(self, model_path=None):
        """
        Args:
            model_path: 训练好的模型路径，默认从models目录加载
        """
        self.model_path = model_path or "models/face_recognition/weights/best.pt"
        self.model = None           # YOLO模型对象
        self.labels = {}            # 标签映射: index->name
        self._load_model()          # 加载模型

        # Haar级联分类器用于人脸检测(定位脸的位置)
        self.face_cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        )

    def _load_model(self):
        """加载训练好的YOLOv8模型和标签映射"""
        try:
            from ultralytics import YOLO
            if os.path.exists(self.model_path):
                self.model = YOLO(self.model_path)
                # 读取标签映射文件
                labels_path = Path(self.model_path).parent.parent.parent / "face_labels.json"
                if labels_path.exists():
                    with open(labels_path, "r", encoding="utf-8") as f:
                        self.labels = json.load(f)
                    # JSON的key是字符串，转为int
                    self.labels = {int(k): v for k, v in self.labels.items()}
                print(f"[信息] 模型已加载: {self.model_path}")
                print(f"[信息] 识别标签: {self.labels}")
            else:
                print(f"[警告] 模型文件不存在: {self.model_path}")
                print("[提示] 请先运行 train_face.py 训练模型")
        except ImportError:
            print("[警告] ultralytics 未安装，人脸识别功能不可用")

    def recognize(self, frame):
        """对一帧图像进行人脸检测和识别
        Args:
            frame: OpenCV BGR格式图像
        Returns:
            list[dict]: 识别结果列表 [{name, confidence, bbox}, ...]
        """
        if self.model is None:
            return []

        # 先用Haar检测人脸位置
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = self.face_cascade.detectMultiScale(
            gray, scaleFactor=1.1, minNeighbors=5, minSize=(80, 80)
        )

        results_list = []
        for (x, y, w, h) in faces:
            # 裁剪人脸区域并缩放到模型输入尺寸
            face_img = frame[y:y + h, x:x + w]
            face_img = cv2.resize(face_img, (224, 224))

            # YOLOv8分类推理
            pred = self.model(face_img, verbose=False)
            if hasattr(pred[0], 'probs') and pred[0].probs is not None:
                probs = pred[0].probs
                cls_id = int(probs.top1)          # 最可能的类别ID
                confidence = float(probs.top1conf) # 置信度
                name = self.labels.get(cls_id, f"未知-{cls_id}")
                results_list.append({
                    "name": name,
                    "confidence": confidence,
                    "bbox": (x, y, w, h),          # 人脸边界框
                })

        return results_list

    def draw_results(self, frame, results):
        """在画面上绘制识别结果框和标签
        Args:
            frame: 原始图像
            results: recognize()返回的识别结果
        Returns:
            绘制后的图像
        """
        for r in results:
            x, y, w, h = r["bbox"]
            name = r["name"]
            conf = r["confidence"]

            # 高置信度绿色框，低置信度橙色框
            color = (0, 255, 0) if conf > 0.7 else (0, 165, 255)
            cv2.rectangle(frame, (x, y), (x + w, y + h), color, 2)
            label = f"{name} ({conf:.2f})"
            cv2.putText(frame, label, (x, y - 10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)

        return frame


# 交互式命令行入口
if __name__ == "__main__":
    import sys

    print("=" * 40)
    print("人脸识别训练工具")
    print("=" * 40)
    print("1. 采集人脸数据")
    print("2. 训练模型")
    print("3. 测试识别效果")
    print("4. 全部流程 (采集 -> 训练 -> 测试)")
    choice = input("请选择 (1/2/3/4): ").strip()

    if choice == "1":
        name = input("输入人物名称: ").strip()
        count = input("采集数量 (默认100): ").strip()
        count = int(count) if count else 100
        collector = FaceDataCollector()
        collector.collect_samples(name, count)

    elif choice == "2":
        trainer = FaceTrainer()
        trainer.train()

    elif choice == "3":
        # 加载模型并实时测试识别效果
        recognizer = FaceRecognizer()
        if recognizer.model is None:
            print("[错误] 模型未加载，无法测试")
            sys.exit(1)

        cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
        print("[提示] 按 'q' 退出测试")
        while True:
            ret, frame = cap.read()
            if not ret:
                break
            results = recognizer.recognize(frame)
            frame = recognizer.draw_results(frame, results)
            # 高置信度识别结果打印到控制台
            for r in results:
                if r["confidence"] > 0.7:
                    print(f"[识别] 检测到: {r['name']} (置信度: {r['confidence']:.2f})")

            cv2.imshow("Face Recognition Test", frame)
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break
        cap.release()
        cv2.destroyAllWindows()

    elif choice == "4":
        # 一键完成全流程
        name = input("输入人物名称: ").strip()
        count = int(input("采集数量: ").strip())
        collector = FaceDataCollector()
        collector.collect_samples(name, count)
        trainer = FaceTrainer()
        trainer.train()
        print("[完成] 全流程完毕！")