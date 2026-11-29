' Windows Startup Shortcut Installer for irc-bouncer
Option Explicit

Dim objShell, objFSO, strDir, strVbs, strStartup, strLnk, objShortcut

Set objShell = CreateObject("WScript.Shell")
Set objFSO = CreateObject("Scripting.FileSystemObject")

strDir = objFSO.GetParentFolderName(WScript.ScriptFullName)
strVbs = objFSO.BuildPath(strDir, "start-bouncer.vbs")
strStartup = objShell.SpecialFolders("Startup")
strLnk = objFSO.BuildPath(strStartup, "irc-bouncer.lnk")

' Create the shortcut pointing to wscript.exe start-bouncer.vbs
Set objShortcut = objShell.CreateShortcut(strLnk)
objShortcut.TargetPath = objShell.ExpandEnvironmentStrings("%WINDIR%\System32\wscript.exe")
objShortcut.Arguments = """" & strVbs & """"
objShortcut.WorkingDirectory = strDir
objShortcut.Description = "IRC Bouncer Silent Daemon"
objShortcut.Save

' Launch start-bouncer.vbs right now
objShell.CurrentDirectory = strDir
objShell.Run """" & objShell.ExpandEnvironmentStrings("%WINDIR%\System32\wscript.exe") & """ """ & strVbs & """", 0, False

WScript.Echo "IRC Bouncer Windows Autorun installed successfully!" & vbCrLf & vbCrLf & _
             "Shortcut created in: " & strLnk & vbCrLf & _
             "The bouncer is now running in the background and will start automatically whenever you log in."
