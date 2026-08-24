# Dashboard de leitura do cluster

## Why

Toda triagem começa igual: alguém abre o terminal e roda de seis a dez comandos
para montar na cabeça o retrato de um namespace. O Morpheus quer esse retrato na
tela. Não é substituir o terminal — é **encurtar os primeiros dez minutos de todo
chamado**.

## What Changes

Uma aplicação que roda na máquina de quem opera, usa o kubeconfig que já está lá
e mostra o estado dos objetos do cluster: namespaces, pods com estado e motivo de
falha, deployments com prontos sobre desejados, services e se têm endpoint, e os
eventos recentes do namespace selecionado. Filtro por namespace e busca por nome.

Ela lê o **contexto corrente** e só ele. Multicluster está fora: sem seletor de
cluster na tela, sem trocar de destino de dentro da aplicação. Quem quiser olhar
outro cluster troca o contexto por fora, como já faz hoje.

## Invariante

**Ela só lê.** Nenhuma operação de escrita — nem apply, nem delete, nem scale,
nem patch, nem exec. A garantia é estrutural e visível no código: lista branca de
verbos, checada antes de qualquer chamada sair do processo. A tela não tem botão
que escreva.

## O que a tela não afirma

Nenhum rótulo de saúde inventado — nada de "OK" ou "Degraded". Os estados são os
da API. Um pod de workload sem probe aparece como pronto porque é o que a API
diz, e a tela não finge saber se a aplicação atrás dele responde.

## Fora de escopo

Multicluster, logs, exec, métricas, autenticação própria, qualquer escrita.

## Critérios de aceite

1. Sobe contra o contexto corrente e exibe os cinco painéis com dados reais.
2. Filtro por namespace e busca por nome aplicam-se a todos os painéis.
3. Pod em falha mostra o estado do **container** e o motivo da última morte,
   não apenas `status.phase`.
4. Deployment sem réplica pronta mostra `0/N`, tratando campo ausente como zero.
5. Service sem endereço aparece como "sem endpoint", derivado da ausência do
   campo e não de lista vazia.
6. Cluster fora do ar, credencial inválida e permissão negada para um tipo de
   recurso produzem aviso legível — e, no terceiro caso, os demais painéis
   continuam funcionando.
7. Nenhum caminho de escrita existe no código.
