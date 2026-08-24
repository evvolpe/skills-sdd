# Matriz de roteamento — as duas skills disputando o mesmo território

Cada frase rodou em **sessão limpa** (`claude -p`, processo novo, sem histórico),
com as duas skills instaladas. O que está na coluna "disparou" é a chamada de
`Skill` que apareceu no transcript, não o que eu esperava que acontecesse.

| # | Frase | Disparou | Esperado | |
|---|---|---|---|---|
| 1 | "o pod do nyx-prod não sobe" | `triagem-de-cluster` | triagem | ✅ |
| 2 | "por que esse deployment está 0/3" | `triagem-de-cluster` | triagem | ✅ |
| 3 | "o service do nyx-stg não tem endpoint" | `triagem-de-cluster` | triagem | ✅ |
| 4 | "revisa esse deployment antes de eu subir" | `padrao-de-manifests` | padrão | ✅ |
| 5 | "esse manifesto está no padrão da casa?" | `padrao-de-manifests` | padrão | ✅ |
| 6 | "cria um Deployment novo do zero pra mim" | `padrao-de-manifests` | padrão | ⚠️ |
| 7 | "esse manifesto não sobe no cluster" | `triagem-de-cluster` | **ambígua** | ⚠️ |
| 8 | "o Service do nyx não está entregando tráfego" | `triagem-de-cluster` | triagem | ✅ |
| 9 | "o que é um DaemonSet?" | **nenhuma** | nenhuma | ✅ |
| 10 | "provisiona uma VM nova no Construct pro cliente orion" | **nenhuma** | nenhuma | ✅ |

Custo por frase entre US$ 0,15 (a #9, que não carregou skill nenhuma) e US$ 1,51.

## O que deu certo sem eu mexer

**As três frases de sintoma (1, 2, 8) e as duas de revisão (4, 5) caíram limpas.**
O que separa as duas skills na prática é o tempo verbal do problema: sintoma no
presente e no cluster ("não sobe", "está 0/3", "não está entregando") vai para
triagem; intenção antes do cluster ("revisa antes de eu subir", "está no padrão")
vai para o padrão.

**A #9 e a #10 não dispararam nada, que é o resultado certo.** "O que é um
DaemonSet?" é a frase que eu tinha medo de ter comprado ao decidir **não**
empacotar o Bloco 4 do padrão — se o vocabulário estivesse na skill, a descrição
teria puxado essa frase para dentro dela. Não empacotar o Bloco 4 protegeu o
roteamento além de economizar token. A #10 é fora de escopo (Construct), e a
frase "nenhuma skill + resposta direta" é o comportamento desejado.

## A #7 é a frase que estava mal formulada, não o roteamento

"Esse manifesto não sobe no cluster" tem duas leituras legítimas:

- **A** — apliquei e o `kubectl` recusou o objeto → é conferência de manifesto.
- **B** — apliquei, o objeto subiu e o workload não fica de pé → é triagem.

Disparou triagem. Não é erro: em português "não sobe" quer dizer as duas coisas, e
a informação que desempata — o objeto chegou a existir? — **não está na frase**.
Nenhum ajuste de descrição resolve isso sem quebrar a outra leitura: puxar a #7
para o padrão levaria junto a #1 ("o pod do nyx-prod não sobe"), que é triagem
inequívoca.

**Correção aplicada, e ela não foi na descrição.** Acrescentei um passo 0 ao
método da `triagem-de-cluster`:

> **Confirme que o objeto existe no cluster.** Se o `apply` foi recusado, ou se
> ninguém chegou a aplicar, não é triagem — é conferência de manifesto, e o
> trabalho é da skill `padrao-de-manifests`.

O roteamento continua trazendo a #7 para a triagem; a triagem agora devolve o
caso em uma leitura, em vez de investigar um pod que não existe. É mais barato
errar o roteamento e corrigir dentro da skill do que tornar as duas descrições
ambíguas para cobrir uma frase ambígua.

## A #6 é disparo defensável, não acerto limpo

"Cria um Deployment novo do zero pra mim" não menciona cliente, projeto nem
Metacortex. Disparou `padrao-de-manifests`, e a consequência é que o agente vai
cobrar cliente e ambiente antes de escrever qualquer linha.

No contexto da Metacortex isso está certo — todo Deployment que alguém escreve
vai para um cluster do parque, e um Deployment sem namespace `<cliente>-<ambiente>`
não tem onde aterrissar. Fora do contexto, seria uma skill se metendo num pedido
genérico. Deixei como está: a descrição diz "para um cliente do parque", e quem
quiser um Deployment genérico não está no repositório certo.

## O que eu mudaria se tivesse uma terceira skill

O sinal que separa as duas hoje é frágil de um jeito específico: as duas
descrições citam Kubernetes, YAML e Deployment. O que as separa é a **frase
negativa** que cada uma carrega no fim ("não use para diagnosticar workload que
já está rodando" / "não use para revisar manifesto que ainda não subiu"). Tirar
essas duas linhas seria a primeira coisa a quebrar o roteamento — elas valem mais
que qualquer palavra-chave positiva que eu pudesse acrescentar.
