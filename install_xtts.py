"""
XTTS-v2 模型安装脚本
请在外部终端中运行此脚本 (不要在IDE终端中运行):
    PowerShell:
        D:\Anaconda\envs\Agent\python.exe e:\流萤\install_xtts.py

    CMD:
        D:\Anaconda\envs\Agent\python.exe e:\流萤\install_xtts.py

此脚本将:
  1. 安装 Coqui TTS 到 Agent conda 环境 (多源自动切换)
  2. 下载 XTTS-v2 模型 (~1.8GB) 到 D:\XTTS_V2 (多源自动切换)
  3. 创建 .pth 文件方便 Python 自动找到 TTS 包
"""
import sys
import os
import subprocess
import time
import urllib.request
import socket
from pathlib import Path

# ============ 配置 ============
PYTHON_EXE = r"D:\Anaconda\envs\Agent\python.exe"
TTS_MODEL_DIR = Path(r"D:\XTTS_V2")

# Pip 镜像源列表 (按优先级排序，前面优先)
PIP_SOURCES = [
    ("清华源", "https://pypi.tuna.tsinghua.edu.cn/simple"),
    ("阿里云", "https://mirrors.aliyun.com/pypi/simple"),
    ("腾讯云", "https://mirrors.cloud.tencent.com/pypi/simple"),
    ("华为云", "https://repo.huaweicloud.com/repository/pypi/simple"),
    ("中科大", "https://pypi.mirrors.ustc.edu.cn/simple"),
    ("官方PyPI", "https://pypi.org/simple"),
]

# HuggingFace 镜像源 (用于下载模型文件)
HF_MIRRORS = [
    ("HF镜像站", "https://hf-mirror.com"),
    ("HF官方", "https://huggingface.co"),
]

# 请求超时配置 (秒)
PIP_TIMEOUT = 600       # pip install 总超时
PIP_RETRY_TIMEOUT = 30  # 单次连接超时
HF_DOWNLOAD_TIMEOUT = 1200  # 模型下载总超时


def test_network(source_name, url, timeout=5):
    """测试指定源是否可达
    Args:
        source_name: 源名称(用于日志)
        url: 测试URL
        timeout: 超时秒数
    Returns:
        (可达性布尔值, 延迟毫秒)
    """
    try:
        start = time.time()
        req = urllib.request.Request(url, method='HEAD')
        resp = urllib.request.urlopen(req, timeout=timeout)
        elapsed = (time.time() - start) * 1000
        resp.close()
        print(f"  [{source_name}] ✓ 可达 (延迟: {elapsed:.0f}ms)")
        return True, elapsed
    except Exception as e:
        print(f"  [{source_name}] ✗ 不可达 ({e})")
        return False, None


def detect_host(url):
    """从URL中提取主机名"""
    from urllib.parse import urlparse
    parsed = urlparse(url)
    return parsed.hostname


def test_all_sources(sources, label):
    """批量测试所有源的网络连通性并排序
    Args:
        sources: [(名称, URL), ...]
        label: 类别标签(如"Pip源"/"模型源")
    Returns:
        按可用性排序后的源列表 (可达在前，按延迟升序)
    """
    print(f"\n[网络检测] 正在检测{label}连通性...")
    results = []
    for name, url in sources:
        host = detect_host(url) if url.startswith("http") else url
        ok, latency = test_network(name, host if host else url, timeout=3)
        results.append((name, url, ok, latency))
        time.sleep(0.3)

    reachable = [(n, u, l) for n, u, ok, l in results if ok and l is not None]
    unreachable = [(n, u) for n, u, ok, _ in results if not ok]

    reachable.sort(key=lambda x: x[2])

    print(f"\n[网络检测] {label}检测结果:")
    if reachable:
        print(f"  可用的源 ({len(reachable)}个):")
        for name, url, latency in reachable:
            print(f"    {name}: {latency:.0f}ms")
    if unreachable:
        print(f"  不可用的源 ({len(unreachable)}个):")
        for name, url in unreachable:
            print(f"    {name}")

    return reachable, unreachable


