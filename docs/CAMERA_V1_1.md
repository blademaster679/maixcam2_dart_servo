# 内部 V1.1 底板 FPC2 摄像头调用记录

本文记录的是内部 V1.1 底板，接线基准为 `SCH_载板V1.1_2026-11-13.pdf`；OS04A10 与 MaixPy 4.12.5 的测试结果也对应该版本。项目后续载板基线为内部 V1.2。本页接线和通过记录只作为内部 V1.1 的历史证据；换到内部 V1.2 后须按该版原理图和实板重新核对，测试结果不自动继承。

## 接线与故障原因

原理图第 2 页给出如下接线。

| FPC2 信号 | FPC2 引脚 | SoC 接口 | SoC 引脚 |
|---|---:|---|---|
| CAM_SCL | 19 | I2C7_SCL | A8 |
| CAM_SDA | 21 | I2C7_SDA | A9 |
| SENSOR_RSTN0 | 17 | 摄像头复位 | 由原摄像头驱动配置 |
| MCLK0 | 18 | 摄像头时钟 | 由原摄像头驱动配置 |
| 3V3 | 22 | 摄像头模组电源 | 底板 3V3 |

CAM_SCL/SDA 经 Q1 ES3134KZ 做 1.8 V / 3.3 V 电平转换，再经 51 Ω 串联电阻
接 I2C7。A8/A9 的 pad 地址分别为 `0x0230006c` / `0x02300078`，
`[18:16]` 应设为复用值 3。

MaixPy 4.12.5 默认在 `/dev/i2c-0` 探测和配置摄像头。实测在该底板上会报告
I2C0 `lost arbitration`，读取首帧失败。改用 I2C7 后能够读出 OS04A10 芯片 ID
`0x530441`，但多媒体初始化又会把 A8/A9 从 `0x30083` 重置为 `0x83`，导致
后续传感器寄存器访问报 `Remote I/O error`。

适配库接管独立摄像头进程的 `open/open64/openat/openat64`，将精确路径
`/dev/i2c-0` 转到 `/dev/i2c-7`。每次打开 I2C7 时检查并补回 A8/A9 的 I2C7 复用。
此外，在 OS04A10 注册传感器时，将它的总线设置回调从 I2C0 改为 I2C7，
使 ISP 后台提交的寄存器表也使用正确总线。仅重定向 `open()` 可以初始化和取帧，
但不能保证后台曝光、增益及 LCG 设置到达传感器；必须结合寄存器读回验证。
该进程内所有打开 I2C0 的操作都会经过这条重定向，因此本工具用于独立取帧。
系统 `/dev/i2c-*` 节点和启动配置保持原有设置，适配随子进程结束而卸载。

底板舵机 0/1 口使用 A24/A25（I2C0/PWM0/PWM1），FPC2 使用 A8/A9（I2C7）。
物理引脚独立，多媒体初始化与其他外设程序的并发行为仍需单独验证。本工具取得
摄像头、舵机和双 IMU 测试工具的互斥锁，并检查已打开的摄像头/I2C7/SPI 设备。

## 构建和上传

开发机指定 AArch64 编译器和板端匹配的 MSP V3.0.0_20250319114413 SDK 后运行。
默认从 `$HOME/maix/MaixCDK/dl/extracted/maixcam2_msp_srcs/` 查找该 SDK；
其他位置通过 `AX_MSP_DIR` 指定 SDK 根目录。板卡本地构建同样需要对应 SDK，可使用 `CC=gcc`。

```sh
ARM_CC=/path/to/aarch64-none-linux-gnu-gcc bash tools/build_camera_v11.sh
scp -r build_camera_v11 root@192.168.137.217:/root/camera-v11-20261120
```

板端 root 终端执行，`--out` 每次使用新的目录。

```sh
cd /root/camera-v11-20261120
sha256sum -c SHA256SUMS
python3 run_camera_v11.py --out /tmp/camera-v11-run01
```

一次测试固定使用 `640×480 RGB888 @ 30 fps`，预读 15 帧后检查 90 帧。正常耗时数秒，
25 秒未结束会终止采集子进程。Ctrl+C 也会停止采集，随后恢复 A8/A9 的原始 pad 值。
成功时退出码为 0，`result.json` 的 `status` 为 `PASS`，`pins_restored` 为 `true`。

输出包括 `capture.log`、`capture.json`、`result.json` 和 `frame.png`。结果记录尺寸、
格式、有效帧数、接收帧率、64 点 RGB 网格变化、I2C 错误数、复用修复次数和恢复情况。
网格变化用于辅助检查图像内容更新；静止或全黑场景中网格重复仍可能是有效采集。
帧率使用主机单调时钟统计接收时刻，曝光时序和长期丢帧另行测量。

