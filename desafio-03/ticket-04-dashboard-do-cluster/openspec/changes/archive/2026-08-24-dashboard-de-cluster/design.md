# Design

Desenvolvimento completo, com o que se ganha e se perde em cada alternativa
descartada, em `docs/02-decisoes-tecnicas.md`.

## Stack: Python 3 stdlib + página única sem framework

Critério: quem mantém. Time de infraestrutura, que já escreve Python e já tem a
ferramenta do Ticket 03 em Python. Sem build, sem `node_modules`. E a estação de
referência não tem `pip`, o que elimina qualquer stack que dependa de instalar
biblioteca.

Descartados: Go com `client-go` (melhor encaixe técnico, mas passo de compilação
e barreira de contribuição) e TypeScript com React (melhor tela, mas árvore npm e
segundo runtime para cinco tabelas).

## API: `kubectl` como subprocesso com `-o json`

O kubeconfig do parque usa plugin de credencial `exec`. O `kubectl` já resolve
contexto, CA, certificado, token e renovação; reimplementar isso é reimplementar
a parte do Kubernetes que mais muda. E torna o invariante de leitura auditável:
lista branca de verbos, checada antes de montar a linha de comando.

Descartados: cliente oficial de Python (exige `pip`, e o suporte a `exec` é mais
frágil que o do `kubectl`) e HTTP direto (teria que executar o plugin de
credencial e gerenciar expiração — reescrever o `kubectl` para não usá-lo).

Custo aceito: um processo por chamada. Barato sob demanda, proibitivo em laço
curto — o que amarra esta decisão à próxima.

## Atualização: sob demanda, com intervalo opcional desligado

O uso é triagem, não telão de NOC. Consultar quando a pessoa pede gera a menor
carga no apiserver, que em prod é compartilhado pelo parque.

Descartados: intervalo curto sempre ligado (carga permanente por benefício
ocasional) e `watch`/informer (tela sempre fresca com carga mínima, mas conexão
persistente por tipo, reconexão com `resourceVersion`, `410 Gone` e cache local —
muita máquina de estado para uma tela de leitura). Registrado como o caminho
natural se o uso virar "fica aberto o dia todo".

## Endpoints: `EndpointSlice`

`Endpoints` está obsoleto desde a 1.33 e o cluster avisa a cada consulta.
Consumir o que está saindo é dívida na primeira fatia.

Descartado também: derivar do seletor casando rótulos na aplicação — esconderia
exatamente o defeito que a tela existe para revelar.

## Leitura defensiva dos campos ausentes

Três campos somem em vez de vir vazios: `readyReplicas`, `subsets`/`endpoints` e
`containerStatuses` antes do primeiro start. O acesso a eles passa por funções
que distinguem "ausente" de "zero", porque um `.get(campo, 0)` apaga o sinal.
