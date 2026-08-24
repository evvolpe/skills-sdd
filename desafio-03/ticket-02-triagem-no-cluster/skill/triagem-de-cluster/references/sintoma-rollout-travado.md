# Sintoma: rollout não completa, versão não troca

Cobre "apliquei o deploy e o pod nunca trocou", deployment parado em `2/3`, e
release anunciado que não chegou ao cluster.

A pergunta que orienta tudo: **o pod novo chegou a existir?** As causas de "não
foi criado" e "foi criado e não ficou pronto" não se parecem em nada.

## 1. Compare desejado com pronto

`kubernetes:kubectl_get` do deployment. Leia `spec.replicas` contra
`status.readyReplicas` e `status.unavailableReplicas` — lembrando que
`readyReplicas` some quando é zero (`armadilhas-de-leitura.md`).

As `conditions` dão o rumo:

- `Progressing: False` com `ProgressDeadlineExceeded` → o rollout desistiu.
- `Available: False` com `MinimumReplicasUnavailable` → não há réplica pronta.

## 2. Veja os dois ReplicaSets

`kubernetes:kubectl_get` de `replicasets` do namespace.

Um rollout em andamento tem dois: o antigo com réplicas de pé e o novo tentando
subir. Qual dos dois tem pod é o que separa os casos:

- **RS novo com 0 pod e evento `FailedCreate`** → o pod nunca foi criado. A
  recusa é da admissão (Pod Security, quota, webhook) e a mensagem está no evento
  **do ReplicaSet**, não do Deployment e não de pod nenhum.
- **RS novo com pod que não fica pronto** → o pod existe. Vá para
  `sintoma-pod-nao-sobe.md` e trate o pod novo.

## 3. Confirme o que cada ReplicaSet está tentando rodar

`kubernetes:kubectl_get` dos ReplicaSets com a imagem em `jsonpath`. É aqui que
aparece o caso clássico: o RS antigo serve com a tag velha e o RS novo não baixa
a tag nova. O cliente vê a loja de pé com a versão errada, e o release "não
chegou" porque o registry não tem o que o release anunciou.

Um rollout com `maxUnavailable: 0` mantém a capacidade antiga inteira enquanto o
novo não fica pronto — o que é o comportamento desejado e é também por isso que
ninguém percebe o rollout travado até alguém procurar a versão nova.

Causa identificada. Pare.
