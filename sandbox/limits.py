from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(slots=True)
class ResourceLimitHandle:
    kind: str
    enforced: bool
    detail: str
    handle: object | None = None

    def close(self):
        if self.kind == "windows_job" and self.handle:
            import ctypes
            ctypes.windll.kernel32.CloseHandle(self.handle)
            self.handle = None


def apply_windows_job_limits(process_handle: int, memory_limit_bytes: int, cpu_seconds: int) -> ResourceLimitHandle:
    if os.name != "nt":
        return ResourceLimitHandle("windows_job", False, "not Windows")
    import ctypes
    from ctypes import wintypes

    class IO_COUNTERS(ctypes.Structure):
        _fields_ = [(x, ctypes.c_ulonglong) for x in (
            "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
            "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]
    class BASIC(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_longlong), ("PerJobUserTimeLimit", ctypes.c_longlong),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD)]
    class EXTENDED(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", BASIC), ("IoInfo", IO_COUNTERS),
                    ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    job = kernel32.CreateJobObjectW(None, None)
    if not job:
        return ResourceLimitHandle("windows_job", False, f"CreateJobObject error {ctypes.get_last_error()}")
    info = EXTENDED()
    info.BasicLimitInformation.LimitFlags = 0x00002000 | 0x00000100 | 0x00000002
    info.BasicLimitInformation.PerProcessUserTimeLimit = int(cpu_seconds * 10_000_000)
    info.ProcessMemoryLimit = memory_limit_bytes
    ok = kernel32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
    if ok:
        ok = kernel32.AssignProcessToJobObject(job, wintypes.HANDLE(process_handle))
    if not ok:
        error = ctypes.get_last_error(); kernel32.CloseHandle(job)
        return ResourceLimitHandle("windows_job", False, f"Job configuration error {error}")
    return ResourceLimitHandle("windows_job", True, "KILL_ON_JOB_CLOSE|PROCESS_MEMORY|PROCESS_TIME", job)


def posix_preexec(memory_limit_bytes: int, cpu_seconds: int):
    if os.name == "nt":
        return None
    def configure():
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (memory_limit_bytes, memory_limit_bytes))
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds))
    return configure
