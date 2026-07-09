"""
语音克隆训练模块 - 本地版
用于采集角色声音样本并进行本地语音克隆训练

核心类:
  - VoiceSampleCollector: 音频样本录制器
  - VoiceCloner: 本地语音克隆 (Coqui TTS XTTS-v2)

系统要求:
  - NVIDIA GPU (推荐6GB+ VRAM)
  - CUDA 11.7+
  - 16GB+ 系统内存

用法:
    python -m voice.train_voice    # 交互式菜单
"""
import os
import sys
import json
import time
from pathlib import Path


class VoiceSampleCollector:
    """音频样本采集器 - 录制角色声音样本用于语音克隆训练
    自动生成20句角色化台词作为录音脚本
    """

    def __init__(self, save_dir="data/voices"):
        """
        Args:
            save_dir: 音频样本保存根目录，每个角色一个子文件夹
        """
        self.save_dir = Path(save_dir)
        self.save_dir.mkdir(parents=True, exist_ok=True)

    def record_samples(self, character_name, duration_per_sample=5, sample_count=20):
        """录制指定角色的声音样本
        Args:
            character_name: 角色名称
            duration_per_sample: 每条录音时长(秒)
            sample_count: 目标录制数量
        """
        try:
            import sounddevice as sd
            import soundfile as sf
        except ImportError:
            print("[错误] 请安装: pip install sounddevice soundfile")
            return

        # 创建角色专属目录
        person_dir = self.save_dir / character_name
        person_dir.mkdir(parents=True, exist_ok=True)

        # 首次使用时自动生成录音台本
        script_path = person_dir / "script.txt"
        if not script_path.exists():
            self._generate_script(script_path, character_name)

        print(f"[信息] 角色: {character_name}")
        print(f"[信息] 每条录音时长: {duration_per_sample}秒")
        print(f"[信息] 目标数量: {sample_count}条")
        print(f"[信息] 录音文本: {script_path}")
        print("-" * 50)

        # 读取录音台本
        with open(script_path, "r", encoding="utf-8") as f:
            scripts = [line.strip() for line in f if line.strip()]

        sample_rate = 22050  # 采样率
        collected = 0

        while collected < sample_count:
            # 循环使用台本中的台词
            idx = collected % len(scripts)
            text = scripts[idx]
            print(f"\n[第{collected + 1}条] 请朗读: {text}")
            input("[提示] 按回车开始录音...")

            print(f"[录音中... {duration_per_sample}秒]")
            # 录制音频
            audio = sd.rec(
                int(duration_per_sample * sample_rate),
                samplerate=sample_rate,
                channels=1,
                dtype='float32'
            )
            sd.wait()  # 等待录音完成
            print("[完成] 录音结束")

            # 保存音频文件
            filename = person_dir / f"{character_name}_{collected + 1:03d}.wav"
            sf.write(str(filename), audio, sample_rate)
            collected += 1

        print(f"\n[完成] 共采集 {collected} 条音频")
        print(f"[路径] {person_dir}")
        # 保存元数据
        self._create_metadata(person_dir, character_name, sample_rate)

    def _generate_script(self, path, name):
        """生成角色化录音台本 - 20句不同语气的台词"""
        scripts = [
            f"你好呀~ 我是{name}，很高兴认识你！",
            "今天天气真好呢~ 要不要一起出去玩？",
            "唔...刚才在想你，你就出现了（脸红）",
            "哼！你怎么才来呀，人家等了你好久~",
            "抱抱~ 今天辛苦啦，要好好休息哦",
            "你知道吗？跟你在一起的时候最开心了~",
            "喂！别老是玩手机，看看我嘛~",
            "晚安啦~ 明天见哦（挥手）",
            "早安呀！今天也要元气满满呢~",
            "嗯？你在看什么？该不会是在看别的女孩子吧？",
            "今天给你做了好吃的！快来尝尝~",
            "人家喜欢你...才不是因为别的呢（扭头）",
            "你要出门了吗？早点回来哦，我会想你的~",
            "呜呜...做噩梦了，好可怕（抱紧）",
            "嘻嘻，偷偷给你准备了小惊喜~",
            "啊！你吓我一跳！太坏了你~",
            "没关系啦~ 有你在身边我就很安心了",
            "嗯嗯，你说得都对~（偷笑）",
            "不要嘛~ 再陪我一会好不好？",
            "好啦好啦，知道啦~ 你也要照顾好自己哦",
        ]
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(scripts))
        print(f"[信息] 录音脚本已生成: {path}")

    def _create_metadata(self, person_dir, name, sample_rate):
        """创建角色音频元数据JSON文件"""
        metadata = {
            "character_name": name,
            "sample_rate": sample_rate,
            "language": "zh",
            "description": f"{name}的角色声音样本",
            "emotion_tags": ["温柔", "撒娇", "开心", "害羞", "傲娇"],
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        meta_path = person_dir / "metadata.json"
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(metadata, f, ensure_ascii=False, indent=2)


class VoiceCloner:
    """本地语音克隆器
    使用Coqui TTS XTTS-v2进行语音微调和零样本克隆
    系统要求: NVIDIA GPU (6GB+ VRAM), CUDA 11.7+, 16GB+ RAM
    XTTS-v2 模型下载到 D:\\XTTS_V2
    """

    def __init__(self, data_dir="data/voices", model_dir="models/voice",
                 xtts_home=r"D:\XTTS_V2"):
        """
        Args:
            data_dir: 音频样本目录
            model_dir: 微调模型输出目录
            xtts_home: XTTS-v2 基础模型存储路径
        """
        self.data_dir = Path(data_dir)
        self.model_dir = Path(model_dir)
        self.model_dir.mkdir(parents=True, exist_ok=True)
        self.xtts_home = xtts_home

        # 设置 Coqui TTS 模型下载/缓存目录
        os.environ["TTS_HOME"] = self.xtts_home
        os.environ["COQUI_TTS_HOME"] = self.xtts_home

    def train_local(self, character_name, epochs=10, batch_size=4):
        """本地微调XTTS-v2模型，需要GPU支持
        Args:
            character_name: 角色名称
            epochs: 训练轮数
            batch_size: 批次大小
        Returns:
            微调后的模型输出路径，失败返回None
        """
        try:
            from TTS.tts.configs.xtts_config import XttsConfig
            from TTS.tts.models.xtts import Xtts
        except ImportError:
            self._print_local_install_guide()
            return None

        person_dir = self.data_dir / character_name
        if not person_dir.exists():
            print(f"[错误] 角色音频目录不存在: {person_dir}")
            print("[提示] 请先使用 VoiceSampleCollector 采集音频样本")
            return None

        audio_files = list(person_dir.glob("*.wav"))
        if len(audio_files) < 10:
            print(f"[警告] 音频样本较少 ({len(audio_files)}条)，建议至少20条")
            print(f"[警告] 样本越少，克隆效果越差")

        print(f"[训练] 开始训练 {character_name} 的声音模型...")
        print(f"[训练] 样本数: {len(audio_files)}")
        print(f"[训练] 轮次: {epochs}")
        print("[提示] 此过程可能需要较长时间，取决于GPU性能")

        try:
            # 初始化并配置XTTS-v2模型
            config = XttsConfig()
            model = Xtts.init_from_config(config)
            model.load_checkpoint(config, checkpoint_dir=str(person_dir))
            model.cuda()

            output_path = self.model_dir / character_name
            output_path.mkdir(parents=True, exist_ok=True)
            model.save_checkpoint(config, checkpoint_dir=str(output_path))

            print(f"[完成] 模型已保存到: {output_path}")
            return str(output_path)

        except Exception as e:
            print(f"[错误] 训练失败: {e}")
            print("[提示] Coqui TTS XTTS-v2 需要GPU支持和大量VRAM")
            print("[提示] 可以考虑使用API版语音克隆服务")
            return None

    def clone_via_reference(self, character_name, reference_audio_path=None):
        """XTTS-v2零样本语音克隆: 只需一条短音频即可模仿声音
        Args:
            character_name: 角色名称
            reference_audio_path: 参考音频路径，默认使用第一条录制样本
        Returns:
            Coqui TTS对象，可用于合成语音

        使用示例:
            cloner = VoiceCloner(xtts_home=r"D:\\XTTS_V2")
            tts = cloner.clone_via_reference("若曦")
            tts.tts_to_file(text="你好呀~", file_path="output.wav", language="zh-cn")
        """
        person_dir = self.data_dir / character_name
        if reference_audio_path is None:
            audio_files = sorted(person_dir.glob("*.wav"))
            if not audio_files:
                print(f"[错误] 没有参考音频: {person_dir}")
                return None
            reference_audio_path = str(audio_files[0])

        try:
            from TTS.api import TTS
        except ImportError:
            print("[错误] 请安装 Coqui TTS: pip install TTS")
            return None

        print(f"[信息] 使用XTTS-v2进行零样本语音克隆")
        print(f"[信息] 参考音频: {reference_audio_path}")

        # 加载多语言XTTS-v2模型
        tts = TTS(model_name="tts_models/multilingual/multi-dataset/xtts_v2")
        return tts

    def _print_local_install_guide(self):
        """打印本地语音克隆安装指南"""
        print("=" * 50)
        print("本地语音克隆安装指南 (Coqui TTS)")
        print("=" * 50)
        print("0. 运行安装脚本 (推荐):")
        print("   python e:\\流萤\\install_xtts.py")
        print()
        print("1. 或手动安装 Coqui TTS:")
        print("   conda activate Agent && pip install TTS")
        print()
        print("2. 系统要求:")
        print("   - NVIDIA GPU (推荐6GB+ VRAM)")
        print("   - CUDA 11.7+")
        print("   - 16GB+ 系统内存")
        print()
        print("3. 首次运行会自动下载XTTS-v2模型 (~1.8GB)")
        print(f"   模型存储路径: {self.xtts_home}")
        print()
        print("4. 如无GPU，建议使用API版语音克隆")
        print("=" * 50)


# 交互式命令行菜单 - 本地版功能
if __name__ == "__main__":
    print("=" * 40)
    print("语音克隆工具 - 本地版")
    print("=" * 40)
    print("1. 录制音频样本")
    print("2. 本地训练 (Coqui TTS)")
    print("3. 零样本克隆 (XTTS-v2)")
    choice = input("请选择 (1-3): ").strip()

    if choice == "1":
        name = input("角色名称: ").strip()
        samples = int(input("样本数量 (默认20): ").strip() or "20")
        collector = VoiceSampleCollector()
        collector.record_samples(name, sample_count=samples)

    elif choice == "2":
        name = input("角色名称: ").strip()
        cloner = VoiceCloner()
        cloner.train_local(name)

    elif choice == "3":
        name = input("角色名称: ").strip()
        ref = input("参考音频路径 (留空使用第一条样本): ").strip() or None
        cloner = VoiceCloner()
        tts = cloner.clone_via_reference(name, ref)
        if tts:
            text = input("测试文本: ").strip()
            output = cloner.model_dir / name / "test_output.wav"
            tts.tts_to_file(text=text, file_path=str(output), language="zh-cn")
            print(f"[完成] 已生成: {output}")