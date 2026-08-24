# As quatro regras que não saem do YAML

Nenhuma ferramenta responde estas quatro. Abra o projeto antes de decidir.

1. **Porta** — `containerPort` e `targetPort` têm que bater com a porta em que o
   processo escuta.
2. **Probes (2.2)** — quais endpoints a aplicação expõe, e qual deles serve para
   readiness e qual para liveness.
3. **Valores de resources (2.1)** — `limits` de memória entre 1,5x e 2x o consumo
   observado em regime.
4. **Destino do segredo (3.3)** — quais variáveis a aplicação lê, e qual Secret e
   chave substituem o valor em texto puro.

## Onde procurar cada uma

| Pergunta | Onde a resposta costuma estar |
| --- | --- |
| Em que porta escuta? | `app.listen(...)`, `--bind`, `EXPOSE` no Dockerfile, `app.run(port=)` |
| Que endpoints existem? | tabela de rotas: `@app.route`, `router.get`, `app.use` |
| O endpoint checa banco? | o corpo da rota — se consulta modelo/ORM, checa banco |
| Que variáveis lê? | `os.getenv`, `process.env`, e o README |
| O que roda antes de servir? | `entrypoint.sh`, `command`, `CMD` — migração no start muda a probe |

## A decisão de probe, em uma regra

Readiness responde "posso receber tráfego?" e **pode** depender do banco.
Liveness responde "o processo está vivo?" e **não pode** depender do banco — se
depender, banco lento vira reinício em massa e o reinício não conserta banco.

Quando não existe endpoint de saúde, em ordem de preferência:

1. Uma rota que já existe e não toca dependência externa, para a liveness.
2. Uma rota que toca o banco, para a readiness.
3. `tcpSocket` na porta do processo, para a liveness, se não houver rota barata.
4. Nunca as duas no mesmo endpoint que consulta banco.

Aplicação que roda migração antes de servir precisa de `startupProbe`, senão a
liveness mata o container no meio da migração.

## Os três projetos do parque

Levantado lendo o código, em 2026-08-24. Confira antes de usar: o projeto muda.

### kube-news — cliente nyx

- Node/Express, `src/server.js:81` → `app.listen(8080)`. **Porta 8080.**
- `src/system-life.js`: `/ready` e `/health`. **Nenhum dos dois consulta o banco** —
  `/ready` é um relógio em memória e `/health` devolve `{state, machine}`. Servem
  para liveness; para readiness são otimistas: dizem "pronto" com o Postgres fora.
- `/metrics` via `express-prom-bundle`.
- Variáveis (`src/models/post.js`): `DB_HOST`, `DB_PORT`, `DB_DATABASE`,
  `DB_USERNAME`, `DB_PASSWORD`, `DB_SSL_REQUIRE`.
- **Não existe `DATABASE_URL` no projeto.** Manifesto que injeta essa variável não
  configura nada: a aplicação cai nos defaults e tenta `localhost`.

### fake-shop — cliente orion

- Flask sob gunicorn, `src/entrypoint.sh` → `--bind 0.0.0.0:5000`. **Porta 5000.**
- **Não expõe `/health` nem `/ready`.** Existe `/metrics`
  (`metrics.register_endpoint('/metrics')`), que não toca o banco, e `/`, que faz
  `Product.query.all()` e toca. Liveness em `/metrics`, readiness em `/`.
- `entrypoint.sh` roda `flask db upgrade` **antes** do gunicorn: o processo não
  abre a porta enquanto a migração não termina. Exige `startupProbe`.
- Variáveis: `DB_HOST`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`, `DB_PORT`,
  `FLASK_APP=index.py`, `PROMETHEUS_MULTIPROC_DIR=/tmp/metrics`.
- `PROMETHEUS_MULTIPROC_DIR` precisa de diretório **existente e gravável**. Com
  `readOnlyRootFilesystem: true` (3.2), monte um `emptyDir` em `/tmp` e o mesmo
  volume outra vez em `/tmp/metrics` com `subPath: metrics` — o subPath cria o
  diretório, um `emptyDir` só em `/tmp` sobe vazio e o gunicorn quebra.

### encontros-tech — cliente helio

Flask com PostgreSQL, o mais novo do parque. Levante porta, rotas e variáveis
pelo mesmo roteiro da tabela acima antes de escrever o manifesto.
