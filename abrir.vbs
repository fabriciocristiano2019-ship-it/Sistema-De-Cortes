' Sistema de Cortes - abre o programa sem mostrar a janela preta do cmd.
' Os atalhos da Area de Trabalho e do Menu Iniciar apontam para este arquivo.
' Para fechar o programa, use o botao "Fechar o programa" no canto de cima da tela.
' Se algo der errado, abra o iniciar.bat: ele mostra as mensagens.
Set fso = CreateObject("Scripting.FileSystemObject")
pasta = fso.GetParentFolderName(WScript.ScriptFullName)
Set shell = CreateObject("WScript.Shell")
shell.CurrentDirectory = pasta
shell.Environment("PROCESS")("SC_OCULTO") = "1"
inicio = Now
codigo = shell.Run("cmd /c """ & pasta & "\iniciar.bat""", 0, True)
' sem a janela preta ninguem via o erro: avisa quando o programa nao consegue abrir
If codigo <> 0 And DateDiff("s", inicio, Now) < 180 And fso.FileExists(pasta & "\iniciar.bat") Then
    MsgBox "O Sistema de Cortes n" & Chr(227) & "o conseguiu abrir." & vbCrLf & "Abra o arquivo iniciar.bat, na pasta do programa, para ver o motivo.", 48, "Sistema de Cortes"
End If
