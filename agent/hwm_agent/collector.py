"""硬件与进程采集器。

产出结构与 ``docs/API.md`` 第 1.2 节的 ``metrics`` / ``processes`` / ``gpu_processes`` 对齐：

- CPU：总占用、每核占用、频率、温度（Windows 无原生温度来源时置 ``null``）
- 内存 / 交换分区
- GPU：NVML 枚举全部 NVIDIA 卡（利用率、显存、温度、功耗、风扇、编解码、驱动版本），
  非 NVIDIA 显卡（如 Intel 核显）通过一次 PowerShell ``Win32_VideoController`` 补名称与显存
- 磁盘：分区用量 + system-wide 读写速率
- 网络：总收发 + 每网卡速率与 IPv4
- 系统：uptime、进程数、线程数、启动时间、Top 进程
- 进程：按 CPU 降序 Top 40（持久 Process 对象 + cpu_percent(None) 预热）

降级原则：任何一个模块抛异常都只影响该模块，字段置 ``null`` / ``[]`` 并记录 warning，
绝不让整次上报失败。
"""

from __future__ import annotations

import ctypes
import json
import logging
import locale
import os
import platform
import re
import socket
import subprocess
import threading
import time
from typing import Any, Callable, Iterable, TypeVar

import psutil

try:  # NVML 为可选依赖：无 NVIDIA 卡 / 未安装驱动时不应崩溃
    import pynvml
except ImportError:  # pragma: no cover
    pynvml = None  # type: ignore[assignment]

from . import DEFAULT_REPORT_INTERVAL  # noqa: F401  （保持包常量可被引用）

_log = logging.getLogger(__name__)

CREATE_NO_WINDOW = 0x08000000
T = TypeVar("T")

#: 视为"内存盘/虚拟盘"的文件系统，不纳入磁盘统计
_SKIP_FSTYPES = {"", "tmpfs", "devtmpfs", "ramfs", "overlay", "squashfs", "iso9660", "udf", "none"}
#: 视为虚拟/远程显卡、不纳入 GPU 列表的名称片段
_SKIP_GPU_NAME_PARTS = ("basic display", "remote display", "virtual display", "indirect display")


# --------------------------------------------------------------------------- #
# 小工具
# --------------------------------------------------------------------------- #
def _round(value: float | int | None, digits: int = 1) -> float | None:
    if value is None:
        return None
    try:
        return round(float(value), digits)
    except (TypeError, ValueError):
        return None


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _decode_text(raw: bytes) -> str:
    """PowerShell 输出解码：优先 UTF-8，其次 GBK，最后系统首选编码。"""
    for encoding in ("utf-8-sig", "utf-8", "gbk", locale.getpreferredencoding(False) or "gbk"):
        try:
            return raw.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", errors="replace")


def _run_powershell(script: str, timeout: float = 12.0) -> Any:
    """执行一段 PowerShell 并返回解析后的 JSON；失败返回 None（不抛异常）。"""
    if os.name != "nt":
        return None

    for executable in ("powershell", "pwsh"):
        command = [executable, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script]
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                timeout=timeout,
                creationflags=CREATE_NO_WINDOW,
            )
        except FileNotFoundError:
            continue
        except (OSError, subprocess.SubprocessError) as exc:
            _log.debug("PowerShell 调用失败：%s", exc)
            return None
        if completed.returncode != 0 or not completed.stdout.strip():
            return None
        text = _decode_text(completed.stdout).strip()
        if not text:
            return None
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            _log.debug("PowerShell 输出不是合法 JSON：%s", text[:200])
            return None
    return None


def _is_loopback_name(name: str) -> bool:
    lowered = name.lower()
    return "loopback" in lowered or lowered in {"lo", "lo0"}


# --------------------------------------------------------------------------- #
# 线程总数：psutil 的 num_threads() 在 Windows 上逐个进程枚举线程（约 7ms/进程，
# 400 个进程就是 3 秒），因此改用一次 NtQuerySystemInformation 系统调用。
# --------------------------------------------------------------------------- #
class _UnicodeString(ctypes.Structure):
    _fields_ = [
        ("Length", ctypes.c_ushort),
        ("MaximumLength", ctypes.c_ushort),
        ("Buffer", ctypes.c_void_p),
    ]


class _SystemProcessInformation(ctypes.Structure):
    """SYSTEM_PROCESS_INFORMATION 的前半部分（只取线程数与 PID 所需字段）。"""

    _fields_ = [
        ("NextEntryOffset", ctypes.c_ulong),
        ("NumberOfThreads", ctypes.c_ulong),
        ("WorkingSetPrivateSize", ctypes.c_longlong),
        ("HardFaultCount", ctypes.c_ulong),
        ("NumberOfThreadsHighWatermark", ctypes.c_ulong),
        ("CycleTime", ctypes.c_ulonglong),
        ("CreateTime", ctypes.c_longlong),
        ("UserTime", ctypes.c_longlong),
        ("KernelTime", ctypes.c_longlong),
        ("ImageName", _UnicodeString),
        ("BasePriority", ctypes.c_long),
        ("UniqueProcessId", ctypes.c_void_p),
    ]