def run_pip_install(package, source_name, source_url, extra_args=None):
    """使用指定源执行 pip install
    Args:
        package: 包名
        source_name: 源名称
        source_url: 源URL
        extra_args: 额外pip参数列表
    Returns:
        (是否成功, 耗时秒数)
    """
    cmd = [
        PYTHON_EXE, "-m", "pip", "install", package,
        "-i", source_url,
        "--trusted-host", detect_host(source_url),
        "--default-timeout", str(PIP_RETRY_TIMEOUT),
        "--retries", "3",
    ]
    if extra_args:
        cmd.extend(extra_args)

    print(f"\n  [{source_name}] {' '.join(cmd)}")
    start = time.time()

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=PIP_TIMEOUT)
        elapsed = time.time() - start

        stderr = result.stderr.strip()
        stdout = result.stdout.strip()

        if result.returncode == 0:
            if stdout:
                last_lines = stdout.split("\n")[-3:]
                for line in last_lines:
                    print(f"    {line}")
            print(f"  [{source_name}] ✓ 成功 (耗时: {elapsed:.0f}s)")
            return True, elapsed
        else:
            error_msg = stderr.split("\n")[-5:] if stderr else stdout.split("\n")[-5:]
            print(f"  [{source_name}] ✗ 失败 (返回码: {result.returncode})")
            for line in error_msg:
                print(f"    {line}")
            return False, elapsed

    except subprocess.TimeoutExpired:
        elapsed = time.time() - start
        print(f"  [{source_name}] ✗ 超时 (已等待: {elapsed:.0f}s)")
        return False, elapsed
    except Exception as e:
        elapsed = time.time() - start
        print(f"  [{source_name}] ✗ 异常: {e}")
        return False, elapsed


def run_pip_install_with_fallback(package, extra_args=None):
    """尝试多个源安装包，自动切换
    Args:
        package: 包名
        extra_args: 额外pip参数
    Returns:
        (是否成功, 最终使用的源名称)
    """
    reachable, unreachable = test_all_sources(PIP_SOURCES, "Pip")

    if not reachable:
        print("[错误] 所有Pip源均不可达！请检查网络连接")
        return False, None

    for source_name, source_url, _latency in reachable:
        ok, elapsed = run_pip_install(package, source_name, source_url, extra_args)
        if ok:
            return True, source_name
        print(f"  [切换] {source_name} 失败，尝试下一个源...")

    print("[错误] 所有源均安装失败")
    return False, None


def step1_install_tts():
    """第1步: 安装 Coqui TTS 到 Agent 环境 (多源自动切换)"""
    print("=" * 50)
    print("第1步: 安装 Coqui TTS")
    print("=" * 50)

    # 先升级pip
    print("\n[子步骤] 升级 pip...")
    ok, src = run_pip_install_with_fallback("pip", ["--upgrade"])
    if ok:
        print(f"[成功] pip 已升级 (使用: {src})")
    else:
        print("[警告] pip 升级失败，继续安装 TTS...")

    # 安装主要包
    packages = [
        ("TTS", None),
        ("numpy", None),
        ("scipy", None),
    ]

    all_ok = True
    for pkg_name, extra in packages:
        print(f"\n[子步骤] 安装 {pkg_name}...")
        ok, src = run_pip_install_with_fallback(pkg_name, extra)
        if ok:
            print(f"[成功] {pkg_name} 安装完成 (使用: {src})")
        else:
            print(f"[错误] {pkg_name} 安装失败")
            all_ok = False

    return all_ok


