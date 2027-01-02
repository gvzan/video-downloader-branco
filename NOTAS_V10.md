# Relatório de validação — V10.0.2

## Windows

| Verificação | Resultado |
| --- | --- |
| Suítes Python | 59 aprovados, incluindo regressão do modo público, revogação, escopo dos cookies, limites de mensagens e reconexão do host nativo. |
| Suíte JavaScript | 6 aprovados com APIs simuladas. A consulta de diagnóstico só devolve estados e a revogação durante a consulta bloqueia a resposta com dados de sessão. |
| Host nativo real | `native_host.bat` executado em subprocesso Windows com caminho contendo espaços. Comunicação enquadrada, sessão fictícia em memória e diagnóstico confirmados após reiniciar a ponte. |
| Instalação limpa | `iniciar.bat --verificar` criou uma venv em outra pasta com espaços, instalou as dependências e registrou o host no Windows. A remoção da cópia de teste foi conferida e o registro do projeto original foi restaurado. |
| Aplicativo | Interface aberta em teste controlado. O botão **Testar extensão** foi acionado com resposta simulada. Um MP4 sintético foi servido por HTTP local, baixado pela fila em modo automático sem pedido de sessão e conferido byte a byte e pelo FFprobe. |
| Dependências | Python 3.14.4, yt-dlp 2026.12.12, yt-dlp-ejs 0.9.0, Node 24.18.0 e FFmpeg/FFprobe 8.1.1. `pip check` aprovado. A instalação automática de Deno e FFmpeg pelo WinGet ficou coberta apenas por verificação de código ou testes simulados nesta máquina, que já tinha runtime compatível e FFmpeg. |

Host registrado em `HKCU\Software\BraveSoftware\Brave-Browser\NativeMessagingHosts\com.videodownloaderbranco.brave`. A origem permitida é `chrome-extension://ckjoplmfhjkhkapcgnanconbfmfhagbc/`.

## Brave real

No Brave 159.1.101.68, a chave específica do Brave não foi suficiente. A entrada de compatibilidade em `HKCU\Software\Chromium\NativeMessagingHosts\com.videodownloaderbranco.brave` permitiu iniciar o host com o mesmo manifesto e o mesmo ID de origem. O instalador registra ambas as entradas e o desinstalador remove as entradas desta instalação.

A extensão foi instalada pela interface do Brave. Uma solicitação sem domínio recebeu a resposta esperada pelo Native Messaging real. Depois de iniciar o aplicativo e recarregar a extensão V10.0.2, o painel exibiu **conectado**.

## Validação pendente

Ficaram pendentes o download de um site externo autorizado, a autenticação com conta real e um desafio JavaScript real do YouTube. Nenhum domínio recebeu autorização durante o teste real.
