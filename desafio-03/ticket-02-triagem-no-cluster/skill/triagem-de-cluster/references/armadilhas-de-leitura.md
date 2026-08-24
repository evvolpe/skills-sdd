# Quatro campos que mentem por omissão

Todos já custaram diagnóstico errado. Confira os quatro antes de concluir.

## 1. Fase `Running` não quer dizer saudável

Um Pod cujo container está em `CrashLoopBackOff` continua com
`status.phase: Running`. O estado de falha vive no container, não no Pod.

Nunca conclua por `phase`. Leia `status.containerStatuses[]`: `ready`,
`restartCount`, `state.waiting.reason` e — o campo que dá a causa —
`lastState.terminated.reason` com o `exitCode`.

```
state:     {waiting: {reason: CrashLoopBackOff}}    # o sintoma
lastState: {terminated: {reason: OOMKilled, exitCode: 137}}   # a causa
```

`OOMKilled` / 137 é limite de memória. `Error` / 1 é a aplicação saindo sozinha —
aí a causa está no log. Exit 143 é SIGTERM, encerramento normal.

## 2. Endpoints sem endereço não vem vazio — vem sem o campo

O objeto de Endpoints de um Service que não casou com pod nenhum **não traz
`subsets` vazio: não traz `subsets`**. Ausência de campo e campo vazio são
coisas diferentes na resposta da API, e quem procura lista vazia não acha nada e
conclui que o objeto está bem.

Endpoints sem endereço significa uma coisa só: nenhum pod casou com o seletor.

O objeto `Endpoints` está a caminho da aposentadoria (`v1 Endpoints is deprecated
in v1.33+`); a informação equivalente vive em `EndpointSlice`. Para triagem os
dois servem, e o `Endpoints` ainda é o mais direto de ler.

## 3. Deployment sem `readyReplicas` quando nenhuma está pronta

`status.readyReplicas` **não vem como 0** — o campo some. O mesmo vale para
`availableReplicas`. Leia `status.unavailableReplicas` e as `conditions`:
`Available: False` com `reason: MinimumReplicasUnavailable`, e `Progressing:
False` com `reason: ProgressDeadlineExceeded` quando o rollout desistiu.

## 4. Evento não vive dentro do objeto a que se refere

Evento é objeto próprio, com `involvedObject` apontando para o alvo, e tem TTL —
some depois de ~1h. Duas consequências:

- O motivo de um pod que **nunca existiu** está no evento do **ReplicaSet**
  (`reason: FailedCreate`), não no Deployment e não em pod nenhum.
- Chamado velho pode já não ter evento. Ausência de evento não é ausência de
  problema; é ausência de evidência.

Leia sempre os eventos do namespace inteiro, não só os do objeto suspeito:
`kubernetes:kubectl_get` de `events` ordenado por `lastTimestamp`.
