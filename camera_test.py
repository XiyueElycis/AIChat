"""
摄像头测试工具
用于验证电脑摄像头是否正常工作
功能:
  - 扫描并列出所有可用摄像头
  - 实时预览摄像头画面
  - 按S键截图保存到 data/faces/
  - 显示摄像头分辨率、帧率等信息

用法:
    python camera_test.py
    或从代码调用: from camera_test import test_camera, list_cameras
"""
import cv2
import sys


def test_camera(camera_index=0):
    """测试指定索引的摄像头，实时预览并支持截图
    Args:
        camera_index: 摄像头设备索引，默认0(第一个摄像头)
    Returns:
        bool: 测试是否成功
    """
    print("=" * 40)
    print("摄像头测试工具")
    print("=" * 40)

    # 打开摄像头 (Windows下使用CAP_DSHOW以获得更好的兼容性)
    cap = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)
    if not cap.isOpened():
        print(f"[错误] 无法打开摄像头 (索引: {camera_index})")
        print("[提示] 尝试其他摄像头索引，例如 camera_test.test_camera(1)")
        return False

    # 获取摄像头参数
    width = cap.get(cv2.CAP_PROP_FRAME_WIDTH)
    height = cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
    fps = cap.get(cv2.CAP_PROP_FPS)

    print(f"[信息] 摄像头已连接")
    print(f"[信息] 分辨率: {int(width)}x{int(height)}")
    print(f"[信息] 帧率: {fps:.1f} FPS")
    print("[提示] 按 'q' 键或 ESC 退出测试")
    print("[提示] 按 's' 键截图保存")
    print("-" * 40)

    screenshot_count = 0  # 截图计数
    try:
        while True:
            # 读取一帧画面
            ret, frame = cap.read()
            if not ret:
                print("[警告] 读取帧失败")
                break

            # 在画面上叠加提示文字
            cv2.putText(frame, "Camera Test - Press Q to quit", (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

            # 显示画面
            cv2.imshow("Camera Test", frame)

            # 检测键盘输入
            key = cv2.waitKey(1) & 0xFF
            if key == ord('q') or key == 27:  # q键或ESC键退出
                print("[信息] 用户退出测试")
                break
            elif key == ord('s'):  # s键截图
                screenshot_count += 1
                filename = f"data/faces/screenshot_{screenshot_count}.jpg"
                cv2.imwrite(filename, frame)
                print(f"[信息] 截图已保存: {filename}")

    except KeyboardInterrupt:
        print("\n[信息] 测试被中断")
    finally:
        # 释放摄像头资源并关闭所有OpenCV窗口
        cap.release()
        cv2.destroyAllWindows()
        print("[信息] 摄像头已释放，窗口已关闭")

    return True


def list_cameras(max_index=5):
    """扫描系统上所有可用摄像头并列出设备信息
    Args:
        max_index: 最大扫描索引数(检查0~max_index-1)
    Returns:
        list: 可用摄像头列表 [(索引, 宽度, 高度), ...]
    """
    print("正在扫描可用摄像头...")
    available = []
    for i in range(max_index):
        # 尝试打开每个索引的摄像头设备
        cap = cv2.VideoCapture(i, cv2.CAP_DSHOW)
        if cap.isOpened():
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            available.append((i, width, height))
            cap.release()  # 立即释放，避免占用
    if available:
        print(f"找到 {len(available)} 个可用摄像头:")
        for idx, w, h in available:
            print(f"  索引 {idx}: {w}x{h}")
    else:
        print("未找到可用摄像头")
    return available


# 命令行交互菜单
if __name__ == "__main__":
    print("1. 列出所有摄像头")
    print("2. 测试默认摄像头 (索引0)")
    print("3. 测试指定摄像头")
    choice = input("请选择 (1/2/3): ").strip()

    if choice == "1":
        list_cameras()
    elif choice == "2":
        test_camera(0)
    elif choice == "3":
        idx = int(input("输入摄像头索引: ").strip())
        test_camera(idx)
    else:
        print("无效选择")
        sys.exit(1)