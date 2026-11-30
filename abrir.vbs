' Sistema de Cortes - abre o programa sem mostrar a janela preta do cmd.
' Os atalhos da Area de Trabalho e do Menu Iniciar apontam para este arquivo.
' Para fechar o programa, use o botao "Fechar o programa" no canto de cima da tela.
' Se algo der errado, abra o iniciar.bat: ele mostra as mensagens.
Set fso = CreateObject("Scripting.FileSystemObject")
pasta = fso.GetParentFolderName(WScript.ScriptFullName)
Set shell = CreateObject("WScript.Shell")
shell.CurrentDirectory = pasta
shell.Environment("PROCESS")("SC_OCULTO") = "1"
shell.Run "cmd /c """ & pasta & "\iniciar.bat""", 0, False
