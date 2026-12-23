# The rcs daemon's per-user logon task, read by register.ps1 and unregister.ps1.
# Register it only after pairing (README, "Turning it on").
@{
    TaskName = 'Signal rcs daemon'
    TaskPath = '\'
    # Task Scheduler restarts a daemon that died this many times, this many minutes apart.
    RestartCount           = 3
    RestartIntervalMinutes = 1
}
