# Desafio 03 — O parque da Metacortex

Quatro tickets: duas skills que empacotam método de operação, e dois projetos
entregues por inteiro pelo arco de spec — brainstorm → documentos → ciclo do
OpenSpec → implementação → validação.

Duas regras valeram do começo ao fim. **Toda skill nasceu de um fluxo rodado, não
de um chute** — a origem de cada uma está escrita no README do seu ticket. E
**nenhum dos dois projetos começou pelo código**: em ambos, o primeiro arquivo
escrito foi um documento, e o histórico do repositório mostra isso.

| Ticket | Entrega | Evidência mais forte |
| --- | --- | --- |
| [01 — Padrão de manifests](ticket-01-padrao-de-manifests/) | skill com script + referências sob demanda | o Trivy cobre **4 das 19 regras**, medido rodando |
| [02 — Triagem no cluster](ticket-02-triagem-no-cluster/) | skill de triagem só-leitura | as 3 causas achadas; a skill custou 2,5× e **não** melhorou um dos casos |
| [03 — Inventário de VM](ticket-03-inventario-de-vm/) | ferramenta de drift por SSH | 6 desvios em 3 severidades contra host real, e idempotência provada |
| [04 — Dashboard do cluster](ticket-04-dashboard-do-cluster/) | dashboard de leitura | `Forbidden` num tipo não derruba os outros quatro painéis |

## O ambiente, e o que ele custou

Nada disto rodou em condições ideais, e as adaptações estão registradas em cada
ticket em vez de escondidas:

- **Não havia cluster local** (sem docker, kind ou minikube). Tudo rodou num
  cluster OKE real de 3 nós **arm64**, o que quebrou a primeira imagem escolhida
  para o Ticket 03 e obrigou a qualificar todo nome de imagem, porque o runtime
  roda com *short-name mode* enforcing.
- **Não havia `sudo` nem `sshd`** na estação. O host do Ticket 03 virou um
  Ubuntu 22.04 com systemd como PID 1 dentro do cluster, alcançado por
  `port-forward` — host Linux de verdade, coleta entrando como usuário comum.
- **Não havia `pip`.** Isso deixou de ser obstáculo e virou critério: as duas
  ferramentas usam biblioteca padrão, e a decisão está registrada como decisão.
- **O `mcp-server-kubernetes` não estava registrado.** Foi registrado; as
  triagens desta sessão rodaram por `kubectl`, que faz as mesmas leituras. Está
  dito onde é dito.

---

# Marketing pessoal

## Tema 1 — O que muda quando a especificação vem antes do código

**A tese: o que separa entrega boa de entrega descartável não é o modelo. É o que
existe escrito antes do primeiro prompt.**

Eu tinha uma versão fraca dessa opinião — "documentar ajuda". O que os Tickets 03
e 04 me deram foi a versão forte, e ela é mais específica: **o documento é o que
permite reconhecer que o resultado está errado quando ele parece certo.**

Sem spec, o critério de aceitação é o que o agente entregou. Você lê, parece
razoável, e segue. O documento inverte isso: existe um enunciado anterior contra
o qual o resultado é conferido, e o resultado perde a autoridade de se validar
sozinho.

Três coisas concretas que só aconteceram por causa disso.

**A spec pegou o que os testes não pegariam.** No Ticket 03, o documento dizia
que duas execuções seguidas devolvem o mesmo retrato. Rodei duas vezes e os
vereditos batiam — teria passado em qualquer teste que eu escrevesse. Mas o
inventário diferia numa unidade: `systemd-timedated`, ativada por D-Bus pela
minha própria chamada a `timedatectl`. A ferramenta de auditoria perturbava o
auditado. Nada tinha sido escrito no host, nenhuma configuração mudou, e ainda
assim o retrato variou. Foi a frase escrita antes que transformou isso de
curiosidade em defeito.

E o que ela ensinou é maior que o bug: **"só leitura" no nível da intenção não
basta — um comando de consulta pode mudar o que outro comando de consulta
observa.** Não é o tipo de coisa que se descobre revisando código.

**A spec disciplinou a implementação contra mim mesmo.** A decisão D4 do Ticket
03 dizia "arquivo único, copiável por `scp` no meio de um incidente", e essa era
a justificativa inteira de escolher Python. No meio da implementação eu separei
em módulos, porque ficava mais legível. Mais legível para quem está escrevendo;
pior para quem vai usar às três da manhã. Consolidei de volta. O documento existia
para pegar essa deriva, e pegou — sem ele, a decisão teria sido revogada em
silêncio por conveniência de quem estava digitando.

