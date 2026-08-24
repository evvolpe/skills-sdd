# Brainstorm — maturação do escopo

## O pedido cru

"Um dashboard do cluster." O Morpheus foi mais preciso do que parece: **encurtar
os primeiros dez minutos de todo chamado**, não substituir o terminal.

Isso é um corte, não um slogan. Toda triagem começa com a mesma bateria de seis a
dez comandos para montar na cabeça o retrato de um namespace. Se a aplicação
entrega esse retrato numa tela, ela cumpriu o pedido — mesmo sem fazer mais nada.

## O que fica de fora, e por quê

| Fora | Motivo |
| --- | --- |
| Multicluster | Corte explícito do ticket. Sem seletor de cluster, sem trocar destino de dentro. Quem quer outro cluster troca o contexto por fora. |
| Qualquer escrita | Invariante. Nem apply, nem delete, nem scale, nem restart. |
| Logs | É o segundo comando da triagem, não o primeiro. E streaming de log é outro projeto. |
| Exec em pod | Escrita disfarçada de leitura. |
| Métricas e gráficos | Precisa de metrics-server e de série temporal. Nada disso encurta os dez minutos. |
| Autenticação própria | Roda local, na máquina de quem opera, com o kubeconfig que já está lá. |

## A pergunta que o ticket planta e que o escopo tem que responder

O fake-shop não expõe endpoint de saúde. Sem readiness declarada, o Kubernetes
reporta o pod como pronto assim que o processo sobe. **Então quanto o dashboard
pode afirmar sobre a saúde de um objeto a partir do que a API devolve?**

A resposta que adotei: o dashboard mostra **o que a API diz**, e nunca traduz
isso para um juízo que a API não fez. Ele não pinta "saudável" — pinta `1/1
Ready`, que é diferente. Um pod pronto de um workload sem probe é um pod cujo
processo subiu, e a tela não pode fingir saber mais que isso.

Isso vira uma regra de desenho: **nenhum rótulo inventado**. Nada de "OK",
"Healthy", "Degraded". Os estados são os da API — `Running`, `CrashLoopBackOff`,
`Pending`, `Ready 2/3` — e o que é derivado (como "sem endpoint") é derivado de
um fato explícito, não de heurística.

## O que a API devolve e o desenho tem que respeitar

Três armadilhas conhecidas, e as três mudam como a tela é construída:

1. **Fase `Running` não é saúde.** Um pod com container em `CrashLoopBackOff`
   continua `Running`. A linha do pod precisa mostrar o estado do **container**.
2. **Campo ausente ≠ campo vazio.** `readyReplicas` some quando é zero;
   `subsets` do Endpoints some quando não há endereço. Ler com `.get(...)` que
   devolve zero por padrão apaga exatamente o sinal que interessa.
3. **Evento não vive dentro do objeto.** É lista à parte, com TTL, e o motivo de
   um pod que nunca existiu está no evento do ReplicaSet.

## Perguntas abertas para a spec

- Endpoints ou EndpointSlice?
- O que a tela faz quando um tipo de recurso é negado e os outros funcionam?
- Atualiza sozinha? De quanto em quanto tempo?
