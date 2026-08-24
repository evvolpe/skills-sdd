# Quanto o Trivy já pega do padrão — medido, não suposto

Trivy 0.74.0, catálogo padrão, sem configuração adicional.

## Como foi medido

Duas execuções. A primeira sobre o manifesto que o Seraph barrou
(`entrada/manifesto-barrado.yaml`), que exercita parte das regras. A segunda
sobre uma sonda escrita só para medição (`sonda-regras-nao-exercitadas.yaml`),
que viola exatamente as regras que o manifesto barrado **não** viola — sem ela a
conclusão sobre 3.3, 3.4, 3.5, 2.2, 2.3 e 2.4 seria chute.

```
$ trivy config --quiet entrada/
Tests: 117 (SUCCESSES: 99, FAILURES: 18)
Failures: 18 (UNKNOWN: 0, LOW: 10, MEDIUM: 5, HIGH: 3, CRITICAL: 0)
```

Saídas cruas em `trivy-manifesto-barrado.json` e `trivy-sonda.json`.

## Regra por regra

| Regra do padrão | Trivy cobre? | Checks que dispararam |
| --- | --- | --- |
| 1.1 nome kebab-case | ❌ não | — |
| 1.2 namespace `<cliente>-<ambiente>` | ❌ não | — |
| 1.3 quatro rótulos | ❌ não | — |
| 1.4 seletor casa com rótulos do pod | ❌ não | — |
| 1.5 anotação de dono | ❌ não | — |
| 1.6 nome de container | ❌ não | — |
| 2.1 requests e limits | ✅ integral | KSV-0011, KSV-0015, KSV-0016, KSV-0018 |
| 2.2 readiness e liveness | ❌ não | — |
| 2.3 replicas ≥ 2 em prod | ❌ não | — |
| 2.4 estratégia de atualização | ❌ não | — |
| 2.5 PodDisruptionBudget | ❌ não | — |
| 2.6 terminationGracePeriodSeconds | ❌ não | — |
| 3.1 tag `:latest` | ✅ integral | KSV-0013 |
| 3.2 securityContext | ✅ integral | KSV-0001, KSV-0003, KSV-0004, KSV-0012, KSV-0014, KSV-0020, KSV-0118 |
| 3.3 segredo em texto puro | ❌ **não** | — |
| 3.4 automountServiceAccountToken | ❌ não | — |
| 3.5 ServiceAccount dedicada | ❌ não | — |
| 3.6 hostNetwork/hostPID/privileged | ✅ integral | KSV-0008, KSV-0009, KSV-0010, KSV-0017 |
| 3.7 registry interno | ⚠️ invertido | KSV-0125 |

Placar: **4 regras cobertas de 19**. Todas as quatro estão no Bloco 3, nenhuma
está nos Blocos 1 e 2.

## Os três resultados que mudam o desenho da skill

**3.3 não é coberta, e é a mais perigosa.** A sonda declara
`DB_PASSWORD: "Pg#123"` em `env.value` e o Trivy não diz nada. O manifesto
barrado carrega uma URL de Postgres com senha em texto puro e também passa
ileso. O catálogo tem KSV-01010, mas ele só olha ConfigMap e Secret — segredo em
`env.value` de Deployment não é território dele. É a regra proibida com caso
registrado de estrago e é justamente a que a ferramenta não pega.

**3.7 dispara ao contrário.** KSV-0125 marca `registry.metacortex.io/nyx/api:2.9.1`
— uma imagem que **atende** a 3.7 — porque a lista de registries confiáveis do
Trivy não conhece o domínio do parque. Obedecer o padrão gera achado. O risco não
é o falso positivo em si, é o time aprender a ignorar MEDIUM do Trivy e levar
junto o achado que importa. Correção certa: registrar o domínio na configuração
do check no pipeline. Enquanto isso, 3.7 é verificada pelo script da skill, que
sabe qual é o registry do parque.