**A spec fez o agente e eu discordarmos por escrito.** No Ticket 04, "estado do
pod" foi implementado como `status.phase`. É a leitura natural da frase. Está
errada — a coluna STATUS do `kubectl` já é derivada do container, e um pod em
`CrashLoopBackOff` tem fase `Running`. Foi preciso o documento dizer a ordem de
precedência para fechar a porta. **A ambiguidade estava na minha frase, não no
modelo.** Sem o documento, eu teria descoberto isso num plantão.

O contraste com os Tickets 01 e 02 é honesto: as duas skills nasceram de fluxo
rodado à mão, não de spec, e ficaram boas. A diferença é a natureza do artefato.
Skill se valida rodando: você usa, vê o que faltou, corrige. Ferramenta que roda
contra a infraestrutura de um cliente não tem esse laço barato — o feedback vem
do incidente. Spec antes do código é o que substitui o laço que não existe.

O corolário desconfortável: **quando a spec e o código discordam, a spec pode ser
a errada**, e você tem que estar disposto a corrigi-la. No Ticket 03 corrigi a
spec (a idempotência precisava ser definida sobre vereditos, não sobre bytes). No
Ticket 04 corrigi o código. Documento que nunca muda virou decoração.

## Tema 2 — Automatizar é decidir o que fica de fora

**A tese: o valor de uma automação está tanto no que ela cobre quanto no que ela
recusa cobrir. E a recusa é a parte difícil, porque não aparece.**

O padrão de manifests da Metacortex tem quatro blocos. Empacotei três. **O Bloco
4 inteiro — oito seções de vocabulário, o que é um Pod, um ReplicaSet, um
Service — ficou de fora.**

O argumento raso é custo: ~1.200 tokens em toda invocação para ensinar a um
modelo o que ele já sabe, cobrados inclusive nas execuções em que ninguém
perguntou o que é um DaemonSet. Verdadeiro e chato.

O argumento que interessa é outro: **o que entra numa automação define o que ela
atrai.** A descrição de uma skill é o que decide se ela dispara. Se eu tivesse
empacotado o vocabulário, a descrição teria ganhado "explica os conceitos do
Kubernetes" — e a frase "o que é um DaemonSet?" passaria a carregar uma skill de
padrão de manifests para responder o que qualquer modelo responde sozinho.

Isso eu não precisei supor. Está medido, com as dez frases em sessão limpa: **"o
que é um DaemonSet?" não disparou skill nenhuma**, e "provisiona uma VM no
Construct" também não. Não empacotar o Bloco 4 protegeu o roteamento, e o
roteamento é o que faz as outras oito frases funcionarem.

Mas curadoria não é só cortar — **é mover de onde não serve para onde serve.**
Dois fatos do Bloco 4 não são vocabulário: um Pod em `CrashLoopBackOff` continua
com fase `Running`, e o objeto de Endpoints não traz o campo de endereços vazio,
ele simplesmente não traz o campo. Isso não é definição, é armadilha de leitura —
muda o que se procura na saída da API. Os dois foram para a skill de **triagem**,
do outro ticket, onde apareceram ao vivo nos Chamados 1 e 3. O mesmo parágrafo é
peso morto num lugar e o que resolve o chamado no outro.

A mesma disciplina aparece nas ferramentas, e ali é mais óbvia:

- O script do Ticket 01 tem 15 regras e **não** tem as 4 que o `trivy config` já
  cobre. Ele imprime no fim quais não conferiu e de quem elas são. Reimplementar
  seria manter duas versões da mesma verificação, e a segunda sempre atrasada.
- O Ticket 03 não corrige desvio. A ferramenta que audita não é a que muda — um
  binário que faz as duas coisas vira aquele que ninguém deixa rodar em prod.
- O Ticket 04 não tem logs, nem exec, nem métricas. Nenhum dos três encurta os
  primeiros dez minutos de um chamado, que é o pedido inteiro.

E tem o corte que dói: **valores de `resources`.** Tentei embutir defaults na
skill de manifests e desisti. Qualquer número que eu escrevesse viraria número
que ninguém revisa — a automação teria produzido a aparência de uma decisão sem a
decisão. A skill obriga a declarar e manda comentar de onde veio o valor. Ela
recusa responder o que não pode saber, e essa recusa é o item mais valioso dela.

O teste que eu passei a aplicar: **se a automação não recusa nada, ela
provavelmente está mentindo em algum lugar.**

## Tema 3 — Dar acesso não é dar método

**A tese: ferramenta resolve alcance, não resolve critério. Um agente com acesso
ao cluster continua sem saber por onde começar — igual a um plantonista novo com
`kubectl` na mão.**

