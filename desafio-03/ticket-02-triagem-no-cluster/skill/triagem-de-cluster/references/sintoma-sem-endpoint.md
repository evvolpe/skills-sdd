# Sintoma: aplicação de pé e ninguém chega nela

Cobre 503 para quem chama de fora, timeout entre serviços, "o cliente diz que
está fora do ar" com os pods todos `Running` e `1/1`.

É o sintoma mais enganoso do parque, porque **tudo o que se olha primeiro parece
normal**. Pod saudável, log limpo, evento nenhum. Quem insiste em aprofundar no
pod não acha, porque a causa não está lá: está no metadado que liga dois objetos.

## 1. Confirme que a aplicação está mesmo de pé

`kubernetes:kubectl_get` de pods do namespace. Se estiverem `Running` e prontos,
o problema é de caminho, não de aplicação — siga. Se não estiverem, você está no
sintoma errado: vá para `sintoma-pod-nao-sobe.md`.

## 2. Pergunte ao Endpoints, não ao Service

`kubernetes:kubectl_get` de `endpoints` do namespace.

O Service sempre parece bem: ele não valida seletor contra nada e sobe igual com
seletor certo ou errado. Quem sabe se há para onde mandar tráfego é o Endpoints.

- Endpoints **com** endereços → o caminho existe. A causa está adiante: porta,
  NetworkPolicy, Ingress, DNS. Vá para o passo 4.
- Endpoints **sem endereços** → nenhum pod casou com o seletor. Passo 3.

Lembre que ele não vem com lista vazia: o campo `subsets` simplesmente não
aparece. Ver `armadilhas-de-leitura.md`.

## 3. Cruze seletor com rótulo, caractere por caractere

Aqui é obrigatório cruzar **duas** fontes — nenhuma das duas sozinha revela nada:

```
kubernetes:kubectl_get  service NOME -o jsonpath  → spec.selector
kubernetes:kubectl_get  pods -o jsonpath          → metadata.labels
```

Compare os dois conjuntos. Um hífen, um caractere, um rótulo a mais no seletor
que o pod não tem — qualquer diferença zera o Endpoints.

Repare em quem **não** é culpado: o `matchLabels` do Deployment casa com os
rótulos do pod, senão o apiserver teria recusado o objeto na criação. Se o
Deployment subiu, o seletor errado é o do **Service**.

Causa identificada. Pare.

## 4. Endpoints tem endereço e ainda assim não chega

Em ordem:

1. **Porta.** `targetPort` do Service contra `containerPort` do pod e contra a
   porta em que o processo escuta. As três precisam ser a mesma.
2. **NetworkPolicy.** `kubernetes:kubectl_get` de `networkpolicies` do namespace.
   Uma policy de ingress sem a origem certa dá exatamente este sintoma.
3. **Ingress.** O backend aponta para o Service certo, na porta certa (`port`, e
   não `targetPort`).
