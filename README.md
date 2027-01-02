<p align="center">
  <img src="assets/branco.png" width="100" alt="Logotipo br/anco">
</p>

<h1 align="center">br/anco — Video Downloader</h1>

<p align="center">
  Downloader de vídeos para Windows, com interface em português e integração local com o navegador.
</p>

<p align="center">
  <a href="https://github.com/gvzan/video-downloader-branco/releases/download/v10.0.11/VideoDownloaderBranco-V10.0.11-Windows.zip"><strong>Baixar para Windows · V10.0.11</strong></a>
  ·
  <a href="./TESTES_REAIS.md">Testes e compatibilidade</a>
</p>

---

## O que o br/anco faz

Organiza vídeos próprios ou autorizados em uma fila de downloads, permite selecionar a qualidade e salva os arquivos em uma pasta do computador. O aplicativo combina uma interface leve em Python/CustomTkinter com yt-dlp e FFmpeg.

- Fila de links, colagem de múltiplos endereços, progresso e cancelamento.
- Exportação em MP4 conforme os formatos disponíveis, perfis até 1080p e opções de arquivo leve.
- Integrações para **YouTube, Instagram, TikTok, Facebook e Reddit**.
- Uma extensão para **Brave, Google Chrome e Microsoft Edge**, para usar a sessão autorizada quando necessário.
- Diagnóstico da extensão, relatório de download e atualização do yt-dlp pela interface.
- Limpeza de parâmetros de compartilhamento do Instagram e pausa das solicitações após HTTP 429.

## Instalação rápida

1. Baixe o [ZIP completo da V10.0.11](https://github.com/gvzan/video-downloader-branco/releases/download/v10.0.11/VideoDownloaderBranco-V10.0.11-Windows.zip) e extraia todos os arquivos em uma pasta permanente.
2. Instale Python 3.11 ou superior com Tcl/Tk, se ainda não estiver instalado.
3. Execute **iniciar.bat**. Ele prepara o ambiente, verifica as dependências e tenta instalar componentes necessários via WinGet.
4. Cole o link de um vídeo que você tem autorização para baixar, selecione a qualidade e a pasta de destino.

A primeira instalação precisa de internet. Não é necessário aprender comandos de terminal para usar o programa.

## Extensão do navegador

A extensão é **opcional para downloads públicos**. Para vídeos que exigem uma sessão autorizada:

| Navegador | Página de extensões |
| --- | --- |
| Brave | `brave://extensions` |
| Google Chrome | `chrome://extensions` |
| Microsoft Edge | `edge://extensions` |

1. Após executar `iniciar.bat`, abra a página de extensões do navegador escolhido.
2. Ative o **Modo do desenvolvedor** e clique em **Carregar sem compactação** (ou equivalente).
3. Selecione a pasta `extensao_brave` dentro do programa. Ela é a mesma para os três navegadores.
4. No ícone da extensão br/anco, clique em **Conectar ao programa**.
5. Autorize apenas os sites desejados e use **Testar extensão** no aplicativo.

O navegador pode permanecer aberto. Conecte somente um navegador/perfil por vez. A extensão utiliza a sessão local com autorização por domínio, sem exportar cookies para arquivos no seu fluxo normal. Para revogar, use o painel da extensão. Para desinstalar a integração, execute `remover_integracao_brave.bat` e remova a extensão no navegador.

## Instagram e HTTP 429

Na V10.0.11, se o Instagram retornar HTTP 429, o br/anco interrompe as tentativas do Instagram na fila atual; as demais plataformas continuam normalmente. Não existe mais uma espera fixa de 30 minutos. Se o servidor não informar um prazo válido, uma nova fila pode ser iniciada manualmente quando você considerar adequado. Se informar um `Retry-After` positivo, somente esse prazo é respeitado e preservado ao reiniciar o app.

Não há tentativa automática após o prazo. A liberação do limite depende do Instagram: evite insistir enquanto o serviço continua retornando HTTP 429. A V10.0.11 usa um novo arquivo local para registrar apenas prazos explícitos do servidor; as antigas pausas sem identificação de origem não são reutilizadas.

## Validação desta versão

| Verificação | Resultado |
| --- | --- |
| Instagram V10.0.10 | Download real confirmado pelo usuário no Windows |
| Instagram V10.0.11 | Fluxo de 429 e nova tentativa manual validado com respostas simuladas; download real pendente |
| Python | 87 testes aprovados (incluindo simulações e relay local) |
| JavaScript | 6 testes da extensão aprovados |
| Brave | Validado anteriormente |
| Chrome e Edge | Integração implementada; testes reais específicos ainda pendentes |

Os resultados anteriores de outras plataformas e as limitações estão documentados em [TESTES_REAIS.md](./TESTES_REAIS.md). Um download bem-sucedido não garante acesso a todos os vídeos; a disponibilidade depende da plataforma, das restrições e da sessão.

## Diagnóstico

- **Extensão desconectada:** abra o programa pelo iniciador, conecte a extensão e clique em Testar extensão.
- **Dependências ausentes:** execute `iniciar.bat --verificar`.
- **Testes locais:** após preparar o ambiente pelo iniciador, execute `testar.bat`.
- **HTTP 429:** respeite o prazo informado pelo servidor, se houver. Sem prazo, não há bloqueio fixo do app; evite insistir enquanto o erro persistir.

## Uso responsável

Baixe somente conteúdo próprio, de domínio público, licenciado ou autorizado. O br/anco não remove DRM nem deve ser usado para contornar paywalls ou outras restrições de acesso. Não compartilhe cookies, tokens ou arquivos de sessão.

**Tecnologias:** Python · CustomTkinter · yt-dlp · FFmpeg · Chrome Native Messaging.

