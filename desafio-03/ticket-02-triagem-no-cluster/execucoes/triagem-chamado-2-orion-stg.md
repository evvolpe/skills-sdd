# Triagem — Chamado 2 · orion-stg · "a loja parou depois de uma publicação do Loom"

Skill `triagem-de-cluster`, cluster OKE, 2026-08-24.

## Causa

**A tag `v1.14.2` não existe no registry.** O release a anunciou, o deploy foi
aplicado, e o pod novo nunca baixou a imagem: `manifest unknown`. O rollout ficou
parado no meio, com a versão anterior servindo — que é por que ninguém percebeu
antes de procurar a versão nova.

## Passo 1 — enquadramento

"O deploy foi aplicado mas o pod nunca trocou" é rollout travado →
`sintoma-rollout-travado.md`.

## Passo 2 — o que está de pé ao lado

Postgres `1/1 Running`, e **três pods da aplicação servindo**. A loja não está
fora do ar: está na versão errada.

## Passo 3 — desejado contra pronto

```
spec.replicas: 3
readyReplicas: 3
unavailableReplicas: 1
conditions:
  Available=True    reason=MinimumReplicasAvailable
  Progressing=True  reason=ReplicaSetUpdated
```

**O Deployment se declara `Available=True` com `readyReplicas: 3`.** Quem olha o
deployment e para aí conclui que está tudo bem. O único sinal é o
`unavailableReplicas: 1` — que existe porque há uma 4ª réplica tentando subir,
somada às 3 que já servem.

## Passo 4 — os dois ReplicaSets

```
NOME                       DESEJADO   PRONTOS   IMAGEM
orion-web-5555b9b68f       3          3         .../fake-shop:v1
orion-web-5cfc74cb64       1          <none>    .../fake-shop:v1.14.2
```

Aqui a causa fica visível: o RS antigo serve com `v1`, o RS novo quer `v1.14.2` e
não tem pod pronto. Repare no `<none>` da coluna PRONTOS — é a **armadilha 3**:
`readyReplicas` não vem como `0`, o campo some.

## Passo 5 — a mensagem do pull

```
orion-web-5cfc74cb64-wtq6m | .../fake-shop:v1.14.2 | ImagePullBackOff |
  Back-off pulling image ... reading manifest v1.14.2 in
  docker.io/fabricioveronez/fake-shop: manifest unknown
```

`manifest unknown` distingue os casos: não é credencial (`unauthorized`), não é
rede (`timeout`), não é nome mal formado. **A tag não existe no registry.**

Confirmação pelo que está rodando: o RS antigo baixou `v1` do mesmo registry,
pelo mesmo caminho, com a mesma credencial. O cluster alcança o registry; o que
falta é a tag.

Causa identificada. Parei.

## Correção proposta — não aplicada

Chamado é para o **Loom**, não para o cluster: a publicação anunciada não chegou
ao registry. Duas saídas, e a escolha é do time do orion:

1. O Loom republica `v1.14.2` e o rollout destrava sozinho.
2. O deploy é revertido para a tag que existe, e o release é reagendado.

Vale notar o que **não** é o problema: o cluster, o Postgres, a aplicação e o
Service estão todos íntegros. Aplicar qualquer coisa neles seria mexer no que
funciona.
