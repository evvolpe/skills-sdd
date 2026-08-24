# dashboard-de-cluster Specification

## Purpose
TBD - created by archiving change dashboard-de-cluster. Update Purpose after archive.

## Requirements

### Requirement: Contexto corrente e apenas ele

A aplicação SHALL usar o contexto corrente do kubeconfig da estação e SHALL NOT
oferecer troca de cluster.

#### Scenario: Sobe contra o contexto corrente

- **WHEN** a aplicação sobe
- **THEN** ela identifica o contexto corrente e o cluster de destino, e os exibe na tela
- **AND** não existe seletor de cluster ou de contexto na interface

### Requirement: Painéis do retrato do namespace

A aplicação SHALL exibir namespaces, pods, deployments, services e eventos
recentes, com filtro por namespace e busca por nome aplicados a todos.

#### Scenario: Pod em falha mostra o estado do container

- **WHEN** um pod tem `status.phase` igual a `Running` e o container está em `CrashLoopBackOff`
- **THEN** a linha do pod exibe `CrashLoopBackOff`, não `Running`
- **AND** exibe o motivo e o código da última morte a partir de `lastState.terminated`, por exemplo `OOMKilled (137)`

#### Scenario: Deployment sem réplica pronta

- **WHEN** um deployment tem `spec.replicas` igual a 3 e `status.readyReplicas` ausente
- **THEN** a linha exibe `0/3`
- **AND** exibe a `reason` da condição `Available` quando ela é `False`

#### Scenario: Service sem endereço

- **WHEN** um Service não tem nenhum endereço associado
- **THEN** a linha exibe "sem endpoint"
- **AND** essa conclusão vem da ausência do campo de endereços, não de uma lista vazia

#### Scenario: Busca e filtro atravessam os painéis

- **WHEN** a pessoa escolhe um namespace e digita um termo de busca
- **THEN** todos os painéis passam a mostrar apenas objetos daquele namespace cujo nome casa com o termo

### Requirement: A aplicação só lê

A aplicação SHALL NOT executar qualquer operação de escrita contra o cluster.

#### Scenario: Verbo fora da lista branca é recusado

- **WHEN** o código tenta executar um verbo que não está na lista branca de leitura
- **THEN** a chamada é recusada antes de sair do processo
- **AND** nenhuma requisição é enviada ao apiserver

#### Scenario: A interface não oferece escrita

- **WHEN** a pessoa usa a tela
- **THEN** não existe controle que aplique, remova, escale, corrija ou reinicie qualquer objeto

### Requirement: Comportamento quando o ambiente não colabora

A aplicação SHALL degradar de forma legível quando o cluster não responde, a
credencial é inválida, ou a leitura de um tipo de recurso é negada.

#### Scenario: Cluster não responde

- **WHEN** o apiserver do contexto corrente está inalcançável
- **THEN** a tela exibe um aviso com o endereço do servidor e o erro em uma linha
- **AND** não exibe tela em branco nem stack trace

#### Scenario: Permissão negada para um tipo, com os outros acessíveis

- **WHEN** o contexto corrente pode ler pods mas recebe `Forbidden` ao listar eventos
- **THEN** o painel de eventos exibe que não há permissão para ler aquele recurso neste contexto
- **AND** os demais painéis continuam exibindo seus dados normalmente

### Requirement: A tela não inventa juízo de saúde

A aplicação SHALL exibir os estados que a API reporta e SHALL NOT derivar rótulos
de saúde que a API não forneceu.

#### Scenario: Workload sem probe declarada

- **WHEN** um pod de um workload sem readinessProbe está pronto para a API
- **THEN** a tela o exibe como pronto, sem afirmar que a aplicação está saudável
