' IRONCLAD HEALTH - runs start-preview.bat with no window.
' Used by the automatic start (tools\preview-autostart-on.bat).
Set fso = CreateObject("Scripting.FileSystemObject")
root = fso.GetParentFolderName(fso.GetParentFolderName(WScript.ScriptFullName))
CreateObject("WScript.Shell").Run """" & root & "\start-preview.bat"" hidden", 0, False
