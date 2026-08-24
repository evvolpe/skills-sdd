# Ticket 02 — Triagem no cluster, e duas skills disputando o mesmo pedido

| | |
| --- | --- |
| Skill | [`skill/triagem-de-cluster/`](skill/triagem-de-cluster/) |
| Laboratório | [`ambiente-de-laboratorio/`](ambiente-de-laboratorio/) — os três chamados |
| Triagens | [chamado 1](execucoes/triagem-chamado-1-nyx-prod.md) · [chamado 2](execucoes/triagem-chamado-2-orion-stg.md) · [chamado 3](execucoes/triagem-chamado-3-nyx-stg.md) |
| Matriz de roteamento | [`medicao/roteamento.md`](medicao/roteamento.md) |
| Com e sem skill | [`medicao/com-e-sem-skill.md`](medicao/com-e-sem-skill.md) |

## As três causas

| Chamado | Sintoma declarado | Causa | Camada |
| --- | --- | --- | --- |
| 1 · nyx-prod | "a API reinicia sozinha" | `limits.memory: 24Mi` mata o Node antes de ele subir — `OOMKilled`/137, container vive 2s | container |
| 2 · orion-stg | "a loja parou depois de uma publicação" | a tag `v1.14.2` não existe no registry — `manifest unknown` | registry |
| 3 · nyx-stg | "responde 503 para quem chama de fora" | seletor do Service `app: nyx-api` contra rótulo do pod `app: nyxapi` | metadado |

Os três confirmaram a premissa do ticket. No Chamado 1, **nem o log nem os
eventos levam à causa** — o log da encarnação anterior não existe
(`unable to retrieve container logs`) e não há evento `Unhealthy`. Quem começa
pelos logs, como o Tank, e quem começa pelos eventos, como o Dozer, chegam os
dois a lugar nenhum. Só o `lastState.terminated` do container dá o veredito, e é
por isso que a ordem do método é estado do container antes de qualquer outra coisa.

## Origem — de qual fluxo ela nasceu

1. **Subi os três chamados** no cluster e esperei os defeitos se manifestarem.
   Dois ajustes de ambiente foram necessários e estão registrados em
   `ambiente-de-laboratorio/README.md`.
2. **Triei os três à mão**, sem skill, anotando a sequência de comandos e — mais
   importante — onde eu ia para o lugar errado. No Chamado 1 fui ao log primeiro
   e não achei nada; no Chamado 3 abri o describe do pod antes do Endpoints e
   perdi tempo num objeto saudável. As duas perdas viraram regra no método.
3. **Medi o `mcp-server-kubernetes`** antes de escrever a linha sobre permissões
   (ver abaixo) — o resultado mudou o desenho da skill.
4. **Empacotei** com a `skill-writing` como checklist, com o corpo carregando só o
   método e um arquivo por sintoma.
5. **Reexecutei as três triagens pela skill**, gerando `execucoes/`.
6. **Medi**: matriz de roteamento com as 10 frases em sessão limpa, e dois casos
   com e sem skill.

O que o passo 2 mudou: eu ia escrever a skill como uma árvore de decisão por
`STATUS` do pod. Não funciona para o Chamado 3, onde o status é `Running` e a
árvore acaba. O que ficou no lugar foi o passo 4 do método — quando a camada
responde "parece normal", pare de aprofundar e cruze duas fontes.

## Como garanti que a skill não escreve no cluster

**Medindo, e o resultado foi desagradável.** O enunciado diz que o MCP "fica em
modo não-destrutivo". Rodei `tools/list` no `mcp-server-kubernetes` com e sem
`ALLOW_ONLY_NON_DESTRUCTIVE_TOOLS=true` e comparei:

```
23 tools sem a flag → 18 tools com a flag
removidas: cleanup, kubectl_delete, kubectl_generic,
           node_management, uninstall_helm_chart
```

**A flag remove 5 tools e deixa `kubectl_apply`, `kubectl_create`,
`kubectl_scale`, `kubectl_patch`, `kubectl_rollout`, `install_helm_chart`,
`upgrade_helm_chart` e `exec_in_pod` de pé.** "Não-destrutivo" ali quer dizer
"não apaga", não quer dizer "não escreve". Um agente em modo não-destrutivo
continua podendo aplicar manifesto, escalar deployment e executar comando dentro
de pod.

A garantia real, então, é a lista branca da própria skill:

```yaml
allowed-tools: mcp__kubernetes__kubectl_get, mcp__kubernetes__kubectl_describe,
  mcp__kubernetes__kubectl_logs, mcp__kubernetes__kubectl_context,
  mcp__kubernetes__list_api_resources, mcp__kubernetes__explain_resource,
  Read, Grep
```

Seis tools de leitura, nomeadas uma a uma. É lista branca e não lista negra de
propósito: uma tool nova que o servidor ganhe numa versão futura entra fora da
lista por padrão, em vez de entrar liberada. E a primeira linha do corpo repete o
limite em texto, porque o modelo lê o corpo mesmo quando o harness já bloqueou a
chamada — e o objetivo é que ele nem tente, não que ele seja barrado.

`exec_in_pod` ficou de fora mesmo sendo tentadora para triagem. Ela executa
comando dentro do container do cliente, e "só um `curl` para testar" é como
começa toda escrita não intencional.

## Curadoria

### O que o método fixou

Cinco coisas, e nenhuma delas é sobre qual comando rodar:

1. **Enquadrar o sintoma antes de olhar objeto.** O relato é sempre "está fora do
   ar"; o enquadramento em um dos três sintomas é o que decide o resto.
2. **Estabelecer o que está de pé ao lado, antes de aprofundar.** Todo ambiente
   do parque é par aplicação + banco. O que funciona delimita onde a causa não está.
3. **Estado do container antes do log.** Nasceu de errar isso no Chamado 1.
4. **Cruzar duas fontes quando a camada responde "parece normal".** Nasceu de
   errar isso no Chamado 3.
5. **Parar na causa.** Triagem entrega causa, evidência e correção proposta —
   em texto, não aplicada.

### O que deixei o agente decidir

Qual `jsonpath` usar, se lê o objeto inteiro ou um campo, em que ordem lê os pods
de um namespace com dezenas deles, como formata a resposta. Fixar isso viraria
script — e um script de triagem só cobre o cluster que o autor tinha na cabeça.

### O que não empacotei

**Correção automática**, óbvia ou não. E **`exec_in_pod`**, pelo motivo acima.

Também não empacotei uma quarta família de sintoma para "aplicação lenta": não
consegui rodar o fluxo, e skill que nasce de chute é o que este desafio existe
para desmontar.

### O que veio do Ticket 01

As armadilhas 1 e 2 do `armadilhas-de-leitura.md` — a fase `Running` de um
container em `CrashLoopBackOff`, e o campo de endereços do Endpoints que some em
vez de vir vazio — são do Bloco 4 do Padrão de Manifests, que eu decidi **não**
empacotar na skill do Ticket 01. Elas não são vocabulário: mudam o que se procura
na saída da API, e as duas apareceram ao vivo nos Chamados 1 e 3. Curadoria é
mover de onde não serve para onde serve.
