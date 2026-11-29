' Silent background launcher for irc-bouncer (zero popup windows)
Option Explicit

Dim objShell, objFSO, strDir, strMain, strPython, strDefaultPython

Set objShell = CreateObject("WScript.Shell")
Set objFSO = CreateObject("Scripting.FileSystemObject")

strDir = objFSO.GetParentFolderName(WScript.ScriptFullName)
objShell.CurrentDirectory = strDir
strMain = objFSO.BuildPath(strDir, "main.py")

' Locate pythonw.exe
strPython = "pythonw.exe"
strDefaultPython = objShell.ExpandEnvironmentStrings("%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe")
If objFSO.FileExists(strDefaultPython) Then
    strPython = """" & strDefaultPython & """"
End If

' Run completely hidden (window style 0, do not wait)
objShell.Run strPython & " """ & strMain & """", 0, False