**O Trivy também cobra o que o padrão não pede.** KSV-0021 (GID ≤ 10000),
KSV-0106 (só NET_BIND_SERVICE), KSV-0030 e KSV-0104 (seccomp). Não são erro: são
regras do Kubernetes que a Metacortex não adotou. Uma delas merece virar padrão —
`seccompProfile: RuntimeDefault` é exigido por qualquer namespace com Pod
Security `restricted`, então um manifesto que atende a 3.2 ao pé da letra ainda é
recusado na admissão. Está anotado como sugestão ao Seraph, não embutido na skill.

## A linha entre script e instrução

O Trivy não é o único critério, mas é o primeiro. O que ele cobre, a skill não
reimplementa — chama. O que sobra se divide por uma pergunta só: **dá para
responder olhando apenas o YAML?**

**Dá — vira script** (`validar_manifesto.py`): 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 2.3,
2.4, 2.5, 3.3, 3.4, 3.5, 3.7. São regras que saem idênticas em qualquer cluster
do parque e não dependem de saber nada sobre a aplicação. Comparação de string,
casamento de rótulo, formato de nome. Determinístico, e determinístico não se
pede a um modelo.

**Não dá — vira instrução no corpo da skill:**

- **2.2** — o script vê que a probe existe; não vê se `/ready` existe na
  aplicação, nem se ele checa banco. No kube-news `/ready` e `/health` são
  gatilhos em memória e nenhum dos dois toca o Postgres; no fake-shop não existe
  endpoint de saúde nenhum, e a decisão vira escolher entre `/` (consulta o
  banco) e `/metrics` (não consulta). Nenhuma dessas frases sai de um YAML.
- **2.1 (valores)** — o script cobra que `requests` e `limits` existam; a regra de
  bolso de 1,5x a 2x o consumo em regime exige medir a aplicação.
- **2.6** — quanto tempo a aplicação precisa para drenar só se sabe lendo o que
  ela faz no SIGTERM.
- **3.1 (qual tag)** — o script recusa `:latest`; qual tag é a certa é o que o
  Loom promoveu.
- **3.3 (para onde apontar)** — o script acha o segredo em texto puro; qual Secret
  e qual chave substituem depende de quais variáveis a aplicação lê. O manifesto
  barrado é o caso extremo: ele injeta `DATABASE_URL`, e o kube-news não lê essa
  variável em lugar nenhum.
- **porta** — `containerPort` e `targetPort` têm que bater com a porta em que o
  processo escuta: 8080 no kube-news (`app.listen(8080)`), 5000 no fake-shop
  (`gunicorn --bind 0.0.0.0:5000`).

## O que decidi não empacotar

**O Bloco 4 inteiro.** São 8 seções de vocabulário — o que é Pod, ReplicaSet,
Deployment, Service, port vs targetPort, Endpoints, ConfigMap, probes. É material
de onboarding para gente, e a skill não é lida por gente: é carregada por um
agente que já sabe o que é um Deployment. Empacotar o Bloco 4 custaria ~1.200
tokens em toda invocação para ensinar ao modelo o que ele já sabe, e o custo é
cobrado mesmo nas execuções em que ninguém pergunta o que é um DaemonSet.

Duas ressalvas, porque "não empacotar" não é "jogar fora":

1. Dois fatos do Bloco 4 não são vocabulário, são armadilha de diagnóstico: o Pod
   em `CrashLoopBackOff` continua com fase `Running`, e o objeto de Endpoints não
   traz o campo de endereços vazio — ele some. Os dois mudam o que se procura na
   saída da API, e os dois foram para a **skill de triagem** do Ticket 02, onde
   são usados. Curadoria não é só cortar; é cortar de um lugar e colocar no outro.
2. A pergunta "o que é um DaemonSet?" tem que **não** disparar esta skill. Isso é
   problema de descrição e de roteamento, medido na matriz do Ticket 02.
