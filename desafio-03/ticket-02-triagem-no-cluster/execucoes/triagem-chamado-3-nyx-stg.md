# Triagem — Chamado 3 · nyx-stg · "o kube-news responde 503 para quem chama de fora"

Skill `triagem-de-cluster`, cluster OKE, 2026-08-24.

## Causa

**O seletor do Service não casa com os rótulos do pod.** O Service `nyx-api`
procura `app: nyx-api`; os pods têm `app: nyxapi`. Um hífen. O Endpoints nasce
sem endereço nenhum e o Service não tem para onde mandar tráfego.

## Passo 1 — enquadramento

Aplicação de pé e ninguém chega nela → `sintoma-sem-endpoint.md`.

## Passo 2 — a aplicação está mesmo de pé

```
NAME                            READY   STATUS    RESTARTS   AGE
nyx-api-5fcfcddff6-9dthz        1/1     Running   0          5m12s
nyx-api-5fcfcddff6-9wdjv        1/1     Running   0          4m37s
nyx-postgres-57b9496c9b-7vjxk   1/1     Running   0          5m12s
```

Tudo `1/1 Running`, zero reinício, readiness aprovando. **Não há log para ler e
não há evento para investigar** — e é justamente aqui que a triagem por hábito
trava: quem aprofunda no pod não acha nada, porque não há nada no pod.

Este é o gatilho do passo 4 do método: camada respondeu "parece normal", então
pare de aprofundar e comece a cruzar.

## Passo 3 — pergunte ao Endpoints, não ao Service

Os dois Services do namespace, lado a lado, na mesma saída:

```yaml
- kind: Endpoints
  metadata: {name: nyx-api, namespace: nyx-stg}      # e acaba aqui

- kind: Endpoints
  metadata: {name: nyx-postgres, namespace: nyx-stg}
  subsets:
  - addresses:
    - ip: 10.0.10.15
      targetRef: {kind: Pod, name: nyx-postgres-57b9496c9b-7vjxk}
    ports: [{port: 5432, protocol: TCP}]
```

O `nyx-postgres` tem `subsets` com endereço. O `nyx-api` **não tem `subsets`** —
não vem vazio, não vem `null`, o campo não existe. É a armadilha 2 do
`armadilhas-de-leitura.md`, e o contraste na mesma resposta é o que a torna
inescapável.

Endpoints sem endereço quer dizer uma coisa só: nenhum pod casou com o seletor.

## Passo 4 — cruzar seletor com rótulo

Duas fontes, porque nenhuma sozinha revela nada:

```
Service nyx-api      → spec.selector          {"app": "nyx-api"}
Pods                 → metadata.labels        {"app": "nyxapi", ...}
Deployment nyx-api   → spec.selector.matchLabels  {"app": "nyxapi"}
```

`nyx-api` contra `nyxapi`. Um hífen.

E repare em quem **não** é culpado: o `matchLabels` do Deployment (`app: nyxapi`)
casa com os rótulos do pod. Tinha que casar — se não casasse, o apiserver teria
recusado o Deployment na criação, com
`selector does not match template labels`. O Deployment subiu, logo o seletor
errado é o do **Service**, e só dele.

Causa identificada. Parei.

## Correção proposta — não aplicada

Alinhar o seletor do Service ao rótulo do pod. A correção mínima é trocar
`app: nyx-api` por `app: nyxapi` no Service — mas o caminho certo é o inverso:
levar os dois para os rótulos da regra 1.3 do padrão
(`app.kubernetes.io/name: nyx-api` + `app.kubernetes.io/instance: nyx-stg`), que
é o que a skill `padrao-de-manifests` gera.

Atenção na aplicação: `spec.selector.matchLabels` do Deployment é **imutável**.
Mudar o rótulo do pod exige recriar o Deployment, não dá para editar no lugar.
Trocar só o seletor do Service resolve o 503 sem recriação, e é o que o plantão
deve fazer primeiro; a padronização dos rótulos vira PR separado.
