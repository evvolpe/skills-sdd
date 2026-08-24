# Ticket 04 — Enxergar o cluster

Dashboard de leitura que roda na máquina de quem opera, usa o kubeconfig que já
está lá e mostra o retrato de um namespace. Não substitui o terminal: encurta os
primeiros dez minutos de todo chamado.

| | |
| --- | --- |
| Código | [`dashboard.py`](dashboard.py) — arquivo único, Python 3, zero dependência |
| Documentos de spec | [brainstorm](docs/00-brainstorm.md) · [comportamento](docs/01-comportamento.md) · [decisões técnicas](docs/02-decisoes-tecnicas.md) |
| Artefatos do OpenSpec | [`openspec/changes/archive/2026-08-24-dashboard-de-cluster/`](openspec/changes/archive/2026-08-24-dashboard-de-cluster/) |
| Spec resultante | [`openspec/specs/dashboard-de-cluster/spec.md`](openspec/specs/dashboard-de-cluster/spec.md) |
| Workloads | [`workloads/`](workloads/) — manifests gerados no Ticket 01 |
| Evidências | [`evidencias/`](evidencias/) · [snapshot da tela](evidencias/snapshot-dashboard.html) |

```bash
./dashboard.py                    # sobe em 127.0.0.1:8099 contra o contexto corrente
./dashboard.py --intervalo 15     # liga a atualização automática (desligada por padrão)
```

## Workloads no cluster

Dois dos três projetos, com os manifests que a skill do Ticket 01 gerou:

- **`orion-prod`** — fake-shop + Postgres, direto de
  `ticket-01/execucoes/01-escrita-orion/manifests/`.
- **`nyx-dev`** — kube-news + Postgres, a partir do manifesto corrigido na
  conferência do Ticket 01, adaptado para dev (`replicas: 1`, que a regra 2.3
  permite fora de prod).

Única mudança: a imagem. `registry.metacortex.io` é fictício, então os `image:`
apontam para o registry público. O validador da skill do Ticket 01 **acusa isso**
como violação da 3.7 quando rodado sobre `workloads/` — o que é o comportamento
certo, e fica registrado como desvio consciente de laboratório.

Junto com os três chamados do Ticket 02, o cluster dá à tela um material bem mais
interessante que um ambiente saudável: workload funcionando, workload em
`CrashLoopBackOff`, rollout travado em `ImagePullBackOff` e Service sem endpoint.

## Evidência de execução

A tela, com dados reais, mostra os três defeitos do Ticket 02 sem que ninguém
precise saber que eles existem:

```
=== PODS em falha (estado do container, não a fase) ===
  nyx-prod   nyx-api-75b596f597-k2pf5    CrashLoopBackOff   0/1  restarts=31  motivo=OOMKilled (137)
  orion-stg  orion-web-5cfc74cb64-wtq6m  ImagePullBackOff   0/1  restarts=0
=== DEPLOYMENTS incompletos ===
  nyx-prod   nyx-api   0/2   razao=ProgressDeadlineExceeded
=== SERVICES sem endpoint ===
  nyx-stg    nyx-api   ClusterIP   sem endpoint
```

Os três campos que somem em vez de vir vazios estão todos ali: o pod aparece como
`CrashLoopBackOff` e não `Running`; o deployment como `0/2` mesmo com
`readyReplicas` ausente; e o Service como "sem endpoint" pela ausência do campo de
endereços.

### Quando o ambiente não colabora

`evidencias/ambiente-hostil.txt`:

```
1) cluster não responde
   {"tipo": "inalcancavel", "mensagem": "The connection to the server 127.0.0.1:1
    was refused - did you specify the right host or port?"}

2) credencial inválida
   {"tipo": "credencial", "mensagem": "You must be logged in to the server
    (the server has asked for the client to provide credentials)"}

3) permissão negada para UM tipo (contexto de leitura restrita)
   avisos: {"eventos": {"tipo": "proibido", "mensagem": "events is forbidden:
    User \"system:serviceaccount:default:platform-ro\" cannot list resource..."}}
   namespaces 10 · pods 34 · deployments 12 · services 12 · eventos 0
```

O terceiro é o que mais importa e foi testado com RBAC de verdade: uma
ServiceAccount que lê tudo **menos** eventos. Só o painel de eventos carrega o
aviso; os outros quatro continuam com dados. Um `Forbidden` num tipo não derruba
a tela.

