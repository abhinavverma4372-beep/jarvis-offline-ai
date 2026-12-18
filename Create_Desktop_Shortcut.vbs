Set WshShell = CreateObject("WScript.Shell")
strDesktop = WshShell.SpecialFolders("Desktop")
strDir = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
Set oShellLink = WshShell.CreateShortcut(strDesktop & "\J.A.R.V.I.S. V6.5.lnk")
oShellLink.TargetPath = strDir & "\Start_Jarvis.bat"
oShellLink.WorkingDirectory = strDir
oShellLink.WindowStyle = 7
oShellLink.Description = "Launch J.A.R.V.I.S. V6.5 Offline AI OS"
oShellLink.Save
WScript.Echo "Created Desktop shortcut: " & strDesktop & "\J.A.R.V.I.S. V6.5.lnk"