重新加载库后运行普通 `camera.Camera(640, 480, fps=30)` 即可通过 FPC2 取图。
直接调用时应沿用运行入口的独占检查和退出恢复。升级 MaixPy 或更换传感器后重新验收。
[MaixPy 摄像头 API](https://wiki.sipeed.com/maixpy/api/maix/camera.html)

## MaixVision 持续预览

运行包包含 `maixvision_camera_v11.py`，相机以 640×480 RGB888、请求 30 fps 持续读取；
默认仅向 MaixVision 提交 320×240、最多 5 fps、JPEG 质量 60 的预览，持续运行至停止。
每次启动固定使用手动曝光 2500 µs、LCG、模拟/数字/ISP 增益均为 1×，关闭自动曝光。
在 MaixVision 连接板卡后，新建 Python 文件运行以下代码（路径为当前板端安装目录）：

```python
import runpy
runpy.run_path('/root/camera-v11-20261120/maixvision_camera_v11.py', run_name='__main__')
```

启动入口在导入 MaixPy 前以 `LD_PRELOAD` 重新执行自身，保留 MaixVision 设置的环境、
进程 PID 和标准流，加载 FPC2 的 I²C7 适配。运行时独占相机及相关测试锁，
退出时关闭摄像头并恢复 A8/A9；程序不自动读取舵机校准或启动舵机。

预览调用 `display.send_to_maixvision(frame)`，直接向 MaixVision 发送图像。
它无需创建实体 `Display` 对象，适合当前未接屏幕的板卡。
在 MaixVision 图像预览区查看，点击停止结束；图像区域处于暂停状态时点击恢复预览。
实际显示帧率取决于网络、图像压缩和 MaixVision 设置。
[官方图像发送说明](https://wiki.sipeed.com/maixpy/doc/en/vision/display.html)

如果画面落后数秒，先停止程序、断开并重新连接 MaixVision，再启动预览，以清除旧连接的积压。
优先使用 JPEG 预览。源码中的应用层发送限速与缩图降低流量，相机始终连续读取，
没有在发送间隔内暂停采集。SDK WebSocket、服务端和客户端仍可能缓存，程序不保证端到端延迟上限。
可使用 USB 有线网络与 Wi-Fi 作同配置对比，进一步区分链路和客户端显示问题。
[官方 MaixVision 延迟说明](https://wiki.sipeed.com/maixpy/doc/en/faq.html)

需调整画质和帧率时，在上述 `runpy` 调用前设置 `MAIXCAM2_PREVIEW_WIDTH`、
`MAIXCAM2_PREVIEW_HEIGHT`、`MAIXCAM2_PREVIEW_FPS`、`MAIXCAM2_PREVIEW_JPEG_QUALITY` 环境变量。
质量范围 51–100，帧率不超过 30 fps，预览尺寸不超过 640×480；提高参数会增加流量。

### 手动曝光与增益验证（2026-11-28）

`camera_v11_isp.so` 使用匹配的 MSP 头文件编译，通过官方 ISP API 设置手动参数；
LCG 切换所需的成组寄存器操作仍由原厂传感器驱动完成。启动时检查芯片 ID、MSP 版本，
并等待 ISP 状态和传感器寄存器读回一致后开始预览；结束前再检查一次。
该桥接库由 `camera_v11_manual.py` 加载，不修改系统摄像头库。

在 `192.168.137.217` 的 OS04A10 上验证：

| 参数 | 请求值 | 实机读回 |
|---|---|---|
| 曝光 | 2500 µs | SDK 2490 µs；传感器 245 行 |
| 转换增益 | LCG | ISP LCG=1；`0x376c=0x74`，LCG 位为 `0x70` |
| 模拟增益 | 1× | ISP Q10=1024；`0x3508/09=0x01/0x00` |
| 数字增益 | 1× | ISP Q10=1024；`0x350a/b/c=0x01/0x00/0x00` |
| ISP 增益 | 1× | ISP Q10=1024 |
| 自动曝光 | 关闭 | `nEnable=0` |

曝光需要按传感器行时序量化。当前 HTS=732，按 24 MHz XCLK 及 PLL 寄存器推算
SCLK=72 MHz，单行约 10.167 µs；结合原厂 SDR 的 0.3 行偏移，245 行约为 2493.9 µs。
因此 2500 µs 是请求值，不代表硬件能够精确积分 2500 µs。程序允许一行以内的量化误差，
并在 `CAMERA_MANUAL`、`PREVIEW_END` 日志中输出实际值及 `verified` 验证结果。
固定短曝光和 1× 增益时，画面亮度依赖现场照明，不再由自动曝光补偿。

完整预览入口的有界实测通过：连续读取 90 帧、提交 13 次预览，开始和结束时手动参数及
上述传感器寄存器一致，`verified=true`，退出后 A8/A9 恢复。该检查在无 IDE 客户端时
运行，验证采集和参数生效；MaixVision 客户端的实际显示延迟需在连接后另行观察。

## 2026-11-20 实机记录

设备为 `maixcam2-e1fa`，地址 `192.168.137.253`，摄像头为 OS04A10，MaixPy 4.12.5。
客户端日期采用 Asia/Shanghai，帧率按板端单调时钟计算。

| 项目 | 原始适配实测结果 |
|---|---|
| 芯片 ID | `0x530441`，I2C7 地址 `0x36` |
| 图像 | 640×480，RGB888，921600 字节/帧 |
| 有效帧 | 90/90，另预读 15 帧 |
| 接收帧率 | 30.28 fps |
| 网格不同的帧 | 90 |
| I2C 读写错误 | 0 |
| 系统调用核对 | 实际打开 `/dev/i2c-7` |
| 退出恢复 | A8/A9 原值恢复，摄像头设备已释放 |
| 样图 | 已检查，可见桌面场景 |

整理后的运行入口在同一板卡复测通过，90/90 帧有效，约 30.28 fps，I2C 读写错误为 0，
进程内重定向 6 次、补回复用 2 次，退出后 A8/A9 恢复。结构化结果及库/脚本校验值见
[打包后实机验证记录](camera_v1_1_verified_2026-11-20.json)。

原始本地记录位于 `reports/camera_fpc2_2026-11-20/`，板端原始目录为
`/tmp/maixcam2_fpc2_20261120_iefjsvgs`。原始数据、样图和编译产物按仓库忽略规则保存，
本文和 `tools/` 中的源码提供后续复测所需的记录。
