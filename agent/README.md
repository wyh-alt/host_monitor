# 主机监控 · Windows 被控端 Agent

Python 3.10 + tkinter + pystray + psutil + NVML 的轻量被控端：首次运行弹出「主机登记」窗口，
登记成功后驻留系统托盘，按服务端下发的间隔（默认 5 秒）上报硬件与进程快照。

## 目录

```
agent/
  hwm_agent/
    __main__.py      CLI 入口（--tray / --headless / --once / --register / --server / --version）
    app.py           运行时编排：托盘线程、上报线程、UI 队列、单实例、生命周期
    collector.py     采集器（CPU/内存/GPU/磁盘/网络/系统/进程，含降级）
    client.py        HTTP 客户端 + 上报循环（退避、令牌失效、动态间隔）
    registration.py  登记窗口（tkinter，浅色扁平，内联错误提示）
    tray.py          托盘图标与菜单、开机自启
    config.py        配置读写（ProgramData 优先，原子写入，ACL 尽力限制）
    logging_setup.py 日志（1MB × 3 轮转，UTF-8，中文）
    winutil.py       DPI、命名互斥体、命名管道通知、注册表自启
    icon.py          Pillow 运行时绘制图标
  assets/hwm.ico     构建时生成，供 exe 与安装包使用
  hwm-agent.spec     PyInstaller 配置（--onefile --windowed）
  build_agent.ps1    构建 exe
  make_icon.py       生成 ico
  run_agent.py       打包入口（也可直接 python run_agent.py --tray）
```

## 自检

```powershell
cd agent
python -m hwm_agent --headless --once     # 打印一次完整 JSON 后退出
python -m hwm_agent --headless            # 持续采集（已登记时同时上报）
python -m hwm_agent --version
```

## 构建

```powershell
pwsh -File agent\build_agent.ps1 -Clean            # -> agent\dist\hwm-agent.exe
pwsh -File installer\build_agent.ps1               # -> installer\Output\HostMonitor-Agent-Setup-1.0.0.exe
```

安装包基于 Inno Setup 6（默认 `C:\Program Files (x86)\Inno Setup 6\ISCC.exe`），
简体中文语言文件位于 `agent/installer/ChineseSimplified.isl`。

## 静默部署

```powershell
HostMonitor-Agent-Setup-1.0.0.exe /SILENT /SERVER=http://192.168.1.10:8848 /KEY=abcd1234
```

`/SERVER`、`/KEY` 会写入 `HKLM\Software\HostMonitor`（`ServerUrl` / `EnrollmentKey`），
Agent 首次运行读取并预填登记窗口；安装任务默认勾选「开机自动启动」。

## 运行时文件

| 内容 | 路径 |
|------|------|
| 配置（含 agent_token） | `%ProgramData%\HostMonitor\agent.json`（不可写时回退 `%LOCALAPPDATA%\HostMonitor\`） |
| 日志 | `%ProgramData%\HostMonitor\logs\agent.log` |
| 开机自启 | `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` 值 `HostMonitorAgent` |
| 安装引导参数 | `HKLM\Software\HostMonitor`（ServerUrl / EnrollmentKey） |

## 已知限制

- Windows 无原生 CPU 温度来源（需 LibreHardwareMonitor 等驱动级工具），`cpu.temp_c` 固定为 `null`。
- GTX 1050 Ti 等无功耗传感器的显卡，NVML 返回 `NotSupported`，`power_w` 为 `null`。
- 非 NVIDIA 显卡（Intel 核显等）只提供名称/显存/驱动版本，`util` 为 `null`；服务端在做
  「空闲 GPU」调度时应以 `vendor == "nvidia"` 或 `util != null` 过滤。
- WDDM 下 NVML 通常不给显卡进程的显存占用，`gpu_processes[].mem` 可能为 `null`。
- 单实例互斥体仅覆盖托盘模式；`--headless` 用于诊断，不做互斥。
- 安装包静默部署只做参数预填，首次登记仍需在桌面上确认（如需全自动，可后续增加无人值守登记参数）。