_thread_buffer: ctypes.Array[ctypes.c_char] | None = None


def _system_thread_counts() -> dict[int, int] | None:
    """返回 pid -> 线程数；非 Windows 或调用失败返回 None。"""
    global _thread_buffer

    if os.name != "nt":
        return None

    try:
        ntdll = ctypes.WinDLL("ntdll")
    except OSError:
        return None

    ntdll.NtQuerySystemInformation.restype = ctypes.c_long
    ntdll.NtQuerySystemInformation.argtypes = [
        ctypes.c_int,
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.POINTER(ctypes.c_ulong),
    ]

    size = 4 * 1024 * 1024
    buffer = _thread_buffer
    if buffer is None or len(buffer) < size:
        buffer = ctypes.create_string_buffer(size)
        _thread_buffer = buffer

    SystemProcessInformation = 5
    returned = ctypes.c_ulong(0)
    status = ntdll.NtQuerySystemInformation(
        SystemProcessInformation,
        ctypes.cast(buffer, ctypes.c_void_p),
        size,
        ctypes.byref(returned),
    )
    # STATUS_INFO_LENGTH_MISMATCH：缓冲区不够，按返回长度重试一次
    if status == 0xC0000004:
        size = int(returned.value) + 64 * 1024
        buffer = ctypes.create_string_buffer(size)
        _thread_buffer = buffer
        status = ntdll.NtQuerySystemInformation(
            SystemProcessInformation,
            ctypes.cast(buffer, ctypes.c_void_p),
            size,
            ctypes.byref(returned),
        )
    if status != 0:
        return None

    counts: dict[int, int] = {}
    offset = 0
    header_size = ctypes.sizeof(_SystemProcessInformation)
    while True:
        entry = ctypes.cast(
            ctypes.byref(buffer, offset),
            ctypes.POINTER(_SystemProcessInformation),
        ).contents
        pid = int(entry.UniqueProcessId or 0)
        if pid > 0:
            counts[pid] = int(entry.NumberOfThreads)
        step = int(entry.NextEntryOffset)
        if step == 0:
            break
        offset += step
        if offset + header_size > size:
            break

    return counts


def _first_ipv4(addrs: Iterable[Any]) -> str | None:
    fallback = None
    for addr in addrs:
        if getattr(addr, "family", None) != socket.AF_INET:
            continue
        ip = (getattr(addr, "address", "") or "").strip()
        if not ip or ip.startswith("127."):
            continue
        if ip.startswith("169.254."):
            fallback = fallback or ip
            continue
        return ip
    return fallback


