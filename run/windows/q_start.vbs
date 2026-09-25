Set oShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
strDir = fso.GetParentFolderName(WScript.ScriptFullName)
strArgs = "cmd /c """ & strDir & "\run_bagre.bat"""
oShell.Run strArgs, 0, False