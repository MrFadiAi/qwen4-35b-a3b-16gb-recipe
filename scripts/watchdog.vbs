' Keep-alive watchdog for the Swift server (see docs/SETUP.md section 6).
' Sleeps 5 min, checks for basalt.exe, relaunches the launcher if it died.
' Install: copy into the Startup folder (Win+R -> shell:startup) AFTER editing
' LAUNCHER below to the full path of your serve-1m.cmd. Runs hidden, forever.
Dim sh, exec, out
Set sh = CreateObject("Wscript.Shell")
LAUNCHER = "C:\basalt\examples\serve-1m.cmd"   ' <-- EDIT THIS PATH
Do While True
  WScript.Sleep 300000                          ' 5 minutes
  On Error Resume Next
  Set exec = sh.Exec("tasklist /FI ""IMAGENAME eq basalt.exe"" /NH")
  out = exec.StdOut.ReadAll()
  On Error Goto 0
  If InStr(out, "basalt.exe") = 0 Then
    sh.Run """" & LAUNCHER & """", 0, False     ' start hidden, don't wait
    WScript.Sleep 120000                        ' let the model load before next check
  End If
Loop
