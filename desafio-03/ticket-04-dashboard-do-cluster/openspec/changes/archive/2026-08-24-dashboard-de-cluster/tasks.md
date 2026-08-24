# Tarefas

## 1. Camada de acesso ao cluster

- [x] 1.1 Executor de `kubectl` com lista branca de verbos e recusa antes da chamada
- [x] 1.2 Descobrir contexto corrente, cluster e servidor
- [x] 1.3 Classificar falha: inalcançável, credencial inválida, `Forbidden` por recurso
- [x] 1.4 `Forbidden` num tipo não interrompe a coleta dos demais

## 2. Normalização dos objetos

- [x] 2.1 Pod: estado do container, prontos/total, reinícios, `lastState.terminated`
- [x] 2.2 Deployment: prontos/desejados com campo ausente tratado como zero, e `reason`
- [x] 2.3 Service: com ou sem endpoint, via `EndpointSlice`
- [x] 2.4 Eventos: ordenados do mais recente, com `count`
- [x] 2.5 Namespaces com contagem de pods

## 3. Servidor e tela

- [x] 3.1 Servidor HTTP local servindo a página e uma rota de dados
- [x] 3.2 Página única com os cinco painéis
- [x] 3.3 Filtro por namespace e busca por nome sobre todos os painéis
- [x] 3.4 Recarregar sob demanda; intervalo opcional desligado por padrão
- [x] 3.5 Faixa de aviso para os três cenários de ambiente hostil

## 4. Validação

- [x] 4.1 Rodar contra o cluster com os dois workloads do Ticket 01
- [x] 4.2 Pod em `CrashLoopBackOff`/`OOMKilled` exibe estado do container e motivo
- [x] 4.3 Service sem endpoint aparece como tal
- [x] 4.4 Cluster inalcançável: aviso legível
- [x] 4.5 Credencial inválida: aviso distinto do anterior
- [x] 4.6 `Forbidden` num tipo: painel avisa e os outros seguem
- [x] 4.7 Confirmar que não há caminho de escrita no código
