# Conferência — manifesto barrado do nyx

Skill: `padrao-de-manifests`, seguindo `references/conferir-manifesto-existente.md`.
Entrada: `manifesto-barrado.yaml` (Deployment `NyxAPI` + Service `nyx-api`).
Ferramentas: `saida-validador.txt` (11 erros, 3 avisos) e `saida-trivy.txt` (18 achados).
Projeto conferido: https://github.com/KubeDev/kube-news.

**Veredito: barrado.** 13 violações, sendo 1 proibida e 10 obrigatórias. Duas
delas não aparecem em ferramenta nenhuma e só saíram de abrir o kube-news — e uma
dessas duas é a que faz a aplicação não funcionar mesmo depois de tudo o mais
corrigido.

---

## Proibido — não há exceção para workload de cliente

### 3.3 · Senha do banco em texto puro

```yaml
env:
  - name: DATABASE_URL
    value: "postgres://nyx:s3nh4-do-banco@pg.nyx-prod.svc:5432/nyx"
```

A senha do Postgres de produção está versionada em Git. Nenhuma ferramenta pegou
isso: o `trivy config` não olha `env.value` de Deployment (KSV-01010 só cobre
ConfigMap e Secret), e foi o validador da skill que barrou.

**E tem uma segunda camada, que é a parte que importa.** O kube-news **não lê
`DATABASE_URL`**. A variável não existe em lugar nenhum do projeto —
`src/models/post.js` lê `DB_HOST`, `DB_PORT`, `DB_DATABASE`, `DB_USERNAME`,
`DB_PASSWORD` e `DB_SSL_REQUIRE`. Ou seja: este manifesto vaza a senha de
produção **e** não configura banco nenhum. A aplicação sobe, cai nos defaults do
código e tenta conectar em `localhost:5432`.

Isso não gera erro em lugar algum — nem no validador, nem no Trivy, nem no
`kubectl apply`. Só aparece em runtime, como aplicação que sobe e não funciona.

Correção — as variáveis que a aplicação lê, com a senha por referência:

```yaml
envFrom:
  - configMapRef: {name: nyx-api-config}   # DB_HOST, DB_PORT, DB_DATABASE, DB_USERNAME
env:
  - name: DB_PASSWORD
    valueFrom:
      secretKeyRef: {name: nyx-db, key: password}
```

E a senha que já vazou tem que ser rotacionada. Tirar do manifesto não a tira do
histórico do Git.

---

## Obrigatório — a revisão barra sem discussão

### 1.4 · O Service não entrega tráfego

```yaml
# Service                    # Deployment (template do pod)
selector:                    labels:
  app: nyx-api                 app: nyxapi
```

Um hífen. O Service sobe, o `kubectl apply` não reclama, e o objeto de Endpoints
nasce sem endereço nenhum — nem vazio, o campo simplesmente não aparece. É o caso
silencioso que o padrão descreve na 1.4, e é o único achado desta lista que faz o
cliente ver 503 com a aplicação de pé e saudável.

Vale a distinção: o `matchLabels` do Deployment **casa** com os rótulos do pod
(`app: nyxapi` dos dois lados). Se não casasse, o apiserver recusaria o objeto na
hora. É só no Service que o erro passa calado.

Correção: seletor e rótulos idênticos, e já nos rótulos do padrão —
`app.kubernetes.io/name: nyx-api` + `app.kubernetes.io/instance: nyx-prod`.

### 2.2 · Nenhuma das duas probes

Sem probe, o Kubernetes manda tráfego assim que o processo sobe. O kube-news
expõe os dois endpoints necessários, então aqui não há desculpa — mas há uma
armadilha que só se vê lendo `src/system-life.js`:

**nem `/ready` nem `/health` consultam o banco.** `/ready` é um relógio em
memória e `/health` devolve `{state, machine}`. Isso torna a liveness em `/health`
uma escolha correta — ela não reinicia o container quando o Postgres fica lento,
que é exatamente o que o padrão avisa na 2.2. E torna a readiness em `/ready`
otimista: o pod entra nos endpoints com o banco fora e responde erro nas páginas.

É uma limitação da aplicação, não do manifesto. Registrar como dívida do
kube-news, usar `/ready` mesmo assim, e não inventar um endpoint que não existe.

```yaml
readinessProbe:
  httpGet: {path: /ready, port: http}
livenessProbe:
  httpGet: {path: /health, port: http}
```

### 1.1 · `name: NyxAPI`

camelCase. Correção: `nyx-api`.

### 1.3 · Nenhum dos quatro rótulos, em nenhum dos dois objetos

Só existe `app: nyxapi`. O rótulo curto pode ficar por compatibilidade, mas não
substitui os quatro. Sem eles não há inventário nem rateio por cliente.

### 2.3 · `replicas: 1` em `nyx-prod`

Indisponibilidade a cada deploy e a cada drain. Correção: `replicas: 2`.

### 2.4 · Sem estratégia de atualização

Correção: `RollingUpdate` com `maxUnavailable: 0` e `maxSurge: 1`.

### 3.4 · Sem `automountServiceAccountToken: false`

O kube-news não fala com o apiserver. Obrigatória desde 2026-07-29.

### 3.1 · `image: ...:latest`

Proibida desde 2025-11-20. Quebra rollback e faz dois pods do mesmo Deployment
rodarem versões diferentes. Correção: a tag que o Loom promoveu.

### 2.1 · Sem `requests` e sem `limits` (Trivy: KSV-0011, 0015, 0016, 0018)

Container sem `requests` é escalonado às cegas; sem `limits` de memória, derruba
o nó do vizinho.

### 3.2 · Sem `securityContext` (Trivy: KSV-0001, 0003, 0004, 0012, 0014, 0020, 0118)

Roda como root, com o filesystem raiz gravável e todas as capabilities padrão.

---

## Recomendado — precisa de justificativa escrita no PR

- **1.5** — sem `metacortex.io/owner` e sem `metacortex.io/runbook` nos dois objetos.
- **3.5** — usa a ServiceAccount `default` do namespace.
- **2.5** — com `replicas: 2`, prod passa a exigir PDB com `minAvailable: 1`.

---

## O que está certo e não deve mudar

- `containerPort: 8080` bate com `app.listen(8080)` em `src/server.js:81`.
- `targetPort: 8080` com `port: 80` é o uso correto da 4.5.
- O namespace `nyx-prod` está no formato da 1.2.
- O `matchLabels` do Deployment casa com os rótulos do pod.

## O que não dá para decidir daqui

- **Qual tag** substitui `:latest` — é a que o Loom promoveu, não a que o release anunciou.
- **Valores de `resources`** — a regra de 1,5x a 2x exige medir o consumo em regime.
- **O Secret `nyx-db`** precisa existir no namespace antes do apply.
- **A senha vazada** precisa ser rotacionada; isso é chamado para o time do nyx,
  não correção de manifesto.

O manifesto corrigido está em `manifesto-corrigido.yaml`.