### Só leitura

`evidencias/auditoria-somente-leitura.txt` — lista branca de três verbos
(`get`, `version`, `config`), e a prova em execução:

```
delete   recusado: operação recusada: 'delete' não está na lista de verbos de leitura
apply    recusado: operação recusada: 'apply' não está na lista de verbos de leitura
scale    recusado: operação recusada: 'scale' não está na lista de verbos de leitura
patch    recusado: operação recusada: 'patch' não está na lista de verbos de leitura
exec     recusado: operação recusada: 'exec' não está na lista de verbos de leitura
```

E no servidor local, `POST`, `PUT`, `PATCH` e `DELETE` respondem `405 — esta
aplicação só lê; não existe rota de escrita`.

## Justificativa estendida das decisões abertas

Desenvolvida em [`docs/02-decisoes-tecnicas.md`](docs/02-decisoes-tecnicas.md).
Resumo, com o que se ganha e o que se perde em cada caminho descartado:

### Linguagem e stack → Python 3 stdlib, página única sem framework

O critério não é elegância, é **quem mantém**: time de infraestrutura, que já
escreve Python e já tem a ferramenta do Ticket 03 em Python. E a estação de
referência **não tem `pip`**, o que elimina qualquer stack que dependa de
instalar biblioteca.

| Descartado | Ganha | Perde |
| --- | --- | --- |
| Go + `client-go` | binário único, tipos que pegariam em compilação os erros de campo ausente deste projeto | passo de compilação e barreira real de contribuição — ferramenta que só uma pessoa altera morre quando ela sai |
| TypeScript + React | a melhor tela dos três, componentes e ecossistema pronto | árvore npm, build, segundo runtime na estação — para cinco tabelas não se paga |

### Consumo da API → `kubectl` como subprocesso

O kubeconfig do parque usa plugin de credencial `exec`. O `kubectl` já resolve
contexto, CA, certificado, token e renovação. E torna o invariante auditável:
lista branca de verbos checada antes de montar a linha de comando.

| Descartado | Ganha | Perde |
| --- | --- | --- |
| Cliente oficial de Python | objetos tipados, paginação e `watch` de graça, sem custo de processo | exige `pip`, ausente na estação; e o suporte a plugin `exec` é mais frágil que o do `kubectl` — trocaria um problema resolvido por um a depurar |
| HTTP direto no apiserver | controle total, nenhuma dependência, `watch` sem intermediário | teria que parsear kubeconfig, montar mTLS e **executar o plugin de credencial e gerenciar expiração** — é reescrever o `kubectl` para não usá-lo |

Custo aceito: um processo por chamada, ~100ms de sobrecarga. Barato sob demanda,
proibitivo em laço curto — e é isso que amarra esta decisão à próxima.

### Atualização da tela → sob demanda, intervalo opcional desligado

O uso é triagem, não telão de NOC. Consultar quando a pessoa pede gera a menor
carga no apiserver, que em prod é compartilhado pelo parque inteiro.

| Descartado | Ganha | Perde |
| --- | --- | --- |
| Intervalo fixo curto sempre ligado | tela nunca velha, vê o pod mudar sem tocar em nada | N operadores × 5 painéis a cada 5s contra o apiserver de produção, para dados que quase sempre não mudaram — carga permanente por benefício ocasional |
| `watch` / informer | o melhor dos dois: tela fresca com carga mínima | conexão persistente por tipo, reconexão com `resourceVersion`, `410 Gone`, cache local coerente — muita máquina de estado para uma tela de leitura, e cada peça é uma forma nova de a tela mentir sem avisar |

O `watch` fica registrado como o caminho natural **se** o uso mudar de "abro
quando tem chamado" para "fica aberto o dia todo".

### Endpoints ou EndpointSlice → EndpointSlice

`Endpoints` está obsoleto desde a 1.33 e o próprio cluster avisa a cada consulta.
Descartado também derivar do seletor casando rótulos na aplicação: além de
reimplementar o endpoint-controller, **esconderia exatamente o defeito que a tela
existe para revelar** — um Service com seletor errado passaria a exibir os pods
que "deveriam" casar. A tela mostra o que o cluster fez, não o que o manifesto
pretendia.

