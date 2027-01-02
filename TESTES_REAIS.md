# Testes reais — 01/01/2027

Testes executados pela interface Windows no PC, com Brave aberto. Não foram usados proxies, exportação de cookies ou contas novas. Nenhum cookie, vídeo baixado ou dado de conta integra a distribuição.

| Plataforma | Exemplo público | Resultado | Bytes | Duração |
| --- | --- | --- | ---: | ---: |
| TikTok | https://www.tiktok.com/@nasa/video/7665725247332601118 | Sucesso sem conta | 866202 | 16,334 s |
| Facebook | https://www.facebook.com/watch/?v=951916684357827 | Sucesso público | 2997826 | 53,125 s |
| Reddit | https://www.reddit.com/r/oddlysatisfying/comments/m6w056 | Sucesso pelo resgate público após 403 inicial | 4702189 | 25,078 s |
| Instagram | https://www.instagram.com/reel/DeTUk4sDSp-/ | V10.0.6: sucesso com sessão autorizada do Brave | 3194470 | 43,829 s |

Os quatro MP4 foram conferidos no disco: caixas do contêiner completas, presença de moov/mdat, duração positiva e trilhas de vídeo e áudio. Essa inspeção não substitui uma decodificação integral de todos os quadros. Os contadores da interface indicaram um sucesso e zero falhas em cada teste bem-sucedido.

## Instagram e correção V10.0.5

Na V10.0.4, o erro 429 provocava tentativas adicionais de URLs, GraphQL e HTML; a orientação final confundia bloqueio de requisições com outros erros do Instagram. A V10.0.5 interrompe esse fluxo no primeiro 429 observado e orienta aguardar a liberação pelo site.

A versão corrigida foi reaberta pelo iniciar.bat. No reteste real, fez uma tentativa, mostrou a mensagem específica e contabilizou zero sucessos e uma falha. Naquele momento, o download do Instagram ainda não estava validado; o reteste autenticado está descrito abaixo. Estar logado no navegador não prova que o servidor aceitará requisições do downloader. Não existe promessa de que esta atualização elimine o limite aplicado pelo Instagram.

## Reteste autenticado V10.0.6

O Instagram estava logado no Brave, mas a extensão ainda não tinha autorização para esse domínio. Com a confirmação explícita do usuário, foi concedida a permissão de Instagram. O novo modo **Instagram logado (Extensão Brave)** passou a solicitar a sessão diretamente, preservando o fluxo automático para outros sites.

Pela interface, o mesmo Reel da NASA que falhava no modo público foi baixado com um sucesso e zero falhas. Arquivo: `Video by nasa [DeTUk4sDSp-].mp4`, 3194470 bytes, 43,829 segundos, trilhas `vide` e `soun`, estrutura MP4 completa. Cookies não foram exportados ou incluídos nos registros e na publicação.

O link pessoal enviado posteriormente pelo usuário não foi usado nesse download de validação; o teste utilizou o mesmo exemplo público da NASA para comparar os modos. A sessão aceita nesse exemplo não garante disponibilidade de todo conteúdo, nem elimina limites futuros do servidor.

## Regressões

73 testes Python e 6 testes JavaScript aprovados. Os testes Python foram executados na cópia de publicação com ambiente virtual isolado; o ambiente da manutenção não consegue iniciar diretamente o Python da instalação pessoal. A suíte inclui o subprocesso real do host nativo, sempre com dados fictícios.

Novos testes: interrupção sem fallback ou sessão após 429; ausência de repetição no GraphQL; interrupção do resgate público; classificação do erro sem confundir o número 429 em um identificador de vídeo.

YouTube: sucesso anterior confirmado pelo usuário; não repetido nesta rodada. Os testes reais de TikTok, Facebook e Reddit ocorreram na V10.0.4; seus caminhos não foram alterados pela V10.0.5. A extensão também não foi modificada. Testes de rede realizados anteriormente pelo terminal foram bloqueados pelo ambiente de manutenção; os resultados acima vieram do aplicativo executado no PC.

V10.0.6: quatro novos testes validam o uso direto da sessão, fechamento do fluxo em sucesso e falha, ausência de mensagens brutas de sessão no log, persistência do modo escolhido e manutenção do fluxo público para outros sites. A extensão não precisou de alteração de código.

## Validação local V10.0.10

- 81 testes automatizados Python em diretório isolado (dependências simuladas quando ausentes).
- 2 casos adicionais com o formato de URL de compartilhamento informado: resposta positiva simulada e HTTP 429 simulado.
- 1 teste do relay local real executado pelo interpretador Python, sem o BAT/venv da instalação normal.
- 6 testes JavaScript aprovados.
- Não houve download real do Instagram nesta rodada. Conexões TCP 443 a Instagram e GitHub foram bloqueadas pelo ambiente. A validação do Reel e a publicação estão pendentes.

## Confirmação posterior do usuário — V10.0.10

O usuário confirmou que conseguiu baixar o Reel do Instagram que havia retornado HTTP 429 anteriormente, utilizando a V10.0.10. Trata-se de confirmação de uso real pelo usuário, não de uma nova inspeção independente do arquivo baixado. O download bem-sucedido não implica que limites futuros do Instagram tenham sido eliminados.

## Validação V10.0.11 - 02/01/2027

- Removido o prazo artificial de 30 minutos. O app respeita apenas um `Retry-After` positivo informado pelo serviço; ao atualizar, o arquivo antigo que não distinguia a origem da pausa deixa de ser usado. Após 429, os demais links do Instagram da fila atual são adiados, sem novas tentativas automáticas.
- 87 testes Python aprovados (incluindo a comunicação real local com o host nativo, iniciado diretamente pelo Python disponível, não pelo BAT), usando dependências Python instaladas. Os testes de download utilizam respostas e sessões fictícias.
- 6 testes JavaScript aprovados. A extensão permanece na mesma versão, pois seu código e suas permissões não mudaram.
- O formato e o endereço do post informado pelo usuário foram testados localmente em dois casos adicionais, com HTTP 429 sem prazo e uma nova tentativa manual simulada, incluindo o modo Instagram logado pela extensão. O endereço pessoal não integra os testes de publicação.
- Foram testados prazos curtos e longos, reinício, arquivo antigo, validação de cabeçalhos inválidos, fila mista e ausência de retomada automática. Não foi possível executar o download real nem testar a interface com os navegadores nesta rodada; a rede do terminal está restrita. A liberação efetiva do Instagram continua dependendo do serviço.