O Ticket 02 é o caso, e ele tem uma medida.

Três chamados, três causas em camadas diferentes: uma no container
(`OOMKilled`), uma no registry (tag inexistente), uma em metadado (seletor com um
hífen a menos). Na superfície, os três são "o cliente diz que está fora do ar".

No Chamado 1, eu confirmei uma coisa que nenhum acesso resolve:

```
$ kubectl -n nyx-prod logs nyx-api-... --previous
unable to retrieve container logs for cri-o://aa9b09c6...

$ kubectl -n nyx-prod get events --field-selector reason=Unhealthy
No resources found in nyx-prod namespace.
```

**Nem o log nem os eventos levam à causa.** O Dozer começa pelos eventos, o Tank
começa pelos logs, e os dois, com acesso total ao cluster, chegam a lugar nenhum.
A causa está em `lastState.terminated`, e saber olhar ali não vem da permissão —
vem de já ter perdido uma noite fazendo isso errado.

No Chamado 3 é pior, porque tudo o que se olha primeiro parece normal. Pods
`1/1 Running`, log limpo, evento nenhum. Quem tem ferramenta e não tem método
aprofunda no pod e não acha, porque não há nada no pod. O método diz outra coisa:
quando a camada responde "parece normal", **pare de aprofundar e cruze duas
fontes** — e a resposta aparece comparando o seletor do Service com o rótulo do
pod, dois objetos que sozinhos não denunciam nada.

Aí vem a parte que me fez mudar de opinião sobre MCP.

O enunciado dizia que o `mcp-server-kubernetes` fica "em modo não-destrutivo".
Fui medir, comparando `tools/list` com e sem a flag:

```
23 tools sem a flag → 18 com ALLOW_ONLY_NON_DESTRUCTIVE_TOOLS=true
removidas: cleanup, kubectl_delete, kubectl_generic,
           node_management, uninstall_helm_chart
```

**A flag remove cinco tools e deixa `kubectl_apply`, `kubectl_create`,
`kubectl_scale`, `kubectl_patch`, `kubectl_rollout` e `exec_in_pod` de pé.**
"Não-destrutivo" ali quer dizer "não apaga". Não quer dizer "não escreve". Um
agente em modo não-destrutivo continua podendo aplicar manifesto, escalar
deployment e executar comando dentro do container do cliente.

Isso não é crítica ao projeto — é a demonstração exata da tese. **A configuração
da ferramenta expressa uma intenção; ela não expressa a sua política.** A
garantia real teve que vir da skill: lista branca de seis tools de leitura,
nomeadas uma a uma, mais a primeira linha do corpo dizendo o limite em texto —
porque o objetivo é que o modelo nem tente, não que ele seja barrado.

E lista branca, não lista negra: uma tool nova numa versão futura do servidor
entra recusada por padrão, em vez de entrar liberada.

A medição do ticket também me deu o contra-argumento, e ele é honesto. Comparando
com e sem skill em dois casos, o resultado foi **oposto**:

| | com skill | sem skill |
| --- | --- | --- |
| Triagem de seletor quebrado | US$ 0,508 · 116s | US$ 0,206 · 45s — **mesma causa** |
| Conferência de manifesto | US$ 0,554 · 139s | US$ 0,222 · 65s — **perdeu 2 regras obrigatórias e errou a semântica das probes** |

Seletor que não casa com rótulo é Kubernetes de manual: o modelo já sabe, e a
skill cobrou 2,5× pelo mesmo resultado. O Padrão de Manifests é decisão interna
com data de revisão — não há como saber de fora, e sem a skill a revisão sai
parecendo completa com uma regra obrigatória faltando.

Então a tese precisa de uma correção que eu não tinha antes de medir: **método
empacotado se paga quando o conhecimento é da casa, não quando é do domínio
público.** Dar acesso não é dar método — mas empacotar método que o modelo já tem
é só cobrar aluguel de token.

O que sobra da skill de triagem, e por que ela fica: o ganho dela não é achar a
causa, é a **ordem e a parada**. Não aplicar correção. Cruzar duas fontes em vez
de aprofundar numa só. Terminar na causa e devolver para o plantão. E,
principalmente, fazer o Dozer e o Tank chegarem ao mesmo lugar pelo mesmo
caminho — o custo que a Trinity quer eliminar é o da divergência entre
plantonistas, e esse não aparece em dólar por invocação.

É por isso que o conhecimento tácito é o que mais custa quando alguém sai. Não é
o acesso que vai embora com a pessoa: as credenciais continuam lá. É a ordem em
que ela olhava as coisas.
