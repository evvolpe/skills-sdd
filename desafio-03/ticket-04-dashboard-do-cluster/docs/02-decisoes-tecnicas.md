# Decisões técnicas

Quatro decisões abertas, cada uma com pelo menos duas alternativas descartadas, o
que se ganha e o que se perde. Quem pegar este código daqui a um ano vai
perguntar por quê, e o commit não responde.

---

## D1 — Linguagem e stack

**Decisão: Python 3 da biblioteca padrão (`http.server`) servindo uma página
única em HTML, CSS e JavaScript sem framework. Zero dependência.**

O critério que decide não é elegância, é **quem mantém**. O time é de
infraestrutura: já lê e escreve Python todo dia, e a ferramenta do Ticket 03 já é
Python. Sem passo de build, sem `node_modules`, sem toolchain — `git clone` e
`./dashboard.py`. E a estação de referência **não tem `pip`**
(`python3 -m pip` → `No module named pip`), o que elimina de saída qualquer stack
que dependa de instalar biblioteca.

**Descartado: Go com `client-go`.** Binário único, sem runtime, tipagem forte
sobre os objetos da API e o cliente oficial do Kubernetes — tecnicamente o melhor
encaixe. **O que se ganha:** distribuição trivial no parque, performance, e
tipos que pegariam em compilação exatamente os erros de campo ausente que este
projeto tem que tratar. **O que se perde:** passo de compilação a cada mudança e
uma barreira real de contribuição para um time de infraestrutura — a ferramenta
que só uma pessoa consegue alterar morre quando essa pessoa sai. Foi o mais
difícil de descartar.

**Descartado: TypeScript com React.** **O que se ganha:** a melhor tela dos três,
com componentes, estado e ecossistema de UI pronto. **O que se perde:** árvore de
dependências npm, passo de build, e um segundo runtime na estação de quem opera.
Para cinco tabelas e um campo de busca, o custo de manutenção não se paga.

---

## D2 — Como falar com a API do Kubernetes

**Decisão: `kubectl` como subprocesso, com `-o json`.**

O kubeconfig do parque usa **plugin de credencial `exec`** — este cluster chama
`oci ce cluster generate-token` a cada requisição. Quem fala com o apiserver
precisa saber resolver isso, e o `kubectl` já sabe: contexto corrente,
certificado de CA, certificado de cliente, token, `exec`, renovação. Reimplementar
essa cadeia é reimplementar a parte do Kubernetes que mais muda.

Como bônus, o invariante de leitura fica fácil de garantir e de auditar: existe
uma lista branca de verbos (`get`, `version`, `config view`) e o processo recusa
qualquer outro **antes** de montar a linha de comando.

**Descartado: cliente oficial de Python (`kubernetes`).** **O que se ganha:**
objetos tipados, paginação e `watch` de graça, sem custo de processo por
chamada. **O que se perde:** exige `pip install`, que a estação não tem; e o
suporte a plugin de credencial `exec` no cliente Python é historicamente mais
frágil que o do `kubectl` — trocaríamos um problema resolvido por um a depurar.

**Descartado: HTTP direto no apiserver.** **O que se ganha:** controle total,
nenhuma dependência externa, e acesso a `watch` sem intermediário. **O que se
perde:** teríamos que parsear o kubeconfig, montar mTLS, e — o que mata —
**executar o plugin de credencial e gerenciar a expiração do token**. É
reescrever o `kubectl` para não chamar o `kubectl`.

**O que se perde na escolha feita:** um processo por chamada (~100ms de
sobrecarga cada) e a saída chega como texto a ser parseado, sem tipos. Aceitável
para uma tela que atualiza sob demanda; seria proibitivo para uma que atualiza a
cada segundo — e é uma das razões de D3.

---

## D3 — Como manter a tela atualizada

**Decisão: consulta sob demanda. Carrega ao abrir, recarrega quando a pessoa
pede. Intervalo automático existe, desligado por padrão.**

O caso de uso é triagem: alguém abre a tela, lê o retrato, entende o problema e
vai agir. Não é um telão de NOC. Consultar quando a pessoa pede é o que casa com
esse uso, e é o que gera menos carga no apiserver — que em prod é compartilhado
por todo o parque.

Também é o único que combina com D2: um processo `kubectl` por chamada é barato
sob demanda e caro em laço curto.

**Descartado: intervalo fixo curto (5s), sempre ligado.** **O que se ganha:** a
tela nunca está velha, e a pessoa vê o pod mudar de estado sem tocar em nada.
**O que se perde:** N operadores × 5 painéis a cada 5 segundos, contra o
apiserver de produção, para olhar dados que na maior parte do tempo não mudaram.
Carga permanente para um benefício ocasional.

**Descartado: `watch` / informer.** **O que se ganha:** o melhor dos dois — tela
sempre fresca com carga mínima, porque o servidor empurra só o que mudou. É o
que o `kubectl get -w` e todo controlador usam. **O que se perde:** conexão
persistente por tipo de recurso, reconexão com `resourceVersion`, tratamento de
`410 Gone` quando a janela expira, e um cache local a manter coerente. É muita
máquina de estado para uma tela de leitura, e cada peça dela é uma forma nova de
a tela mentir sem avisar. Fica registrado como o caminho natural **se** o uso
mudar de "abro quando tem chamado" para "fica aberto o dia todo".

---

## D4 — Endpoints ou EndpointSlice

**Decisão: `EndpointSlice`.**

O objeto `Endpoints` está obsoleto desde a 1.33 — o próprio cluster avisa a cada
consulta (`v1 Endpoints is deprecated in v1.33+`). Consumir o que está saindo é
comprar dívida na primeira fatia. Um Service sem endereço aparece como slice sem
`endpoints` ou sem slice nenhuma, e nos dois casos a leitura é "sem endpoint".

**Descartado: `Endpoints`.** **O que se ganha:** um objeto por Service, resposta
mais simples, e é o que quase toda documentação e todo runbook do time ainda
mostram. **O que se perde:** durabilidade. Numa versão futura o objeto some e a
tela quebra num campo que ninguém lembra de onde veio.

**Descartado: derivar do seletor, casando rótulos de pod na aplicação.** **O que
se ganha:** não depende de nenhum dos dois objetos. **O que se perde:** seria
reimplementar o endpoint-controller e, pior, **esconder exatamente o defeito que
a tela existe para revelar** — um Service com seletor errado passaria a exibir os
pods que "deveriam" casar. A tela mostra o que o cluster fez, não o que o
manifesto pretendia.
