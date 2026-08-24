# Triagem — Chamado 1 · nyx-prod · "a API do kube-news reinicia sozinha"

Skill `triagem-de-cluster`, cluster OKE, 2026-08-24.

## Causa

**O `limits.memory` de 24Mi mata o container antes de ele terminar de subir.** O
kube-news é Node/Express e não cabe em 24Mi; o kernel mata o processo ~2 segundos
depois de cada partida, e o kubelet reinicia em laço.

## Passo 1 — enquadramento

"Reinicia sozinha" é pod que não sobe → `sintoma-pod-nao-sobe.md`.

## Passo 2 — o que está de pé ao lado

```
NAME                            READY   STATUS              RESTARTS
nyx-api-656789474b-p25f9        0/1     ImageInspectError   0
nyx-api-656789474b-qc8m6        0/1     ImageInspectError   0
nyx-api-75b596f597-k2pf5        0/1     OOMKilled           5 (2m9s ago)
nyx-postgres-57b9496c9b-85j96   1/1     Running             0
```

O Postgres está de pé. Isso já elimina a hipótese mais comum em par
aplicação+banco — a API não está reiniciando por não achar o banco.

Os dois pods em `ImageInspectError` são de um **ReplicaSet superado**
(`656789474b`), com fase `Pending`, e não fazem parte do chamado — ver a nota do
laboratório em `ambiente-de-laboratorio/README.md`. O pod do chamado é o
`75b596f597-k2pf5`, com 5 reinícios.

## Passo 3 — família do estado

`OOMKilled` cai na família "dentro do container".

## Passo 4 — estado anterior antes do log

```
fase: Running                       <- a armadilha 1
ready: false  restarts: 5
state:     {"terminated":{"exitCode":137,"reason":"OOMKilled",
            "startedAt":"18:49:40Z","finishedAt":"18:49:42Z"}}
lastState: {"terminated":{"exitCode":137,"reason":"OOMKilled",
            "startedAt":"18:48:17Z","finishedAt":"18:48:19Z"}}
limits:    {"cpu":"200m","memory":"24Mi"}
```

Três coisas de uma vez:

1. **`fase: Running` com o container morto.** Quem filtra por fase não encontra
   este pod. É a armadilha 1 do `armadilhas-de-leitura.md`, ao vivo.
2. **`OOMKilled` / 137 nas duas encarnações.** Não é falha intermitente, é
   determinístico.
3. **O container vive 2 segundos** (`18:49:40` → `18:49:42`). Ele morre antes de
   abrir a porta, o que explica por que a readiness em `/ready` nunca chega a
   reprovar — não existe evento `Unhealthy` no namespace.

## Por que não fui ao log

O método manda parar no `OOMKilled` e não perseguir o log. Confirmei que a
orientação se paga:

```
$ kubectl -n nyx-prod logs nyx-api-75b596f597-k2pf5 --previous
unable to retrieve container logs for cri-o://aa9b09c6...

$ kubectl -n nyx-prod get events --field-selector reason=Unhealthy
No resources found in nyx-prod namespace.
```

**Nem o log nem os eventos levam à causa neste chamado.** Quem começa pelos logs
(o Tank) e quem começa pelos eventos (o Dozer) chegam os dois a lugar nenhum — e
é exatamente por isso que a ordem do método é estado do container primeiro.

## Correção proposta — não aplicada

Subir `limits.memory` para a faixa da regra 2.1 do padrão (1,5x a 2x o consumo em
regime). Como o container morre antes de estabilizar, não há consumo medido: o
caminho é subir para um valor folgado (`256Mi`), medir em regime e então apertar.

Vale registrar a origem do chamado: a passada de corte de custo apertou o
namespace inteiro sem olhar consumo real. O Postgres sobreviveu por acaso — vale
conferir o `limits` dele antes que a próxima passada o pegue também.
