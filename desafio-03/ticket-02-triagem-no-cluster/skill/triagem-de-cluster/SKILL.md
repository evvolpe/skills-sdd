---
name: triagem-de-cluster
description: Achar a causa de workload quebrado que já está rodando num cluster — pod que não sobe, reinicia ou fica Pending, deployment que não completa o rollout, Service que não entrega tráfego, cliente relatando fora do ar ou 503. Triagem de leitura, que termina na causa e não aplica correção. Não use para revisar ou escrever manifesto que ainda não subiu.
allowed-tools: mcp__kubernetes__kubectl_get, mcp__kubernetes__kubectl_describe, mcp__kubernetes__kubectl_logs, mcp__kubernetes__kubectl_context, mcp__kubernetes__list_api_resources, mcp__kubernetes__explain_resource, Read, Grep
---

# Triagem de cluster

**Limite absoluto: esta skill só lê.** Nada de `kubectl_apply`, `kubectl_patch`,
`kubectl_scale`, `kubectl_rollout`, `exec_in_pod` ou `kubectl_delete` — nem
quando o agente tem permissão, nem quando a correção é óbvia. Identificada a
causa, a triagem acabou; quem aplica é o plantão, com o chamado na mão.

## O método

0. **Confirme que o objeto existe no cluster.** Se o `apply` foi recusado, ou se
   ninguém chegou a aplicar, não é triagem — é conferência de manifesto, e o
   trabalho é da skill `padrao-de-manifests`. "Não sobe" quer dizer as duas
   coisas em português, e só o cluster desempata.
1. **Enquadre o sintoma declarado** num dos três abaixo. O relato do cliente é
   sempre "está fora do ar"; o enquadramento é seu.
2. **Estabeleça o que está de pé ao lado.** Todo ambiente do parque é par
   aplicação + banco: `kubernetes:kubectl_get` de pods do namespace inteiro,
   antes de olhar qualquer objeto específico. O que funciona delimita onde a
   causa **não** está, e é isso que separa triagem de chute.
3. **Desça na ordem do arquivo do sintoma**, sem pular camada.
4. **Cruze duas fontes quando a camada responder "parece normal".** Objeto
   saudável com sintoma vivo é a assinatura de causa em metadado, e metadado não
   aparece em log nem em evento — só na comparação entre dois objetos.
5. **Pare na causa.** Entregue: causa, a evidência que a sustenta, e a correção
   proposta em texto. Não aplique.

## Sintomas

- Pod não sobe, reinicia ou fica Pending → `references/sintoma-pod-nao-sobe.md`
- Rollout não completa, versão não troca → `references/sintoma-rollout-travado.md`
- Aplicação de pé e ninguém chega nela → `references/sintoma-sem-endpoint.md`

Antes de concluir qualquer uma, leia `references/armadilhas-de-leitura.md`: são
quatro campos da API que mentem por omissão e derrubam a conclusão.
