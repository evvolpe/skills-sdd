# Sintoma: pod não sobe, reinicia ou fica Pending

Cobre `CrashLoopBackOff`, `OOMKilled`, `ImagePullBackOff`, `Pending`,
`CreateContainerConfigError`. A ordem abaixo é do mais barato para o mais caro, e
cada passo elimina uma camada.

## 1. Separe as três famílias pelo estado

`kubernetes:kubectl_get` de pods do namespace, com `-o wide`.

| O que aparece | Onde está a causa | Vá para |
| --- | --- | --- |
| `Pending` | agendamento — nó, recurso, volume | passo 2 |
| `ImagePullBackOff`, `ErrImagePull`, `InspectFailed` | registry ou nome da imagem | passo 3 |
| `CrashLoopBackOff`, `Error`, `Completed` inesperado | dentro do container | passo 4 |
| `Running` mas `0/1` pronto | probe de readiness | passo 5 |

Antes de descer: **o banco do namespace está de pé?** Aplicação que não conecta
no banco reinicia com sintoma idêntico ao de defeito próprio.

## 2. Pending — o pod não foi agendado

`kubernetes:kubectl_describe` do pod e leia o evento `FailedScheduling`. A
mensagem já traz o motivo: `Insufficient cpu`, `Insufficient memory`, `node(s)
had untolerated taint`, `pod has unbound immediate PersistentVolumeClaims`.

Causa identificada. Pare.

## 3. Imagem — o pod foi agendado e não baixou

`kubernetes:kubectl_describe` do pod, evento `Failed` ou `InspectFailed`. A
mensagem distingue os casos, e eles têm correções diferentes:

- `manifest unknown`, `not found` → a **tag não existe** no registry. O release
  anunciou uma coisa e o registry tem outra.
- `unauthorized`, `authentication required` → credencial de pull.
- `short name mode is enforcing` → nome de imagem sem registry qualificado.
- `dial tcp ... timeout` → o nó não alcança o registry.

Para confirmar que a tag é o problema, compare com o que **está rodando**: o
ReplicaSet antigo continua de pé com a tag anterior. Se o pod velho serve e o
novo não baixa, a causa é a tag, não o cluster.

Causa identificada. Pare.

## 4. CrashLoop — o container subiu e morreu

Duas fontes, nesta ordem. Primeiro o **estado anterior**, que dá o veredito:

`kubernetes:kubectl_get` do pod em JSON e leia
`status.containerStatuses[].lastState.terminated` — `reason` e `exitCode`.

- `OOMKilled` / 137 → **limite de memória**. Compare
  `spec.containers[].resources.limits.memory` com o que a aplicação precisa. Não
  siga para o log: o log de um processo morto por OOM não diz que ele morreu.
- `Error` / 1 e outros → a aplicação decidiu sair. Aí sim, o log.

Depois o **log da encarnação anterior**, não da atual:
`kubernetes:kubectl_logs` com `previous: true`. O log do container atual mostra
uma partida que ainda não falhou e engana.

Causa identificada. Pare.

## 5. Running mas não pronto

O processo subiu e a readiness reprova. `kubernetes:kubectl_describe` do pod,
evento `Unhealthy` com o retorno da probe:

- `connection refused` → a probe aponta para porta em que ninguém escuta.
- `404` → o caminho não existe na aplicação.
- `500`/`503` → o endpoint existe e a aplicação diz que não está pronta —
  normalmente dependência externa, e a próxima pergunta é sobre o banco.

Confira contra o projeto qual porta e qual caminho a aplicação de fato expõe.
