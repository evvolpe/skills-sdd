# Escrever manifesto novo

Ordem: levantar o projeto → escrever → validar → corrigir. Escrever antes de
levantar produz manifesto que passa no script e não sobe no cluster.

## 1. Levante o projeto

Porta, rotas, variáveis de ambiente e o que roda no start, por
`regras-que-exigem-ler-o-projeto.md`. Anote também o que precisa escrever em
disco: é isso que vira `emptyDir` por causa da 3.2.

## 2. Decida namespace, nomes e Secret

- Namespace `<cliente>-<ambiente>` (1.2). O cliente é o dono do produto, não o
  nome da aplicação: kube-news roda em `nyx-*`, fake-shop em `orion-*`.
- Nome do objeto e do container = nome do componente (1.1, 1.6): `api`, `worker`.
- Todo valor sensível vira `secretKeyRef` (3.3). O Secret **não** é versionado:
  declare no README quais chaves precisam existir antes do apply.

## 3. Escreva o conjunto

Um workload de cliente normalmente precisa de: Namespace, ServiceAccount,
ConfigMap, Deployment, Service, e PDB quando for prod com mais de uma réplica.

Os quatro rótulos (1.3) vão em **todo** objeto e também no template do pod. O
seletor (1.4) usa só `name` e `instance` — `matchLabels` é imutável depois de
criado, e `managed-by` muda no dia em que o workload migra para o Argo CD.

Esqueleto mínimo do container, com o que as regras obrigam:

```yaml
- name: api                                    # 1.6
  image: registry.metacortex.io/orion/web:1.14.2   # 3.1, 3.7
  ports: [{name: http, containerPort: 5000}]   # porta do projeto
  envFrom: [{configMapRef: {name: orion-web-config}}]
  env:
    - name: DB_PASSWORD                        # 3.3
      valueFrom: {secretKeyRef: {name: orion-db, key: password}}
  resources:                                   # 2.1
    requests: {cpu: 100m, memory: 128Mi}
    limits:   {cpu: 500m, memory: 512Mi}
  startupProbe: {...}                          # se roda migração no start
  readinessProbe: {...}                        # pode depender do banco
  livenessProbe:  {...}                        # não pode depender do banco
  securityContext:                             # 3.2, nível de container
    allowPrivilegeEscalation: false
    readOnlyRootFilesystem: true
    capabilities: {drop: ["ALL"]}
```

`runAsNonRoot`, `runAsUser` e `seccompProfile` vão no `securityContext` **do
pod** — os três campos acima não existem lá, e o apiserver recusa o manifesto
com `unknown field` se você copiar o bloco inteiro para o nível errado.

Em prod: `replicas: 2` (2.3), `strategy` com `maxUnavailable: 0` (2.4) e um PDB
com `minAvailable: 1` (2.5).

## 4. Valide antes de entregar

```bash
python3 scripts/validar_manifesto.py manifests/
trivy config manifests/
```

Zero erro nos dois. Aviso que ficar precisa de justificativa escrita no PR.

Se houver cluster alcançável, `kubectl apply --dry-run=server -f manifests/`
pega o que nenhum dos dois pega: campo inexistente, admissão e Pod Security.
