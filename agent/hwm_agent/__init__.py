"""主机监控平台 · Windows 被控端 Agent。

包内模块：
- ``collector``    硬件与进程采集
- ``config``       本地配置读写
- ``client``       注册 / 上报 HTTP 客户端
- ``registration`` 主机登记窗口（tkinter）
- ``tray``         系统托盘与开机自启
- ``app``          进程内的编排层（线程、单实例、生命周期）
"""

from __future__ import annotations

__version__ = "1.0.0"

APP_NAME = "主机监控"
APP_NAME_EN = "Host Monitor Agent"
APP_PUBLISHER = "Host Monitor"

#: 单实例互斥体名称（需求约定，必须为 Global\ 前缀）
MUTEX_NAME = r"Global\HostMonitorAgent"
#: 互斥体不可用时的回退名称（普通用户可能没有 SeCreateGlobalPrivilege）
LOCAL_MUTEX_NAME = r"Local\HostMonitorAgent"
#: 第二个实例用来通知已存在实例的命名管道
PIPE_NAME = r"\\.\pipe\HostMonitorAgent.notify"

LOG_FILE_NAME = "agent.log"
LOG_MAX_BYTES = 1024 * 1024
LOG_BACKUP_COUNT = 3

DEFAULT_SERVER_URL = "http://127.0.0.1:8848"
DEFAULT_REPORT_INTERVAL = 5
