' Silent launcher for LexiQuest (no black console window)
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")

appDir = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = appDir

' Run via pyw (or fallback to py hidden) with windowStyle = 0 (hidden)
On Error Resume Next
sh.Run "pyw """ & appDir & "\run.py""", 0, False
If Err.Number <> 0 Then
    Err.Clear
    sh.Run "pythonw """ & appDir & "\run.py""", 0, False
    If Err.Number <> 0 Then
        Err.Clear
        sh.Run "py """ & appDir & "\run.py""", 0, False
    End If
End If
On Error GoTo 0
