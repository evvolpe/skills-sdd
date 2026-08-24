# Ticket 01 — O padrão do Seraph que ninguém abre

Skill que empacota o Padrão de Manifests da Metacortex, com o mecânico virando
script e o que exige ler o projeto virando instrução.

| | |
| --- | --- |
| Skill | [`skill/padrao-de-manifests/`](skill/padrao-de-manifests/) |
| Medição do Trivy | [`levantamento/01-cobertura-do-trivy.md`](levantamento/01-cobertura-do-trivy.md) |
| Execução 1 — escrever | [`execucoes/01-escrita-orion/`](execucoes/01-escrita-orion/) — fake-shop, 9 objetos |
| Execução 2 — conferir | [`execucoes/02-conferencia-nyx/`](execucoes/02-conferencia-nyx/) — 13 violações |
| Padrão (anexo) | [`Desafio 03 - Anexo - Padrao de Manifests da Metacortex.md`](Desafio%2003%20-%20Anexo%20-%20Padrao%20de%20Manifests%20da%20Metacortex.md) |

## Origem — de qual fluxo ela nasceu

A skill não foi escrita a partir do padrão. Foi escrita a partir de um fluxo
rodado à mão, nesta ordem:

1. **Medi o Trivy antes de escrever qualquer linha.** Rodei `trivy config` sobre o
   manifesto barrado (18 achados) e depois sobre uma sonda escrita só para
   exercitar as regras que o manifesto barrado não viola. Sem a segunda execução,
   a conclusão sobre 3.3, 3.4, 3.5, 2.2, 2.3 e 2.4 seria suposição. Resultado:
   **4 regras cobertas de 19**, todas no Bloco 3.
2. **Rodei o modo de escrita à mão**, clonando o fake-shop e levantando porta,
   rotas, variáveis e o que roda no start. Foi aí que apareceram a decisão de
   probe sem endpoint de saúde e o `subPath` do `PROMETHEUS_MULTIPROC_DIR`.
3. **Rodei o modo de conferência à mão**, clonando o kube-news para decidir se as
   probes ausentes tinham para onde apontar. Foi aí que apareceu o achado que
   nenhuma ferramenta pega: o manifesto injeta `DATABASE_URL`, e o kube-news não
   lê essa variável em lugar nenhum.
4. **Só então empacotei**, com a skill `skill-writing` da biblioteca interna como
   checklist de autoria — corpo curto, um padrão por critério, constante numérica
   comentada, script devolvendo veredito em vez de stack trace.
5. **Reexecutei os dois modos pela skill**, gerando os artefatos em `execucoes/`.

O que os passos 2 e 3 mudaram no desenho: eu tinha assumido que a divisão seria
"Bloco 1 e 2 no script, Bloco 3 no Trivy". Errado nos dois lados. O Trivy cobre
metade do Bloco 3 e ignora a regra mais perigosa dele (3.3, segredo em texto
puro). E metade da 2.2 é mecânica (a probe existe?) enquanto a outra metade não
sai do YAML de jeito nenhum (o endpoint existe? checa banco?).

## Curadoria

### A linha entre script e instrução

Uma pergunta só: **dá para responder olhando apenas o YAML?**

- **Dá, e o Trivy já faz** → não reimplementa, chama: 2.1, 3.1, 3.2, 3.6.
- **Dá, e é específico da casa** → `scripts/validar_manifesto.py`: 1.1, 1.2, 1.3,
  1.4, 1.5, 1.6, 2.2 (existência), 2.3, 2.4, 2.5, 3.3, 3.4, 3.5, 3.7.
- **Não dá** → instrução: porta, semântica das probes, valores de `resources`,
  qual tag, para onde o segredo aponta, quanto tempo drenar.

O script tem 15 regras e **não** tem as 4 do Trivy — de propósito. Ele imprime no
fim quais regras não conferiu e de quem elas são, para ninguém confundir "passou
no script" com "está no padrão".

### O que ficou no corpo

22 linhas. Só o que o agente não teria feito sozinho: rodar as **duas**
ferramentas (a tentação é rodar uma), ignorar KSV-0125 no registry do parque, e
não responder porta/probe/resources/segredo sem abrir o projeto. O resto é ponteiro.

### O que virou arquivo consultado sob demanda

| Arquivo | Por que não está no corpo |
| --- | --- |
| `regras-que-exigem-ler-o-projeto.md` | 74 linhas, com os fatos levantados dos três projetos. Só serve depois que a ferramenta já rodou. |
| `escrever-manifesto-novo.md` | Metade das invocações é conferência e nunca abre este arquivo. |
| `conferir-manifesto-existente.md` | Idem, ao contrário. |
| `padrao-completo.md` | 233 linhas. Só é preciso quando alguém contesta a regra e quer o texto literal. Leva sumário no topo. |

### O que decidi não empacotar

**O Bloco 4 inteiro** — as 8 seções de vocabulário. É material de onboarding para
gente; a skill é carregada por um agente que já sabe o que é um Deployment.
Empacotá-lo custaria ~1.200 tokens em toda invocação para ensinar o que o modelo
já sabe. Dois fatos de lá não são vocabulário e sim armadilha de diagnóstico
(`CrashLoopBackOff` com fase `Running`; o campo de endereços do Endpoints que
some em vez de vir vazio) — esses migraram para a skill de triagem do Ticket 02,
onde são usados. Curadoria é mover, não só cortar.

**A correção automática.** A skill diagnostica e propõe; não reescreve o
manifesto do usuário sozinha. Manifesto é infraestrutura de cliente.

**Os valores de `resources`.** Tentei e desisti: qualquer default que eu
embutisse viraria número que ninguém revisa. A skill obriga a declarar e manda
comentar de onde veio o valor.

### Permissões que a skill pede

`allowed-tools: Read, Write, Edit, Bash, Grep, Glob`

- **Read, Grep, Glob** — ler o manifesto e o projeto. É o núcleo dos dois modos.
- **Bash** — rodar `validar_manifesto.py` e `trivy config`. Sem isso a skill vira
  um documento e o agente volta a conferir regra por regra no olho.
- **Write, Edit** — escrever os manifests no modo de escrita.

**Não pede** acesso a cluster. Nem `kubectl`, nem MCP de Kubernetes. A skill
trabalha sobre arquivo; o que precisa de cluster (`--dry-run=server`) está
sugerido no texto como passo opcional de quem tiver acesso, não como dependência.
É o que a mantém fora do território da skill de triagem — a separação que o
Ticket 02 mede na matriz de roteamento.

## Resultado das duas execuções

| | Escrita (orion) | Conferência (nyx) |
| --- | --- | --- |
| Validador | 2 erros — exceções conscientes do Postgres, declaradas | 11 erros, 3 avisos |
| Trivy | 3 achados, todos falso positivo conhecido | 18 achados |
| Depois da correção | — | 0 erro no validador, 2 falso positivo no Trivy |

Os dois achados que **nenhuma ferramenta pegou** e que só saíram de ler o projeto:

1. `DATABASE_URL` não existe no kube-news — o manifesto vaza a senha de produção
   **e** não configura banco nenhum.
2. `/ready` e `/health` do kube-news não consultam o Postgres — o que torna a
   liveness em `/health` correta e a readiness em `/ready` otimista.

## Reproduzir

```bash
python3 skill/padrao-de-manifests/scripts/validar_manifesto.py execucoes/01-escrita-orion/manifests/
trivy config execucoes/01-escrita-orion/manifests/
```
