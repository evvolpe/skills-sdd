# Especificação de comportamento — dashboard de cluster

## Forma

Aplicação local. Sobe um servidor HTTP em `127.0.0.1`, serve uma página única e
responde a chamadas de dados dessa página. O navegador é a tela; o processo local
é quem fala com o cluster.

```
./dashboard.py [--porta 8099] [--intervalo 0]
```

Lê o **contexto corrente** do kubeconfig, e só ele, no momento em que sobe. Não
há seletor de cluster na tela.

## O que aparece

| Painel | Conteúdo |
| --- | --- |
| Namespaces | lista, com o total de pods de cada um; filtro da tela inteira |
| Pods | nome, estado do **container**, prontos/total, reinícios, motivo quando em falha, nó |
| Deployments | prontos sobre desejados, e a condição quando não disponível |
| Services | tipo, portas, e **se tem endpoint** |
| Eventos | tipo, motivo, objeto, mensagem, contagem, quando |

Filtro por namespace e busca por nome, aplicados sobre todos os painéis. Um
cluster do parque tem centenas de objetos e rolar lista não é funcionalidade.

## Como cada campo é lido

**Pod.** O estado exibido é o do container, não `status.phase`. A ordem é:
`state.waiting.reason` → `state.terminated.reason` → `phase`. O motivo da última
morte vem de `lastState.terminated` (`reason` e `exitCode`) e aparece junto —
`CrashLoopBackOff` sozinho não diz nada, `CrashLoopBackOff · OOMKilled (137)` diz.

**Deployment.** `spec.replicas` contra `status.readyReplicas`, tratando **campo
ausente como zero explícito** e nunca como erro. Quando `Available` é `False`, a
`reason` da condição aparece.

**Service.** Tem endpoint ou não tem, lido de `EndpointSlice`. Ausência do campo
de endereços é o sinal — não lista vazia.

**Evento.** Ordenado do mais recente para o mais antigo, com `count` quando
maior que 1.

## Atualização

Sob demanda: a tela carrega ao abrir e recarrega quando a pessoa pede. Um
intervalo automático existe, **desligado por padrão**, ligável na tela ou por
`--intervalo`.

## Quando o ambiente não colabora

Isto é o normal, não a exceção. Três casos, três comportamentos, e nenhum deles é
tela em branco com stack trace no console.

**Cluster não responde.** A tela mostra um aviso com o endereço do servidor e o
erro em uma linha, e mantém visível o contexto corrente. Nada de spinner infinito.

**Credencial expirada ou inválida.** Mesma forma, com a mensagem distinguindo
autenticação de indisponibilidade — a ação de quem opera é diferente.

**Permissão negada para um tipo de recurso, com os outros acessíveis.** O caso
mais interessante, e o que acontece com um contexto de leitura restrita. O painel
do recurso negado mostra "sem permissão para ler X neste contexto" **e os demais
painéis continuam funcionando**. Um `Forbidden` num tipo não derruba a tela.

## Invariante: só lê

Nenhuma operação de escrita. Nem apply, nem delete, nem scale, nem patch, nem
rollout, nem exec. A garantia é estrutural e verificável no código: existe uma
lista branca de verbos permitidos, e qualquer chamada fora dela é recusada antes
de sair do processo.

A tela também não tem botão que escreva. Não é só ausência de rota — é ausência
de qualquer caminho.

## O que a tela não afirma

Nenhum rótulo de saúde inventado. Nada de "OK", "Healthy", "Degraded". Os estados
são os da API. Um pod de workload sem probe aparece como `1/1 Ready` porque é o
que a API diz — e a tela não tem como saber, nem finge saber, se a aplicação
atrás dele responde.
