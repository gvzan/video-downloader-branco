<p align="center">
  <img src="assets/branco.png" width="100" alt="Logotipo br/anco">
</p>

<h1 align="center">br/anco — Video Downloader</h1>

<p align="center">
  Downloader de vídeos para Windows, com interface em português e integração local com o navegador.
</p>

<p align="center">
  <a href="./VideoDownloaderBranco-V10.0.10-Windows.zip"><strong>Baixar para Windows · V10.0.10</strong></a>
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

1. Baixe o [ZIP completo](./VideoDownloaderBranco-V10.0.10-Windows.zip) e extraia todos os arquivos em uma pasta permanente.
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

Se o Instagram limitar as requisições, o br/anco interrompe as novas tentativas do site, aguarda no mínimo 30 minutos ou o prazo maior informado pelo servidor e mantém as demais plataformas disponíveis. A pausa também é preservada ao reiniciar.

Não há tentativa automática após o prazo. A liberação do limite depende do Instagram.

## Validação desta versão

| Verificação | Resultado |
| --- | --- |
| Instagram V10.0.10 | Download real confirmado pelo usuário no Windows |
| Python | 84 verificações aprovadas (incluindo simulações e relay local) |
| JavaScript | 6 testes da extensão aprovados |
| Brave | Validado anteriormente |
| Chrome e Edge | Integração implementada; testes reais específicos ainda pendentes |

Os resultados anteriores de outras plataformas e as limitações estão documentados em [TESTES_REAIS.md](./TESTES_REAIS.md). Um download bem-sucedido não garante acesso a todos os vídeos; a disponibilidade depende da plataforma, das restrições e da sessão.

## Diagnóstico

- **Extensão desconectada:** abra o programa pelo iniciador, conecte a extensão e clique em Testar extensão.
- **Dependências ausentes:** execute `iniciar.bat --verificar`.
- **Testes locais:** após preparar o ambiente pelo iniciador, execute `testar.bat`.
- **HTTP 429:** aguarde o fim do limite indicado. Não insista em novas requisições.

## Uso responsável

Baixe somente conteúdo próprio, de domínio público, licenciado ou autorizado. O br/anco não remove DRM nem deve ser usado para contornar paywalls ou outras restrições de acesso. Não compartilhe cookies, tokens ou arquivos de sessão.

**Tecnologias:** Python · CustomTkinter · yt-dlp · FFmpeg · Chrome Native Messaging.

