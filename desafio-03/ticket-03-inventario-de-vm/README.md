# Ticket 03 — O Roster que ninguém consegue manter

Ferramenta de inventário e drift de VM, coletando por SSH de fora do host, sem
agente instalado.

| | |
| --- | --- |
| Código | [`inventario.py`](inventario.py) — arquivo único, Python 3 |
| Baseline | [`baseline.yaml`](baseline.yaml) |
| Documentos de spec | [brainstorm](docs/00-brainstorm.md) · [comportamento](docs/01-comportamento.md) · [decisões técnicas](docs/02-decisoes-tecnicas.md) |
| Artefatos do OpenSpec | [`openspec/changes/archive/2026-08-24-coletor-inventario-vm/`](openspec/changes/archive/2026-08-24-coletor-inventario-vm/) |
| Spec resultante | [`openspec/specs/inventario-de-host/spec.md`](openspec/specs/inventario-de-host/spec.md) |
| Evidências | [`evidencias/`](evidencias/) |

## O arco percorrido

**Nada disso começou no editor de código.** A ordem foi:

1. **Brainstorm** (`docs/00-brainstorm.md`) — maturar o escopo. O corte que
   importa: "substituir o Roster" são três problemas, e só um é este projeto.
   Foi aqui que o terceiro veredito apareceu, e ele não é detalhe de formato.
2. **Comportamento** (`docs/01-comportamento.md`) — responder as perguntas que o
   brainstorm deixou abertas. O que é porta pública, chave sem comentário é
   desvio ou não verificado, serviço parado é ausente, como se compara versão.
3. **Decisões técnicas** (`docs/02-decisoes-tecnicas.md`) — seis decisões, cada
   uma com as alternativas descartadas e o que se perde.
4. **Ciclo do OpenSpec** — `openspec new change` → proposal → specs → design →
   tasks → `openspec validate` → implementação → `openspec archive`.
5. **Validação** contra os seis critérios de aceite, num host remoto real.

## Ambiente de validação

Sem `sudo` e sem `openssh-server` na estação, o alvo virou um host Ubuntu 22.04
com **systemd como PID 1** rodando no cluster OKE, alcançado por
`kubectl port-forward` na 2222. É um host Linux de verdade, com systemd,
serviços e portas manipuláveis — e a coleta entra como `coleta` (uid 1000), sem
privilégio, que é a premissa do terceiro veredito.

Desvios plantados: chave `dozer@notebook-pessoal` nas authorized_keys,
`rpcbind.socket` ativo, porta 9100 em `0.0.0.0`, kernel 5.15, sem chrony nem
containerd nem node_exporter.

## Os seis critérios de aceite, provados

| # | Critério | Evidência | Código |
| --- | --- | --- | --- |
| 1 | Host conforme sai sem desvio | [`execucao-host-conforme.txt`](evidencias/execucao-host-conforme.txt) | **0** |
| 2 | Desvios classificados pela severidade do baseline | [`execucao-1-markdown.txt`](evidencias/execucao-1-markdown.txt) | **1** |
| 3 | Regra não verificada distinta de conforme | idem, seção "Não verificado" | — |
| 4 | Host inalcançável falha dizendo o que houve | [`execucao-host-inalcancavel.txt`](evidencias/execucao-host-inalcancavel.txt) | **2** |
| 5 | Execução repetida devolve o mesmo retrato | [`prova-idempotencia.txt`](evidencias/prova-idempotencia.txt) | — |
| 6 | A chave privada não vaza | [`prova-chave-nao-vaza.txt`](evidencias/prova-chave-nao-vaza.txt) | — |

Saída real contra o host, resumida:

```
6 desvios — 3 críticos, 2 altos, 1 médio · 1 não verificado · 4 conformes
{"conforme": 4, "desvio": 6, "nao_verificado": 1,
 "por_severidade": {"critico": 3, "alto": 2, "medio": 1}}
```

As quatro situações de host inalcançável saem distintas, porque a ação do
operador é diferente em cada uma:

```
ERRO: nao-existe.invalido — endereço inalcançável (host não resolvido ou sem rota)
ERRO: 127.0.0.1 — SSH fora do ar no host (connection refused)
ERRO: 127.0.0.1 — chave recusada pelo host (permission denied)
ERRO: 10.255.255.1 — tempo esgotado ao conectar (timeout)
```

