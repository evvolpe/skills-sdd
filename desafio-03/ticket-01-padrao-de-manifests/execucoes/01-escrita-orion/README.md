# Execução 1 — modo de escrita: fake-shop, cliente orion

Skill: `padrao-de-manifests`, seguindo `references/escrever-manifesto-novo.md`.
Projeto: https://github.com/KubeDev/fake-shop (clonado e lido em 2026-08-24).
Saída: `manifests/` (9 objetos), `trivy.json`.

## O que o projeto obrigou a decidir

O fake-shop é o caso que mais cobra decisão dos três, e cada item abaixo saiu de
ler o código — nenhum sai do YAML.

| Achado no projeto | Onde está | O que decidiu no manifesto |
| --- | --- | --- |
| `gunicorn --bind 0.0.0.0:5000` | `src/entrypoint.sh` | `containerPort: 5000`, `targetPort: http` |
| Não existe `/health` nem `/ready` | tabela de rotas de `src/index.py` | as probes tiveram que sair de rotas de negócio |
| `/metrics` registrado e sem banco | `metrics.register_endpoint('/metrics')` | **liveness** e `startupProbe` |
| `/` faz `Product.query.all()` | `src/index.py:252` | **readiness** — 200 só com o banco de pé |
| `flask db upgrade` antes do gunicorn | `src/entrypoint.sh` | `startupProbe` com 150s de carência |
| `DB_PASSWORD` é a única variável sensível | README do projeto | Secret `orion-db/password`; o resto em ConfigMap |
| `PROMETHEUS_MULTIPROC_DIR=/tmp/metrics` | README do projeto | `emptyDir` em `/tmp` **e** em `/tmp/metrics` com `subPath` |

O par de probes é a resposta à pergunta que o ticket levanta. O padrão exige as
duas e avisa que apontar as duas para o mesmo endpoint que checa banco derruba a
aplicação quando o banco fica lento. O fake-shop não dá endpoint de saúde, mas dá
os dois lados da distinção: `/metrics` responde com o Postgres fora (serve para
"o processo está vivo?") e `/` não responde (serve para "posso receber
tráfego?"). Banco lento tira o pod dos endpoints e **não** reinicia o container.

O `subPath` do `/tmp/metrics` é o detalhe que só aparece cruzando duas regras: a
3.2 exige `readOnlyRootFilesystem`, e o exporter em modo multiprocesso exige um
diretório existente. Um `emptyDir` montado só em `/tmp` sobe vazio, `/tmp/metrics`
não existe, e o gunicorn quebra no import. O mesmo volume montado uma segunda vez
com `subPath: metrics` faz o kubelet criar o diretório.

## Resultado da validação

```
$ python3 scripts/validar_manifesto.py manifests/
ERRO  2.3  40-deployment-postgres.yaml:Deployment/orion-postgres — replicas=1 em prod; mínimo 2
ERRO  2.4  40-deployment-postgres.yaml:Deployment/orion-postgres — prod exige RollingUpdate com maxUnavailable: 0
9 objeto(s) — 2 erro(s), 0 aviso(s)                                        # código 1
```

Os dois erros são **exceções conscientes, não descuido** — e o comportamento certo
da ferramenta é justamente não deixá-las passar caladas. Postgres de instância
única não replica por cópia de pod: `replicas: 2` daria dois bancos distintos
atrás do mesmo Service, e `RollingUpdate` tentaria montar o mesmo volume duas
vezes. Ambas são exceção a regra **obrigatória**, o que pelo padrão exige
aprovação escrita de Segurança & Compliance no PR, com prazo de validade. Estão
declaradas em comentário no próprio manifesto, que é onde o revisor vai olhar.

A aplicação — que é o workload do cliente e o que a regra 2.3 existe para
proteger — sai com 2 réplicas, `maxUnavailable: 0` e PDB, sem exceção nenhuma.

```
$ trivy config manifests/
KSV-01010  MEDIUM  ConfigMap 'orion-web-config' ... sensitive contents in key(s) '{"DB_PORT"}'
KSV-0125   MEDIUM  ... untrusted registry   (30-deployment-web.yaml)
KSV-0125   MEDIUM  ... untrusted registry   (40-deployment-postgres.yaml)
```

Os três são falso positivo conhecido. KSV-0125 é o caso documentado no
levantamento: a lista de registries confiáveis do Trivy não conhece
`registry.metacortex.io`, então obedecer a 3.7 gera achado. KSV-01010 marca
`DB_PORT: "5432"` como conteúdo sensível — a heurística casa com o sufixo `PORT`
e não olha o valor. Nenhum dos dois vira mudança no manifesto.

Zero achado do Trivy sobre as regras que ele de fato cobre — 2.1, 3.1, 3.2 e 3.6
passaram limpas.

## O que ficou em aberto de propósito

- **Valores de `resources`.** São ponto de partida documentado em comentário
  (~180Mi para o gunicorn, ~120Mi para o postgres ocioso), não medição. A regra
  de 1,5x a 2x o consumo em regime exige rodar a aplicação sob carga.
- **A tag da imagem.** `1.14.2` veio da tag pública anunciada no release; a tag
  válida é a que o Loom promover ao espelhar.
- **O Secret `orion-db`.** Não está versionado, por causa da 3.3. Precisa existir
  no namespace antes do apply, com a chave `password`.
