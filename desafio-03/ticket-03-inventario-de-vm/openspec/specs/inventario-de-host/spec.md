# inventario-de-host Specification

## Purpose
TBD - created by archiving change coletor-inventario-vm. Update Purpose after archive.

## Requirements

### Requirement: Coleta remota sem agente

A ferramenta SHALL coletar o inventário de um host Linux por SSH, a partir da
estação de quem opera, sem instalar nada no host auditado.

#### Scenario: Host alcançável responde o inventário completo

- **WHEN** a ferramenta recebe endereço, usuário e caminho de chave privada de um host alcançável
- **THEN** ela abre uma única sessão SSH e devolve os campos de identificação, SO, kernel, serviços, swap, portas em escuta, chaves SSH autorizadas, login de root efetivo e sincronização de tempo

#### Scenario: Serviços distinguem unidade de socket

- **WHEN** o host tem `ssh.service` ativo e `rpcbind.socket` ativo
- **THEN** cada entrada de `servicos` traz `tipo` igual a `service` ou `socket`, permitindo casar com as unidades socket que o baseline proíbe

#### Scenario: Porta em escuta traz o endereço de vínculo

- **WHEN** uma porta está em escuta no host
- **THEN** a entrada traz `porta`, `bind` e `processo`, porque a mesma porta em `0.0.0.0` e em endereço interno tem conformidade diferente

### Requirement: Comparação com o baseline declarado

A ferramenta SHALL comparar o inventário com o `baseline.yaml` do time e emitir
uma entrada de conformidade por regra, com `regra`, `esperado`, `encontrado` e
`veredito`.

#### Scenario: Host conforme

- **WHEN** o host atende todas as regras verificáveis
- **THEN** nenhuma entrada tem veredito `desvio` e o processo sai com código 0

#### Scenario: Host com desvio carrega a severidade do baseline

- **WHEN** uma regra é verificada e o host não a atende
- **THEN** a entrada sai com veredito `desvio` e a `severidade` que o **baseline** atribui àquela regra, nunca uma severidade decidida pela ferramenta
- **AND** o processo sai com código 1

#### Scenario: Comparação de versão é por componente numérico

- **WHEN** o baseline exige versão mínima `22.04` e o host reporta `22.04.5`
- **THEN** o veredito é `conforme`
- **AND** quando o baseline exige kernel mínimo `6.5` e o host reporta `5.15.0-317`, o veredito é `desvio`

### Requirement: Terceiro veredito para o que não pôde ser lido

A ferramenta SHALL emitir `nao_verificado` com `motivo` para toda regra cujo
insumo não pôde ser coletado, e SHALL continuar a execução.

#### Scenario: Login de root efetivo exige privilégio

- **WHEN** a coleta entra com usuário comum e `sshd -T` falha por falta de privilégio
- **THEN** `inventario.ssh.login_de_root` é `null`
- **AND** a regra `ssh.login_de_root` sai com veredito `nao_verificado` e motivo `exige privilegio que o usuario da coleta nao tem`
- **AND** as demais regras continuam sendo avaliadas normalmente

#### Scenario: Não verificado nunca é reportado como conforme

- **WHEN** uma regra tem veredito `nao_verificado`
- **THEN** ela não é contada em `resumo.conforme`
- **AND** por padrão não reprova o processo, salvo com `--strict`

### Requirement: Duas saídas do mesmo dado

A ferramenta SHALL emitir o mesmo inventário e a mesma conformidade em JSON e em
Markdown.

#### Scenario: JSON para consumo automático

- **WHEN** o formato pedido é `json`
- **THEN** a saída traz `host`, `inventario`, `conformidade[]` e `resumo`, com `resumo.por_severidade` contando apenas desvios

#### Scenario: Markdown para o plantão

- **WHEN** o formato pedido é `markdown`
- **THEN** a saída traz título com hostname e endereço, instante e versão do baseline, tabela de desvios ordenada por severidade, tabela de não verificados com motivo e a lista de conformes
- **AND** seção sem conteúdo não é impressa vazia

### Requirement: A ferramenta só lê

A ferramenta SHALL NOT instalar, escrever ou alterar qualquer estado no host
auditado.

#### Scenario: Execução repetida devolve o mesmo retrato

- **WHEN** a ferramenta roda duas vezes seguidas contra o mesmo host inalterado
- **THEN** todo veredito de conformidade é idêntico entre as duas execuções
- **AND** a única diferença entre as saídas é `host.coletado_em`

### Requirement: A chave privada é credencial

A ferramenta SHALL NOT expor o conteúdo nem o caminho da chave privada em
qualquer saída, log ou mensagem de erro.

#### Scenario: Erro de conexão não vaza a chave

- **WHEN** a conexão falha e a mensagem de erro do `ssh` menciona o caminho da chave
- **THEN** a mensagem impressa substitui o caminho por `<chave>`
- **AND** qualquer linha contendo `PRIVATE KEY` é suprimida

### Requirement: Falha de alcance é distinta de conformidade

A ferramenta SHALL falhar com mensagem de uma linha e código 2 quando o host não
for alcançável, sem emitir relatório de conformidade.

#### Scenario: Host inalcançável

- **WHEN** o endereço está errado, a chave é recusada, o SSH está fora do ar ou a conexão expira
- **THEN** a saída é uma mensagem que diz qual das quatro situações ocorreu, sem stack trace
- **AND** o processo sai com código 2, que nunca é confundido com o 0 de host conforme