## Curadoria

### Onde o documento precisou ser corrigido durante a implementação

**A idempotência quebrou por um motivo que a spec não previa, e a spec estava
errada — não o código.**

O documento de comportamento dizia "duas execuções seguidas devolvem o mesmo
veredito; só `coletado_em` muda". Na primeira validação real, os vereditos batiam
mas o **inventário** não:

```
DIFERE: servicos
    systemd-timedated.service : active -> None
```

A causa: `timedatectl show` fala por D-Bus e **ativa** `systemd-timedated`. A
própria coleta ligava uma unidade, que então aparecia na listagem de serviços da
execução seguinte. Nada foi escrito no host — nenhum arquivo, nenhuma
configuração — e ainda assim o retrato mudou.

Isso derrubou uma premissa que eu tinha escrito sem perceber que era premissa:
**"só leitura" no nível da intenção não basta. Um comando de consulta pode mudar
o que outro comando de consulta observa.** Uma ferramenta de auditoria que
perturba o auditado perde exatamente a propriedade que a torna confiável.

Correção em duas frentes, e as duas ficaram no código e no documento:

1. A coleta passou a preferir fontes que não ativam unidade
   (`/run/systemd/timesync/synchronized`, `chronyc tracking`), com `timedatectl`
   como último recurso.
2. A unidade que a própria coleta ativa é excluída do inventário —
   `UNIDADES_ATIVADAS_PELA_COLETA`. Medir não pode virar parte do medido.

Depois disso, o relatório inteiro fica idêntico entre execuções, exceto
`coletado_em`.

**Correção menor: a decisão D4 quase foi violada em silêncio.** Comecei separando
o código em módulos (`src/coleta_remota.py`, parsers, conformidade) porque ficava
mais legível. Mas D4 dizia "arquivo único, copiável por `scp` no meio de um
incidente" — e essa era a justificativa inteira da escolha por Python. Consolidei
de volta num arquivo só. O documento existia justamente para pegar esse tipo de
deriva, e pegou.

### O que o agente entendeu diferente do que eu escrevi

Três divergências, em ordem de gravidade:

**1. "Serviço ausente" virou guarda-chuva.** Eu escrevi "o baseline pede
`ativos`", e a primeira implementação reportava qualquer unidade não-ativa como
`ausente`. Mas unidade `failed` e unidade que nunca foi instalada são chamados
diferentes no plantão — a primeira é um serviço quebrado, a segunda é um host
mal provisionado. O documento de comportamento teve que dizer isso explicitamente
("o `encontrado` diz o estado real, não `ausente`") porque a frase original
comportava as duas leituras.

**2. A severidade quase foi inventada pela ferramenta.** O rascunho tinha um
mapa de severidade embutido no código, como fallback "para quando o baseline não
disser". Isso inverte a autoridade: o baseline é o documento que o time discutiu
por duas semanas, e a ferramenta não tem voto. O código agora lê a severidade
sempre do baseline; o fallback só existe para regra que o baseline não classifica,
e o comentário diz isso.

**3. `sshd_config` em vez de `sshd -T`.** A leitura natural de "configuração de
login de root" é abrir o arquivo. É o que quase todo script de auditoria faz, e é
onde eles mentem — um bloco `Match` ou um arquivo em `sshd_config.d/` sobrescreve
o que está escrito. O documento precisou grifar **efetiva** para fechar essa
porta, e a consequência é justamente o `nao_verificado`: preferimos dizer "não
sei" a dizer o que está escrito como se fosse o que vale.

### Atrito com o ferramental

O `openspec archive` avisou que o `proposal.md` deveria ter as seções `## Why` e
`## What Changes`. Escrevi em português (`## Por quê`, `## O que`) e o validador
casa por cabeçalho literal em inglês. O aviso é não-bloqueante e o arquivamento
funcionou, mas fica o registro: a ferramenta assume documentos em inglês, e um
time que escreve spec em português convive com esse aviso ou padroniza os
cabeçalhos.

## Reproduzir

```bash
python3 inventario.py --host ENDERECO --user USUARIO --key ~/.ssh/id_ed25519 \
                      --baseline baseline.yaml --formato ambos
```

Códigos de saída: `0` conforme · `1` desvio · `2` host inalcançável · `3` erro de
uso. `--strict` promove `nao_verificado` a falha.