def step2_download_model():
    """第2步: 下载 XTTS-v2 模型 (多源自动切换 + HuggingFace镜像)"""
    print("\n" + "=" * 50)
    print("第2步: 下载 XTTS-v2 模型")
    print("=" * 50)

    os.environ["TTS_HOME"] = str(TTS_MODEL_DIR)
    os.environ["COQUI_TTS_HOME"] = str(TTS_MODEL_DIR)
    TTS_MODEL_DIR.mkdir(parents=True, exist_ok=True)

    print(f"[信息] 模型目录: {TTS_MODEL_DIR}")
    print("[信息] 模型大小约 1.8GB，请耐心等待...")

    # 检测 HuggingFace 镜像可达性
    reachable, unreachable = test_all_sources(HF_MIRRORS, "HuggingFace模型")

    for mirror_name, mirror_url in reachable + [(n, u) for n, u, _ in unreachable]:
        print(f"\n[尝试] HuggingFace源: {mirror_name} ({mirror_url})")

        script = f"""
import os
import time
os.environ["TTS_HOME"] = r"{TTS_MODEL_DIR}"
os.environ["COQUI_TTS_HOME"] = r"{TTS_MODEL_DIR}"
os.environ["HF_ENDPOINT"] = r"{mirror_url}"

print(f"[信息] 使用HF源: {{os.environ['HF_ENDPOINT']}}")
print("[信息] 正在加载 XTTS-v2 模型...")
print("[提示] 首次下载约1.8GB，请耐心等待")

start = time.time()
try:
    from TTS.api import TTS
    tts = TTS(model_name="tts_models/multilingual/multi-dataset/xtts_v2")
    elapsed = time.time() - start
    print(f"[成功] XTTS-v2 模型加载完毕 (耗时: {{elapsed:.0f}}s)")

    print("[测试] 正在生成测试语音...")
    test_text = "你好呀，我是若曦，很高兴认识你！"
    output = r"{str(TTS_MODEL_DIR / 'test_output.wav').replace(chr(92), '/')}"
    tts.tts_to_file(text=test_text, file_path=output, language="zh-cn")
    print(f"[成功] 测试语音已保存: {{output}}")
    print("__SUCCESS__")

except Exception as e:
    print(f"[失败] {{e}}")
    print("__FAILED__")
"""

        try:
            result = subprocess.run(
                [PYTHON_EXE, "-c", script],
                capture_output=True,
                text=True,
                timeout=HF_DOWNLOAD_TIMEOUT,
            )

            output = result.stdout + result.stderr

            if "__SUCCESS__" in output:
                print(f"[成功] 模型下载完成 (使用: {mirror_name})")
                return True
            elif "__FAILED__" in output:
                print(f"[失败] 当前源下载失败，尝试下一个...")
                err_lines = [l for l in output.split("\n") if l.strip()][-5:]
                for line in err_lines:
                    print(f"  {line}")
            else:
                print(f"[异常] 未收到完成信号，尝试下一个源...")
                last_lines = output.split("\n")[-8:]
                for line in last_lines:
                    if line.strip():
                        print(f"  {line}")

        except subprocess.TimeoutExpired:
            print(f"[超时] 下载超时 ({HF_DOWNLOAD_TIMEOUT}s)，切换下一个源...")
        except Exception as e:
            print(f"[异常] {e}，切换下一个源...")

    print("[错误] 所有HuggingFace源均无法下载模型")
    print("[提示] 请检查网络或尝试手动下载模型")
    return False


def step3_create_pth():
    """第3步: 创建 .pth 文件让 Conda 环境能找到 TTS 安装的包"""
    print("\n" + "=" * 50)
    print("第3步: 创建路径配置")
    print("=" * 50)

    site_packages = Path(r"D:\Anaconda\envs\Agent\Lib\site-packages")
    pth_file = site_packages / "xtts_paths.pth"

    try:
        with open(pth_file, "w") as f:
            f.write(str(TTS_MODEL_DIR) + "\n")
        print(f"[成功] 路径文件已创建: {pth_file}")
        print(f"[内容] {TTS_MODEL_DIR}")
    except PermissionError:
        print(f"[警告] 无法写入 {pth_file}")
        print(f"[提示] 请在代码中使用 sys.path.insert(0, r'{TTS_MODEL_DIR}')")


def main():
    print("=" * 60)
    print("XTTS-v2 模型安装脚本 v2 (多源自动切换)")
    print(f"Python:  {PYTHON_EXE}")
    print(f"模型目录: {TTS_MODEL_DIR}")
    print("=" * 60)

    if not step1_install_tts():
        print("\n[失败] Coqui TTS 安装失败")
        print("[手动安装] conda activate Agent && pip install TTS")
        return

    print("\n[完成] Coqui TTS 安装成功")

    if not step2_download_model():
        print("\n[失败] 模型下载失败")
        print("[提示] 请稍后重试或手动下载模型")
        return

    print("\n[完成] XTTS-v2 模型下载成功")

    step3_create_pth()

    print("\n" + "=" * 60)
    print("全部完成！")
    print("=" * 60)
    print(f"模型位置: {TTS_MODEL_DIR}")
    print(f"测试音频: {TTS_MODEL_DIR / 'test_output.wav'}")
    print()
    print("使用方法:")
    print(f"  import os")
    print(f"  os.environ['TTS_HOME'] = r'{TTS_MODEL_DIR}'")
    print(f"  from TTS.api import TTS")
    print(f"  tts = TTS(model_name='tts_models/multilingual/multi-dataset/xtts_v2')")


if __name__ == "__main__":
    main()