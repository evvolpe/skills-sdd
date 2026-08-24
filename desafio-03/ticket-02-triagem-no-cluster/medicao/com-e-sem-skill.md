# A skill melhora o resultado ou só custa token?

Dois casos, cada um rodado duas vezes em sessão limpa com o **mesmo prompt**. O
braço "sem" roda com `--disallowed-tools Skill`; tudo o mais é idêntico. Números
extraídos do `result` do transcript (`caso-*-{sem,com}.json`).

Os dois casos deram respostas **opostas**, e é isso que responde a pergunta.

## Caso A — triagem do Chamado 3 (503 no nyx-stg)

Ambos os braços receberam o mesmo dump do cluster em arquivos
(`dump-nyx-stg/`) — o acesso ao cluster foi tirado da equação de propósito, para
medir o método e não a permissão.

| | sem skill | com skill |
| --- | --- | --- |
| Chamadas de ferramenta | 7 | 24 |
| Custo | US$ 0,206 | US$ 0,508 |
| Tempo | 45 s | 116 s |
| Turnos | 8 | 25 |
| Causa encontrada | ✅ seletor `nyx-api` ≠ rótulo `nyxapi` | ✅ a mesma |

**A skill custou 2,5x mais e 2,6x o tempo, e não melhorou nada.** As duas
respostas apontam a mesma causa, com a mesma evidência (o Endpoints sem
`subsets`, contrastado com o do `nyx-postgres`), e as duas até acertaram a
armadilha do campo ausente.

Não é falha da skill: é que **esse diagnóstico é Kubernetes de manual**. Seletor
que não casa com rótulo é conhecimento público, o modelo já tem, e num dump de
388 linhas ele acha em 7 chamadas. A skill cobrou o carregamento do corpo, de
dois arquivos de referência e a disciplina de percorrer os passos em ordem — tudo
isso para chegar onde o modelo já chegava sozinho.

## Caso B — conferir o manifesto barrado do nyx

| | sem skill | com skill |
| --- | --- | --- |
| Chamadas de ferramenta | 6 | 18 |
| Custo | US$ 0,222 | US$ 0,554 |
| Tempo | 65 s | 139 s |
| Turnos | 7 | 19 |

Achados, item a item:

| Achado | sem | com |
| --- | --- | --- |
| `DATABASE_URL` não é lida pelo kube-news | ✅ | ✅ |
| Seletor do Service não casa com o rótulo | ✅ | ✅ |
| Senha em texto puro | ✅ | ✅ |
| Faltam as probes, e o projeto expõe `/health` e `/ready` | ✅ | ✅ |
| Faltam os quatro rótulos do padrão | ✅ | ✅ |
| `:latest`, `replicas: 1`, sem `resources` | ✅ | ✅ |
| **`automountServiceAccountToken: false` (3.4)** | ❌ | ✅ |
| **PodDisruptionBudget (2.5)** | ❌ | ✅ |
| **Rodou `trivy config` e o validador** | ❌ | ✅ |
| **`/ready` e `/health` não consultam o banco** | ❌ **errou** | ✅ |

Os dois últimos são os que importam.

O braço **sem** skill não só deixou de notar a nuance das probes — ele **afirmou o
contrário**: "sem readiness, o Service manda tráfego para pods que ainda não
conectaram [ao banco]". Isso é falso para o kube-news: `/ready` é um relógio em
memória e aprova com o Postgres fora. A frase está certa em geral e errada nesta
aplicação, que é exatamente o tipo de erro que uma revisão de manifesto produz
quando ninguém abre o projeto.

E as duas regras que ele perdeu não são obscuras: a 3.4 é **obrigatória desde
2026-07-29**, e é o tipo de coisa que só existe porque a Metacortex decidiu — não
há como o modelo saber de fora.

## A conclusão que os dois casos juntos dão

**A skill se paga quando o conhecimento é da casa; não se paga quando o
conhecimento é do Kubernetes.**

- Triagem de seletor quebrado é Kubernetes público. O modelo já sabe. A skill
  cobra 2,5x pelo mesmo resultado.
- O Padrão de Manifests é decisão interna com data de revisão. O modelo não tem
  como saber, e sem a skill ele entrega uma revisão que parece completa e deixa
  passar uma regra obrigatória.

Isso não me faz apagar a skill de triagem, por três motivos que a medição não
captura:

1. **O ganho dela não é achar a causa, é a ordem e a parada.** O valor está em
   não aplicar correção, em cruzar duas fontes em vez de aprofundar numa só, e em
   parar na causa. Um dump de 388 linhas não exercita nada disso.
2. **O caso medido é o fácil dos três.** No Chamado 1, log e evento não levam a
   lugar nenhum — a triagem por hábito trava, e é lá que a ordem do método paga.
3. **Ela padroniza pessoas, não só o modelo.** O Dozer começa pelos eventos e o
   Tank pelos logs; o custo que a Trinity quer eliminar é o da divergência entre
   plantonistas, e esse não aparece em US$ por invocação.

O que a medição **muda** é o desenho: a skill de triagem precisa ficar mais
barata de carregar. O corpo dela é 20 linhas mas ela puxou dois arquivos de
referência num caso que precisava de zero. Próximo passo seria fundir as quatro
armadilhas de leitura no corpo e deixar em `references/` só os três roteiros de
sintoma — trocando ~10 linhas de corpo por uma leitura de arquivo a menos na
maioria das invocações.