## Curadoria

### Onde o documento precisou ser corrigido durante a implementação

**A spec previa o comportamento certo e o código errou a detecção.** O documento
dizia que cluster inalcançável mostra "aviso com o endereço do servidor e o erro
em uma linha". Na validação, o cenário 1 caiu em `erro_geral: null` e cinco
painéis com aviso duplicado. Duas causas:

1. O classificador procurava `connection refused`, e a mensagem do `kubectl` diz
   **`was refused`** — "The connection to the server 127.0.0.1:1 was refused".
   Casamento de string em mensagem de ferramenta externa é frágil por natureza, e
   este é o preço da decisão de usar o `kubectl` como subprocesso (D2). Está
   isolado num ponto só do código, que era a mitigação prevista.
2. A primeira linha do stderr não é o erro: é ruído do klog
   (`E0824 18:04:30.533423 70041 memcache.go:265] "Unhandled Error" err=...`). A
   tela mostrava isso ao operador. Passou a existir uma função que prefere a
   linha escrita para humano e, em último caso, extrai o `err="..."` de dentro do
   klog.

O documento não mudou — o comportamento especificado estava certo. O que mudou
foi o código, e a spec serviu exatamente para isso: sem o critério de aceite
escrito, "erro_geral null e cinco avisos iguais" teria passado como aceitável.

**Uma correção de escopo que a spec pegou.** O rascunho da coleta tinha um painel
de "saúde" com semáforo verde/amarelo/vermelho por workload. O documento de
comportamento já dizia "nenhum rótulo de saúde inventado", e o semáforo é
exatamente isso: um juízo que a API não fez. Saiu. O que ficou é cor **derivada
de fato explícito** — `prontos != desejados` fica vermelho, e o rótulo continua
sendo `0/2`, não "Degraded".

### O que o agente entendeu diferente do que eu escrevi

**"Mostrar se o Service tem endpoint" virou contagem de endpoints.** A primeira
implementação exibia o número de endereços. Parece mais informativo e é pior: o
que a triagem precisa saber é a diferença entre zero e não-zero, e um número
tirado de uma lista convida a ler `0` como "campo veio vazio" — apagando
justamente a distinção entre campo ausente e campo vazio que o Bloco 4 do padrão
de manifests grifa. Voltou a ser booleano.

**"Estado do pod" foi lido como `status.phase`.** É a leitura natural, é o que
o `kubectl get pods` parece mostrar, e está errada — a coluna STATUS do `kubectl`
já é derivada do container, não da fase. O documento precisou dizer a ordem de
precedência (`state.waiting.reason` → `state.terminated.reason` → `phase`) para
fechar a porta.

### O que aconteceu com as duas skills durante este ticket

**A `padrao-de-manifests` disparou sozinha e no momento certo**, quando pedi para
adaptar os manifests do Ticket 01 para o laboratório. Ela rodou o validador sobre
`workloads/` e acusou a troca de imagem como violação da 3.7 — o que eu ia deixar
passar como "é só o laboratório". O aviso virou o parágrafo de desvio consciente
lá em cima. Skill fazendo o trabalho para o qual foi escrita.

**A `triagem-de-cluster` não disparou nenhuma vez, e não devia mesmo.** Todo o
trabalho aqui foi escrever código que lê o cluster, não diagnosticar workload
quebrado. A frase negativa da descrição dela ("não use para revisar ou escrever
manifesto que ainda não subiu") não cobre exatamente este caso — mas o positivo
também não puxa, e o roteamento acertou por ausência.

**Chamei uma na mão**: ao decidir entre `Endpoints` e `EndpointSlice`, fui ler
`references/armadilhas-de-leitura.md` da skill de triagem, que já tinha a nota
sobre a obsolescência. Foi consulta de documento, não invocação — e é um sinal de
que aquele arquivo virou referência do time, não só contexto de agente.

**O que reexpliquei repetidamente, mesmo com as duas instaladas:** que
`registry.metacortex.io` não existe de verdade e que este cluster é OKE em
arm64 com short-name mode enforcing. Nenhuma das duas skills carrega fatos do
**ambiente** — elas carregam método. Toda vez que o trabalho esbarrava no
ambiente, a informação tinha que vir de novo do prompt. É a fronteira das duas:
skill empacota como se faz, não onde se faz.
