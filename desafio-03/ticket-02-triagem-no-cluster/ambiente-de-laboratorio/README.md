# Ambiente de laboratório

Os três chamados, aplicados num cluster OKE (OCI) de 3 nós, Kubernetes v1.35.2.

```bash
kubectl apply -f ambiente-de-laboratorio/
```

## Dois ajustes em relação ao enunciado

**1. Nome de imagem qualificado.** O runtime deste cluster (CRI-O) roda com
*short name mode* em modo enforcing:

```
Failed to inspect image "": short name mode is enforcing,
but image name postgres:16-alpine returns ambiguous list
```

Todos os pods dos três chamados ficaram em `ImageInspectError` — inclusive o
`postgres:16-alpine`, que obviamente existe. Prefixei os seis `image:` com o
registry (`docker.io/library/postgres:16-alpine`,
`docker.io/fabricioveronez/...`). **Nenhum dos três defeitos plantados foi
alterado por isso**: o limite de 24Mi, a tag inexistente e o seletor com um hífen
a menos continuam exatamente como no enunciado.

**2. O Chamado 2 precisou de dois passos para ficar fiel.** O enunciado diz que
"a tag foi anunciada no release e o deploy foi aplicado, mas o pod nunca trocou"
— o que pressupõe uma versão anterior servindo. Aplicar o manifesto uma vez só
deixaria o namespace inteiro sem pod nenhum de pé. Então: subi `orion-web` com
`fake-shop:v1` (que existe), esperei o rollout completar, e só então apliquei o
manifesto do chamado, com `v1.14.2`. O resultado é o cenário real — 3 pods
servindo a versão antiga e 1 pod novo em `ImagePullBackOff`.

Confirmado no Docker Hub que `v1.14.2` **não existe**: as tags publicadas são
`latest`, `v1`, `v2`, …, `v26`.

## Um resíduo, deixado de propósito

O `nyx-prod` carrega dois pods a mais em `ImageInspectError`, de um ReplicaSet
superado (`nyx-api-656789474b`), sobra da primeira aplicação com nome de imagem
curto. Tentei removê-los e o `kubectl delete` foi barrado pelo gate de permissão
do ambiente.

Deixei e registrei, porque o resíduo acabou servindo: ele obriga a triagem a
distinguir o ReplicaSet ativo do superado antes de concluir qualquer coisa, que é
o passo 2 do método ("estabeleça o que está de pé ao lado"). A triagem do
Chamado 1 identifica os dois pela fase `Pending` e os descarta.

## Estado esperado depois de alguns minutos

| Namespace | Pods | O que se vê |
| --- | --- | --- |
| `nyx-prod` | postgres `1/1`, api `0/1` | `OOMKilled`, reinícios subindo |
| `orion-stg` | postgres `1/1`, 3 web `1/1`, 1 web `0/1` | `ImagePullBackOff` no pod novo |
| `nyx-stg` | postgres `1/1`, 2 api `1/1` | tudo saudável, e o Service sem endpoint |
