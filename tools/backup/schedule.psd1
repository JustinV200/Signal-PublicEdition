# Schedule for the backup check, read by register.ps1. Same layout as
# tools/calendar/schedule/schedule.psd1. `backup run --if-due` does nothing until a run is due.
@{
    TaskName         = 'Signal backup'
    TaskPath         = '\'
    # How often it looks whether a run is due. Change it here, then run register.ps1 again.
    IntervalMinutes  = 60
    # A first upload takes hours; this only stops a hung run.
    TimeLimitMinutes = 1380
}
