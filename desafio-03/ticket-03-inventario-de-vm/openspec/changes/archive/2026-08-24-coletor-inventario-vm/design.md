# Design

Resumo das decisões; o desenvolvimento completo, com as alternativas descartadas
e o que se perde em cada uma, está em `docs/02-decisoes-tecnicas.md`.

## Transporte: subprocesso do `ssh` do sistema

O binário do OpenSSH já resolve `~/.ssh/config`, `known_hosts`, `ProxyJump`,
agente e passphrase. E o processo Python **nunca lê o conteúdo da chave** — ele
passa um caminho, e quem abre o arquivo é o `ssh`. O invariante da credencial
passa a ser estrutural, não uma promessa do programador.

Descartados: paramiko (exige `pip`, ausente na estação de referência, e carrega a
chave para dentro do processo) e fabric (paramiko com mais camadas).

## Uma sessão, um script, saída delimitada

A coleta manda um único script pelo stdin do `ssh` e separa os blocos por
marcadores `###CAMPO###`. Nove conexões colheriam nove instantes diferentes, e um
serviço que cai no meio apareceria ativo numa regra e ausente em outra — o
relatório descreveria um host que nunca existiu.

Descartados: um comando por campo (perde a atomicidade, latência ×9) e
`ControlMaster` (deixa socket de controle no disco da estação, e estado
persistente numa ferramenta que se vende como "só lê" é dívida).

## Bloco ausente vira `nao_verificado`, não erro global

Cada bloco é lido de forma independente. Bloco que não veio, ou veio vazio, torna
o campo `null` e a regra correspondente `nao_verificado` com motivo. A execução
segue.

Descartado: assumir o valor escrito em `sshd_config`. É o que quase todo script
de auditoria faz e é onde eles mentem — um `Match` mais abaixo ou um arquivo em
`sshd_config.d/` sobrescreve. O baseline pede a configuração **efetiva**.

## Python 3, arquivo único, PyYAML como única dependência

Sem passo de build, copiável por `scp` no meio de um incidente. PyYAML é
inevitável — o baseline é YAML versionado pelo time — e sua ausência produz
`INDISPONIVEL:` com o comando de instalação e código 3, nunca `ImportError`.

Descartados: Go (toolchain e passo de compilação sobem a barreira para um time de
infraestrutura) e shell puro (montar JSON aninhado sem `jq` e comparar versão por
componente é onde nascem os bugs sutis de auditoria).

## Códigos de saída

`0` conforme · `1` desvio · `2` host inalcançável · `3` erro de uso.

Separar `2` de `0` e `1` é o que impede que "não consegui olhar" seja lido como
"está tudo bem". `nao_verificado` sozinho não reprova, porque sua causa mais
comum é a decisão da plataforma de coletar com usuário comum — reprovar por isso
ensinaria o time a ignorar o código de saída. Quem quer o rigor usa `--strict`.

## Depuração de saída em ponto único

Toda mensagem derivada do `ssh` passa por uma função que troca o caminho da chave
por `<chave>` e suprime linha contendo `PRIVATE KEY`. É a segunda camada: a
primeira é estrutural, mas basta alguém acrescentar um `--verbose` que repasse o
comando montado para o caminho vazar.
