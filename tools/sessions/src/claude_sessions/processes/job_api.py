"""JobObject: the few Win32 job calls the daemon needs, over ctypes. Windows only.

Used by daemon/job_object.py (the daemon's own job, so its children die with it) and by
agents/claude/rooms/room_transport.py (one job per room run, so everything a run starts can be
killed and counted).
"""

import ctypes
from ctypes import wintypes

KILL_ON_JOB_CLOSE = 0x00002000
BREAKAWAY_OK = 0x00000800
_EXTENDED_LIMITS_CLASS = 9
_BASIC_ACCOUNTING_CLASS = 1
_PROCESS_TERMINATE = 0x0001
_PROCESS_SET_QUOTA = 0x0100


class _BasicLimitInformation(ctypes.Structure):
    """JOBOBJECT_BASIC_LIMIT_INFORMATION (winnt.h)."""

    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", wintypes.DWORD),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
    ]


class _IoCounters(ctypes.Structure):
    """IO_COUNTERS (winnt.h)."""

    _fields_ = [
        (name, ctypes.c_uint64)
        for name in (
            "ReadOperationCount",
            "WriteOperationCount",
            "OtherOperationCount",
            "ReadTransferCount",
            "WriteTransferCount",
            "OtherTransferCount",
        )
    ]


class _ExtendedLimitInformation(ctypes.Structure):
    """JOBOBJECT_EXTENDED_LIMIT_INFORMATION (winnt.h)."""

    _fields_ = [
        ("BasicLimitInformation", _BasicLimitInformation),
        ("IoInfo", _IoCounters),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


class _BasicAccountingInformation(ctypes.Structure):
    """JOBOBJECT_BASIC_ACCOUNTING_INFORMATION (winnt.h)."""

    _fields_ = [
        ("TotalUserTime", ctypes.c_int64),
        ("TotalKernelTime", ctypes.c_int64),
        ("ThisPeriodTotalUserTime", ctypes.c_int64),
        ("ThisPeriodTotalKernelTime", ctypes.c_int64),
        ("TotalPageFaultCount", wintypes.DWORD),
        ("TotalProcesses", wintypes.DWORD),
        ("ActiveProcesses", wintypes.DWORD),
        ("TotalTerminatedProcesses", wintypes.DWORD),
    ]


def _kernel32() -> "ctypes.WinDLL":
    """kernel32 with the argument types of the calls below."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    handle, dword = wintypes.HANDLE, wintypes.DWORD
    kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel32.CreateJobObjectW.restype = handle
    kernel32.SetInformationJobObject.argtypes = [handle, ctypes.c_int, ctypes.c_void_p, dword]
    kernel32.QueryInformationJobObject.argtypes = [
        handle,
        ctypes.c_int,
        ctypes.c_void_p,
        dword,
        ctypes.c_void_p,
    ]
    kernel32.AssignProcessToJobObject.argtypes = [handle, handle]
    kernel32.TerminateJobObject.argtypes = [handle, wintypes.UINT]
    kernel32.OpenProcess.argtypes = [dword, wintypes.BOOL, dword]
    kernel32.OpenProcess.restype = handle
    kernel32.GetCurrentProcess.restype = handle
    kernel32.CloseHandle.argtypes = [handle]
    return kernel32


class JobObject:
    """One job object and its handle; every method raises OSError when Windows refuses."""

    def __init__(self, limit_flags: int) -> None:
        """Create an unnamed job with the given JOB_OBJECT_LIMIT_* flags."""
        self._kernel32 = _kernel32()
        self._handle = self._kernel32.CreateJobObjectW(None, None)
        self._check(self._handle)
        limits = _ExtendedLimitInformation()
        limits.BasicLimitInformation.LimitFlags = limit_flags
        is_set = self._kernel32.SetInformationJobObject(
            self._handle, _EXTENDED_LIMITS_CLASS, ctypes.byref(limits), ctypes.sizeof(limits)
        )
        self._check(is_set)

    def assign(self, pid: int) -> None:
        """Put a process in the job; whatever it starts afterwards is in it too."""
        process = self._kernel32.OpenProcess(_PROCESS_TERMINATE | _PROCESS_SET_QUOTA, False, pid)
        self._check(process)
        try:
            self._check(self._kernel32.AssignProcessToJobObject(self._handle, process))
        finally:
            self._kernel32.CloseHandle(process)

    def assign_current(self) -> None:
        """Put this process in the job."""
        current = self._kernel32.GetCurrentProcess()
        self._check(self._kernel32.AssignProcessToJobObject(self._handle, current))

    def terminate(self) -> None:
        """Kill every process in the job."""
        self._check(self._kernel32.TerminateJobObject(self._handle, 1))

    def active_processes(self) -> int:
        """How many of the job's processes are alive."""
        info = _BasicAccountingInformation()
        is_read = self._kernel32.QueryInformationJobObject(
            self._handle, _BASIC_ACCOUNTING_CLASS, ctypes.byref(info), ctypes.sizeof(info), None
        )
        self._check(is_read)
        return info.ActiveProcesses

    def close(self) -> None:
        """Close the handle (with KILL_ON_JOB_CLOSE, that kills what is left)."""
        if self._handle:
            self._kernel32.CloseHandle(self._handle)
            self._handle = None

    @staticmethod
    def _check(result: object) -> None:
        """Raise the last Win32 error when a call returned false or null."""
        if not result:
            raise ctypes.WinError(ctypes.get_last_error())