# --------------------------------------------------------------------------- #
# 采集器
# --------------------------------------------------------------------------- #
class Collector:
    """有状态的采集器：持有进程对象、上一次的 IO 计数，用于计算速率与增量。"""

    VIDEO_CACHE_TTL = 600.0
    DISK_MAP_CACHE_TTL = 900.0

    def __init__(self, process_limit: int = 40, logger: logging.Logger | None = None) -> None:
        self.log = logger or _log
        self.process_limit = process_limit

        self._proc_cache: dict[int, psutil.Process] = {}
        self._prev_net: dict[str, tuple[float, int, int]] = {}
        self._prev_disk: dict[str, tuple[float, int, int]] = {}
        self._prev_total_io: tuple[int, int] | None = None
        self._prev_ts: float | None = None

        self._video_cache: list[dict[str, Any]] | None = None
        self._video_ts = 0.0
        self._disk_map: dict[str, str] | None = None
        self._disk_map_ts = 0.0

        self._nvml_ready = False
        self._nvml_failed = False
        self._driver_version: str | None = None
        self._closed = False
        self._thread_fallback_warned = False

        self._cpu_model_cache: str | None = None
        self._os_cache: tuple[str, str] | None = None
        # psutil 的 cpu_percent 基线按线程保存（_last_cpu_times[tid]），
        # 记录已经建立过基线的线程，避免新线程首帧拿到全 0。
        self._cpu_threads: set[int] = set()

        self._prime()

    # ------------------------------------------------------------------ #
    # 预热：psutil 的 cpu_percent(None) / 进程 CPU 需要两次采样才有意义
    # ------------------------------------------------------------------ #
    def _prime(self) -> None:
        try:
            # 只预热 percpu 这一路采样：总量由 per_core 求均值得到，
            # 避免两次 cpu_percent(interval=None) 造成采样窗口错位。
            psutil.cpu_percent(interval=None, percpu=True)
            self._cpu_threads.add(threading.get_ident())
        except (OSError, psutil.Error) as exc:  # pragma: no cover
            self.log.debug("CPU 预热失败：%s", exc)

        now = time.time()
        try:
            totals = psutil.disk_io_counters()
            if totals is not None:
                self._prev_total_io = (int(totals.read_bytes), int(totals.write_bytes))
        except (OSError, psutil.Error):
            self._prev_total_io = None
        self._prev_ts = now
        self._prev_net = self._snapshot_net(now)
        self._prev_disk = self._snapshot_disk(now)
        self._prime_processes()

    def _prime_processes(self) -> None:
        try:
            pids = psutil.pids()
        except (OSError, psutil.Error):
            return
        for pid in pids:
            if pid <= 0:
                continue
            try:
                proc = psutil.Process(pid)
                proc.cpu_percent(interval=None)
                self._proc_cache[pid] = proc
            except (psutil.Error, OSError, ValueError):
                continue

    def _snapshot_net(self, now: float) -> dict[str, tuple[float, int, int]]:
        result: dict[str, tuple[float, int, int]] = {}
        try:
            counters = psutil.net_io_counters(pernic=True, nowrap=True) or {}
        except (OSError, psutil.Error):
            return result
        for name, counter in counters.items():
            result[name] = (now, int(counter.bytes_recv), int(counter.bytes_sent))
        return result

    def _snapshot_disk(self, now: float) -> dict[str, tuple[float, int, int]]:
        result: dict[str, tuple[float, int, int]] = {}
        try:
            counters = psutil.disk_io_counters(perdisk=True, nowrap=True) or {}
        except (OSError, psutil.Error):
            return result
        for name, counter in counters.items():
            result[name] = (now, int(counter.read_bytes), int(counter.write_bytes))
        return result

    # ------------------------------------------------------------------ #
    # 通用
    # ------------------------------------------------------------------ #
    @staticmethod
    def _rate(current: int | None, previous: int | None, dt: float) -> float | None:
        if current is None or previous is None or dt <= 0:
            return None
        # 计数器回绕 / 重置时可能出现负值，按 0 处理
        return round(max(0.0, (float(current) - float(previous)) / dt), 1)

    def _safe(self, label: str, func: Callable[[], T], default: T) -> T:
        try:
            return func()
        except Exception as exc:  # noqa: BLE001 - 采集必须绝不外抛
            self.log.warning("采集 %s 失败，字段降级：%s", label, exc)
            return default

    # ------------------------------------------------------------------ #
    # CPU / 内存
    # ------------------------------------------------------------------ #
    def _collect_cpu(self) -> dict[str, Any]:
        # 关键：只调用一次 percpu 采样。连续调用两次 cpu_percent(interval=None)
        # 会让第二次只覆盖毫秒级窗口，per_core 出现大量 0 与尖峰交替。
        tid = threading.get_ident()
        if tid not in self._cpu_threads:
            # 新线程没有基线：用一次 0.2 秒的阻塞采样拿到有效首帧
            self._cpu_threads.add(tid)
            per_core = psutil.cpu_percent(interval=0.2, percpu=True)
        else:
            per_core = psutil.cpu_percent(interval=None, percpu=True)
        total = _round(sum(per_core) / len(per_core), 1) if per_core else 0.0
        return {
            "percent": total,
            "per_core": [_round(core, 1) for core in per_core],
            "freq_mhz": self._cpu_freq(),
            "temp_c": self._cpu_temp(),
        }

    def _cpu_freq(self) -> int | None:
        try:
            freq = psutil.cpu_freq()
            if freq and freq.current and freq.current > 0:
                return int(round(freq.current))
        except (AttributeError, NotImplementedError, OSError, psutil.Error):
            pass

        # Windows 回退：注册表中的标称主频
        if os.name == "nt":
            try:
                import winreg

                with winreg.OpenKey(
                    winreg.HKEY_LOCAL_MACHINE,
                    r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
                ) as key:
                    value, _ = winreg.QueryValueEx(key, "~MHz")
                    if value:
                        return int(value)
            except OSError:
                pass
        return None

    def _cpu_temp(self) -> float | None:
        """Windows 无原生温度接口（需 LHM/驱动），按契约置 null；Linux 用 psutil。"""
        try:
            sensors = psutil.sensors_temperatures()  # type: ignore[attr-defined]
        except (AttributeError, NotImplementedError, OSError):
            return None
        if not sensors:
            return None

        preferred = ("coretemp", "k10temp", "zenpower", "cpu_thermal", "acpitz", "cpu-thermal")
        groups: list[list[Any]] = []
        for name in preferred:
            if name in sensors and sensors[name]:
                groups.append(list(sensors[name]))
        if not groups:
            groups = [list(values) for values in sensors.values() if values]
        if not groups:
            return None

        readings = [entry for group in groups for entry in group if getattr(entry, "current", None) is not None]
        if not readings:
            return None
        return _round(max(float(entry.current) for entry in readings), 1)

    def _collect_memory(self) -> dict[str, Any]:
        vm = psutil.virtual_memory()
        try:
            swap = psutil.swap_memory()
            swap_total, swap_used = int(swap.total), int(swap.used)
        except (OSError, psutil.Error):
            swap_total = swap_used = 0
        return {
            "total": int(vm.total),
            "used": int(vm.used),
            "available": int(vm.available),
            "percent": _round(vm.percent, 1),
            "swap_total": swap_total,
            "swap_used": swap_used,
        }

    # ------------------------------------------------------------------ #
    # GPU
    # ------------------------------------------------------------------ #
    def _init_nvml(self) -> bool:
        if self._nvml_ready:
            return True
        if self._nvml_failed or pynvml is None:
            return False
        try:
            pynvml.nvmlInit()
            self._nvml_ready = True
            try:
                self._driver_version = str(pynvml.nvmlSystemGetDriverVersion())
            except Exception:  # noqa: BLE001
                self._driver_version = None
            return True
        except Exception as exc:  # noqa: BLE001 - 无 NVIDIA 驱动属正常情况
            self._nvml_failed = True
            self.log.info("NVML 不可用（无 NVIDIA 显卡或驱动未就绪）：%s", exc)
            return False

    def _collect_gpus(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        gpus: list[dict[str, Any]] = []
        gpu_processes: list[dict[str, Any]] = []

        if self._init_nvml():
            assert pynvml is not None
            try:
                count = int(pynvml.nvmlDeviceGetCount())
            except Exception as exc:  # noqa: BLE001
                self.log.warning("NVML 枚举显卡数量失败：%s", exc)
                count = 0
            for index in range(count):
                try:
                    handle = pynvml.nvmlDeviceGetHandleByIndex(index)
                except Exception as exc:  # noqa: BLE001
                    self.log.warning("NVML 打开 GPU%d 失败：%s", index, exc)
                    continue
                gpus.append(self._nvidia_gpu_entry(index, handle))
                gpu_processes.extend(self._nvidia_gpu_processes(index, handle))

        gpus.extend(self._non_nvidia_gpus(start_index=len(gpus)))
        return gpus, gpu_processes

    def _nvidia_gpu_entry(self, index: int, handle: Any) -> dict[str, Any]:
        assert pynvml is not None

        name = f"NVIDIA GPU {index}"
        try:
            raw_name = pynvml.nvmlDeviceGetName(handle)
            name = raw_name.decode("utf-8", errors="replace") if isinstance(raw_name, bytes) else str(raw_name)
        except Exception:  # noqa: BLE001
            pass

        util = mem_percent = None
        try:
            rates = pynvml.nvmlDeviceGetUtilizationRates(handle)
            util = int(rates.gpu)
            mem_percent = _round(rates.memory, 1)
        except Exception:  # noqa: BLE001
            pass

        mem_used = mem_total = None
        try:
            info = pynvml.nvmlDeviceGetMemoryInfo(handle)
            mem_used, mem_total = int(info.used), int(info.total)
            if mem_total > 0:
                mem_percent = _round(mem_used * 100.0 / mem_total, 1)
        except Exception:  # noqa: BLE001
            pass

        temp = self._nvml_value(lambda: int(pynvml.nvmlDeviceGetTemperature(handle, pynvml.NVML_TEMPERATURE_GPU)))
        power = self._nvml_value(lambda: _round(pynvml.nvmlDeviceGetPowerUsage(handle) / 1000.0, 1))
        fan = self._nvml_value(lambda: int(pynvml.nvmlDeviceGetFanSpeed(handle)))
        encoder = self._nvml_value(lambda: int(pynvml.nvmlDeviceGetEncoderUtilization(handle)[0]))
        decoder = self._nvml_value(lambda: int(pynvml.nvmlDeviceGetDecoderUtilization(handle)[0]))

        return {
            "index": index,
            "name": name,
            "vendor": "nvidia",
            "util": util,
            "mem_used": mem_used,
            "mem_total": mem_total,
            "mem_percent": mem_percent,
            "temp": temp,
            "power_w": power,
            "fan_percent": fan,
            "encoder": encoder,
            "decoder": decoder,
            "driver_version": self._driver_version,
        }

    @staticmethod
    def _nvml_value(getter: Callable[[], Any]) -> Any:
        try:
            return getter()
        except Exception:  # noqa: BLE001 - 不同型号支持度不同
            return None

    def _nvidia_gpu_processes(self, index: int, handle: Any) -> list[dict[str, Any]]:
        assert pynvml is not None
        merged: dict[int, int | None] = {}

        for getter in (
            pynvml.nvmlDeviceGetComputeRunningProcesses,
            pynvml.nvmlDeviceGetGraphicsRunningProcesses,
        ):
            try:
                entries = getter(handle)
            except Exception:  # noqa: BLE001
                continue
            for entry in entries or []:
                pid = int(getattr(entry, "pid", 0) or 0)
                if pid <= 0:
                    continue
                mem = getattr(entry, "usedGpuMemory", None)
                try:
                    mem = int(mem) if mem is not None else None
                except (TypeError, ValueError):
                    mem = None
                # 部分驱动用 -1 / 0xFFFFFFFF 表示"不可用"
                if mem is not None and (mem < 0 or mem >= 0xFFFFFFFF):
                    mem = None
                if pid in merged and merged[pid] is not None:
                    continue
                merged[pid] = mem

        result: list[dict[str, Any]] = []
        for pid, mem in merged.items():
            result.append(
                {
                    "pid": pid,
                    "name": self._process_name(pid),
                    "gpu_index": index,
                    "mem": mem,
                }
            )
        return result

    def _process_name(self, pid: int) -> str:
        try:
            proc = self._proc_cache.get(pid) or psutil.Process(pid)
            return proc.name()
        except (psutil.Error, OSError, ValueError):
            return ""

    def _non_nvidia_gpus(self, start_index: int) -> list[dict[str, Any]]:
        """非 NVIDIA 显卡（核显/AMD）：只给出名称、显存与驱动版本，利用率置 null。"""
        if os.name != "nt":
            return []

        result: list[dict[str, Any]] = []
        for item in self._video_controllers():
            name = str(item.get("Name") or "").strip()
            if not name:
                continue
            lowered = name.lower()
            if "nvidia" in lowered:
                continue
            if any(part in lowered for part in _SKIP_GPU_NAME_PARTS):
                continue

            # 虚拟显示器 / 串流虚拟显卡（MuMu、向日葵等）注册在 ROOT\DISPLAY 下，
            # 不是真实硬件，不能计入 GPU 台账。
            pnp = str(item.get("PNPDeviceID") or "").upper()
            if pnp.startswith("ROOT\\") or pnp.startswith("SWD\\"):
                continue

            if "intel" in lowered:
                vendor = "intel"
            elif "amd" in lowered or "radeon" in lowered:
                vendor = "amd"
            else:
                vendor = "other"

            try:
                adapter_ram = int(item.get("AdapterRAM") or 0) or None
            except (TypeError, ValueError):
                adapter_ram = None

            result.append(
                {
                    "index": start_index + len(result),
                    "name": name,
                    "vendor": vendor,
                    "util": None,
                    "mem_used": None,
                    "mem_total": adapter_ram,
                    "mem_percent": None,
                    "temp": None,
                    "power_w": None,
                    "fan_percent": None,
                    "encoder": None,
                    "decoder": None,
                    "driver_version": item.get("DriverVersion"),
                }
            )
        return result

    def _video_controllers(self) -> list[dict[str, Any]]:
        now = time.time()
        if self._video_cache is not None and (now - self._video_ts) < self.VIDEO_CACHE_TTL:
            return self._video_cache

        script = (
            "Get-CimInstance Win32_VideoController | "
            "Select-Object Name,AdapterRAM,DriverVersion,PNPDeviceID | ConvertTo-Json -Compress"
        )
        data = _run_powershell(script, timeout=12.0)
        controllers = [item for item in _as_list(data) if isinstance(item, dict)]
        self._video_cache = controllers
        self._video_ts = now
        if controllers:
            self.log.debug("检测到 %d 个视频控制器", len(controllers))
        return controllers

    # ------------------------------------------------------------------ #
    # 磁盘
    # ------------------------------------------------------------------ #
    def _collect_disk_io(self, now: float) -> dict[str, float]:
        result = {"read_bps": 0.0, "write_bps": 0.0}
        try:
            totals = psutil.disk_io_counters()
        except (OSError, psutil.Error):
            return result
        if totals is None:
            return result

        if self._prev_total_io is not None and self._prev_ts is not None:
            dt = now - self._prev_ts
            read = self._rate(int(totals.read_bytes), self._prev_total_io[0], dt)
            write = self._rate(int(totals.write_bytes), self._prev_total_io[1], dt)
            result["read_bps"] = read if read is not None else 0.0
            result["write_bps"] = write if write is not None else 0.0

        self._prev_total_io = (int(totals.read_bytes), int(totals.write_bytes))
        self._prev_ts = now
        return result

    def _collect_disks(self, now: float) -> list[dict[str, Any]]:
        disks: list[dict[str, Any]] = []
        try:
            partitions = psutil.disk_partitions(all=False)
        except (OSError, psutil.Error) as exc:
            self.log.warning("枚举磁盘分区失败：%s", exc)
            return disks

        try:
            per_disk = psutil.disk_io_counters(perdisk=True, nowrap=True) or {}
        except (OSError, psutil.Error):
            per_disk = {}
        current: dict[str, tuple[float, int, int]] = {}

        for part in partitions:
            opts = (part.opts or "").lower()
            fstype = (part.fstype or "").lower()
            if "cdrom" in opts or fstype in _SKIP_FSTYPES:
                continue
            try:
                usage = psutil.disk_usage(part.mountpoint)
            except (PermissionError, OSError):
                continue
            if usage.total <= 0:
                continue

            read_bps = write_bps = None
            key = self._perdisk_key(part.device)
            if key and key in per_disk:
                counter = per_disk[key]
                previous = self._prev_disk.get(key)
                if previous is not None:
                    dt = now - previous[0]
                    read_bps = self._rate(int(counter.read_bytes), previous[1], dt)
                    write_bps = self._rate(int(counter.write_bytes), previous[2], dt)
                current[key] = (now, int(counter.read_bytes), int(counter.write_bytes))

            disks.append(
                {
                    "device": self._normalize_device(part.device),
                    "mountpoint": part.mountpoint,
                    "fstype": part.fstype or "",
                    "total": int(usage.total),
                    "used": int(usage.used),
                    "percent": _round(usage.percent, 1),
                    "read_bps": read_bps,
                    "write_bps": write_bps,
                }
            )

        if current:
            self._prev_disk = current
        return disks

    def _perdisk_key(self, device: str) -> str | None:
        """把分区设备名映射到 psutil perdisk 的键（Windows: C:\\ → PhysicalDrive0）。"""
        if not device:
            return None
        if os.name == "nt":
            return self._partition_disk_map().get(self._normalize_device(device).upper())
        base = os.path.basename(device)
        return re.sub(r"\d+$", "", base) or None

    @staticmethod
    def _normalize_device(device: str) -> str:
        """Windows 的 psutil 返回 ``C:\\``，上报体里统一成 ``C:``。"""
        if os.name == "nt" and len(device) >= 2 and device[1] == ":":
            return device[:2]
        return device

    def _partition_disk_map(self) -> dict[str, str]:
        """一次性（带缓存）查询盘符到物理磁盘编号的映射，用于按磁盘统计读写速率。"""
        now = time.time()
        if self._disk_map is not None and (now - self._disk_map_ts) < self.DISK_MAP_CACHE_TTL:
            return self._disk_map

        mapping: dict[str, str] = {}
        script = (
            "Get-Partition | Where-Object { $_.DriveLetter } | "
            "Select-Object DriveLetter,DiskNumber | ConvertTo-Json -Compress"
        )
        data = _run_powershell(script, timeout=12.0)
        for row in _as_list(data):
            if not isinstance(row, dict):
                continue
            letter = str(row.get("DriveLetter") or "").strip().upper()
            number = row.get("DiskNumber")
            if letter and number is not None:
                mapping[f"{letter}:"] = f"PhysicalDrive{number}"

        self._disk_map = mapping
        self._disk_map_ts = now
        return mapping

    # ------------------------------------------------------------------ #
    # 网络
    # ------------------------------------------------------------------ #
    def _collect_network(self, now: float) -> dict[str, Any]:
        interfaces: list[dict[str, Any]] = []
        total_rx = 0.0
        total_tx = 0.0

        try:
            counters = psutil.net_io_counters(pernic=True, nowrap=True) or {}
        except (OSError, psutil.Error) as exc:
            self.log.warning("读取网络计数失败：%s", exc)
            counters = {}
        try:
            addresses = psutil.net_if_addrs()
        except (OSError, psutil.Error):
            addresses = {}

        current: dict[str, tuple[float, int, int]] = {}
        for name, counter in counters.items():
            if _is_loopback_name(name):
                continue
            previous = self._prev_net.get(name)
            if previous is not None:
                dt = now - previous[0]
                rx = self._rate(int(counter.bytes_recv), previous[1], dt) or 0.0
                tx = self._rate(int(counter.bytes_sent), previous[2], dt) or 0.0
            else:
                rx = tx = 0.0

            current[name] = (now, int(counter.bytes_recv), int(counter.bytes_sent))
            total_rx += rx
            total_tx += tx
            interfaces.append(
                {
                    "name": name,
                    "rx_bps": rx,
                    "tx_bps": tx,
                    "ip": _first_ipv4(addresses.get(name, ())),
                }
            )

        self._prev_net = current
        interfaces.sort(key=lambda item: item["rx_bps"] + item["tx_bps"], reverse=True)
        return {
            "rx_bps": round(total_rx, 1),
            "tx_bps": round(total_tx, 1),
            "interfaces": interfaces,
        }

    # ------------------------------------------------------------------ #
    # 进程 / 系统
    # ------------------------------------------------------------------ #
    def _collect_processes(self) -> tuple[list[dict[str, Any]], int, int]:
        """返回 (Top N 进程, 线程总数, 进程总数)。"""
        processes: list[dict[str, Any]] = []
        thread_total = 0
        alive: set[int] = set()

        thread_counts = _system_thread_counts()
        if thread_counts is None and not self._thread_fallback_warned:
            self._thread_fallback_warned = True
            self.log.warning("无法批量获取线程数，回退到逐进程查询（较慢）")

        try:
            pids = psutil.pids()
        except (OSError, psutil.Error) as exc:
            self.log.warning("枚举进程失败：%s", exc)
            return [], 0, 0

        for pid in pids:
            if pid <= 0:
                continue
            proc = self._proc_cache.get(pid)
            if proc is None:
                try:
                    proc = psutil.Process(pid)
                except (psutil.Error, OSError, ValueError):
                    continue
                self._proc_cache[pid] = proc
                try:
                    proc.cpu_percent(interval=None)
                except (psutil.Error, OSError):
                    pass

            try:
                cpu = proc.cpu_percent(interval=None)
                with proc.oneshot():
                    name = proc.name()
                    mem = int(proc.memory_info().rss)
                    if thread_counts is not None:
                        threads = int(thread_counts.get(pid, 0))
                    else:
                        try:
                            threads = int(proc.num_threads())
                        except (psutil.AccessDenied, psutil.NoSuchProcess, OSError):
                            threads = 0
                    try:
                        user = proc.username()
                    except (psutil.AccessDenied, psutil.NoSuchProcess, OSError):
                        user = None
                    try:
                        exe = proc.exe()
                    except (psutil.AccessDenied, psutil.NoSuchProcess, OSError):
                        exe = None
            except (psutil.AccessDenied, psutil.NoSuchProcess, psutil.ZombieProcess, OSError, ValueError):
                # 进程在采集过程中退出或权限不足：直接跳过，不留脏数据
                self._proc_cache.pop(pid, None)
                continue

            alive.add(pid)
            thread_total += threads
            processes.append(
                {
                    "pid": pid,
                    "name": name or "",
                    "cpu": _round(max(0.0, cpu or 0.0), 1),
                    "mem": mem,
                    "user": user,
                    "exe": exe,
                }
            )

        # 清理已退出进程的句柄，避免长期运行内存缓慢增长
        for pid in list(self._proc_cache.keys()):
            if pid not in alive:
                self._proc_cache.pop(pid, None)

        processes.sort(key=lambda item: (item["cpu"], item["mem"]), reverse=True)
        return processes[: self.process_limit], thread_total, len(alive)

    def _collect_system(
        self,
        processes: list[dict[str, Any]],
        thread_total: int,
        process_count: int,
    ) -> dict[str, Any]:
        try:
            boot_time = float(psutil.boot_time())
        except (OSError, psutil.Error):
            boot_time = 0.0

        top_cpu = processes[0]["name"] if processes else ""
        top_mem = max(processes, key=lambda item: item["mem"])["name"] if processes else ""
        uptime = int(max(0, time.time() - boot_time)) if boot_time else 0

        return {
            "uptime": uptime,
            "process_count": process_count,
            "thread_count": thread_total,
            "boot_time": int(boot_time),
            "top_cpu_process": top_cpu,
            "top_mem_process": top_mem,
        }

    # ------------------------------------------------------------------ #
    # 对外接口
    # ------------------------------------------------------------------ #
    def collect(self, with_processes: bool = True) -> dict[str, Any]:
        """采集一次完整快照，返回可直接并入上报体的 dict。"""
        now = time.time()

        metrics: dict[str, Any] = {}
        metrics["cpu"] = self._safe(
            "CPU",
            self._collect_cpu,
            {"percent": 0.0, "per_core": [], "freq_mhz": None, "temp_c": None},
        )
        metrics["memory"] = self._safe(
            "内存",
            self._collect_memory,
            {"total": 0, "used": 0, "available": 0, "percent": 0.0, "swap_total": 0, "swap_used": 0},
        )

        gpus, gpu_processes = self._safe("GPU", self._collect_gpus, ([], []))
        metrics["gpus"] = gpus
        metrics["disk_io"] = self._safe("磁盘 IO", lambda: self._collect_disk_io(now), {"read_bps": 0.0, "write_bps": 0.0})
        metrics["disks"] = self._safe("磁盘", lambda: self._collect_disks(now), [])
        metrics["network"] = self._safe(
            "网络",
            lambda: self._collect_network(now),
            {"rx_bps": 0.0, "tx_bps": 0.0, "interfaces": []},
        )

        if with_processes:
            processes, thread_total, process_count = self._safe(
                "进程", self._collect_processes, ([], 0, 0)
            )
        else:
            processes, thread_total = [], 0
            try:
                process_count = len(psutil.pids())
            except (OSError, psutil.Error):
                process_count = 0

        metrics["system"] = self._safe(
            "系统",
            lambda: self._collect_system(processes, thread_total, process_count),
            {
                "uptime": 0,
                "process_count": process_count,
                "thread_count": thread_total,
                "boot_time": 0,
                "top_cpu_process": "",
                "top_mem_process": "",
            },
        )

        return {
            "metrics": metrics,
            "processes": processes if with_processes else [],
            "gpu_processes": gpu_processes if with_processes else [],
        }

    # ------------------------------------------------------------------ #
    # 静态信息（注册时上报）
    # ------------------------------------------------------------------ #
    @property
    def cpu_model(self) -> str:
        if self._cpu_model_cache:
            return self._cpu_model_cache
        model = ""
        if os.name == "nt":
            try:
                import winreg

                with winreg.OpenKey(
                    winreg.HKEY_LOCAL_MACHINE,
                    r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
                ) as key:
                    model = str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
            except OSError:
                model = ""
        if not model:
            model = platform.processor() or platform.machine() or "未知 CPU"
        self._cpu_model_cache = model
        return model

    def os_info(self) -> tuple[str, str]:
        """返回 (系统名称, 系统版本号)。Windows 会按 build 号纠正为 Windows 11。"""
        if self._os_cache is not None:
            return self._os_cache

        name = ""
        version = platform.version()
        if os.name == "nt":
            try:
                import winreg

                with winreg.OpenKey(
                    winreg.HKEY_LOCAL_MACHINE,
                    r"SOFTWARE\Microsoft\Windows NT\CurrentVersion",
                ) as key:
                    product = str(winreg.QueryValueEx(key, "ProductName")[0])
                    try:
                        build = int(winreg.QueryValueEx(key, "CurrentBuild")[0])
                    except (OSError, TypeError, ValueError):
                        build = 0
                    # Windows 11 的 ProductName 仍写作 Windows 10，按 build 号纠正
                    if build >= 22000:
                        product = product.replace("Windows 10", "Windows 11")
                    name = product
            except OSError:
                name = ""

        if not name:
            name = f"{platform.system()} {platform.release()}".strip()
        self._os_cache = (name, version)
        return self._os_cache

    def primary_ip(self) -> str | None:
        """优先取默认路由出口地址（UDP connect 不发包），失败再遍历网卡。"""
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
        except OSError:
            pass
        finally:
            sock.close()

        try:
            for name, addrs in psutil.net_if_addrs().items():
                if _is_loopback_name(name):
                    continue
                ip = _first_ipv4(addrs)
                if ip:
                    return ip
        except (OSError, psutil.Error):
            pass
        return None

    def mac_addresses(self) -> list[str]:
        result: list[str] = []
        try:
            interfaces = psutil.net_if_addrs()
        except (OSError, psutil.Error):
            return result
        for name, addrs in interfaces.items():
            if _is_loopback_name(name):
                continue
            for addr in addrs:
                if getattr(addr, "family", None) != getattr(psutil, "AF_LINK", object()):
                    continue
                mac = (getattr(addr, "address", "") or "").strip()
                if not mac:
                    continue
                mac = mac.replace("-", ":").upper()
                if mac in {"00:00:00:00:00:00", "FF:FF:FF:FF:FF:FF"}:
                    continue
                if mac not in result:
                    result.append(mac)
        return result

    def host_info(self) -> dict[str, Any]:
        """注册接口所需的 host 块（docs/API.md 1.1）。"""
        vm = psutil.virtual_memory()
        gpus, _ = self._safe("GPU", self._collect_gpus, ([], []))
        name, _version = self.os_info()

        disks: list[dict[str, Any]] = []
        try:
            for part in psutil.disk_partitions(all=False):
                opts = (part.opts or "").lower()
                if "cdrom" in opts or (part.fstype or "").lower() in _SKIP_FSTYPES:
                    continue
                try:
                    usage = psutil.disk_usage(part.mountpoint)
                except (PermissionError, OSError):
                    continue
                if usage.total <= 0:
                    continue
                disks.append(
                    {
                        "device": self._normalize_device(part.device),
                        "mountpoint": part.mountpoint,
                        "total": int(usage.total),
                        "fstype": part.fstype or "",
                    }
                )
        except (OSError, psutil.Error):
            pass

        return {
            "hostname": socket.gethostname(),
            "os": name,
            "os_version": _version,
            "arch": platform.machine() or "AMD64",
            "cpu_model": self.cpu_model,
            "cpu_cores": psutil.cpu_count(logical=False) or 0,
            "cpu_threads": psutil.cpu_count(logical=True) or 0,
            "mem_total": int(vm.total),
            "boot_time": int(psutil.boot_time()),
            "ip": self.primary_ip(),
            "macs": self.mac_addresses(),
            "gpus": [
                {
                    "index": gpu.get("index"),
                    "name": gpu.get("name"),
                    "memory_total": gpu.get("mem_total"),
                    "vendor": gpu.get("vendor"),
                }
                for gpu in gpus
            ],
            "disks": disks,
        }

    def close(self) -> None:
        """释放 NVML 句柄；幂等。"""
        if self._closed:
            return
        self._closed = True
        if self._nvml_ready and pynvml is not None:
            try:
                pynvml.nvmlShutdown()
            except Exception:  # noqa: BLE001
                pass
            self._nvml_ready = False
        self._proc_cache.clear()

    def __enter__(self) -> "Collector":
        return self

    def __exit__(self, *exc_info: Any) -> None:
        self.close()
