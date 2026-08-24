# Especificação de comportamento — coletor de inventário e drift

Responde às perguntas que o brainstorm deixou abertas. É o documento contra o
qual os critérios de aceite são conferidos.

## Interface

```
inventario.py --host ENDERECO --user USUARIO --key CAMINHO
              [--baseline baseline.yaml] [--formato json|markdown|ambos]
              [--porta 22] [--timeout 20] [--strict]
```

`--host`, `--user` e `--key` são obrigatórios. `--baseline` assume `baseline.yaml`
no diretório corrente.

## Códigos de saída

| Código | Significado |
| --- | --- |
| 0 | Coleta completa, **nenhum desvio**. Pode haver `nao_verificado`. |
| 1 | Coleta completa, **pelo menos um desvio**. |
| 2 | **Host inalcançável** ou coleta interrompida. Nenhum veredito é emitido. |
| 3 | Erro de uso: argumento faltando, baseline ausente ou inválido. |

`--strict` promove `nao_verificado` a falha: com ele, um host sem desvio mas com
regra não verificada sai com 1. Sem ele, `nao_verificado` não reprova o pipeline
— porque a causa mais comum dele é o usuário da coleta ser comum, que é uma
decisão da plataforma e não um defeito do host.

**2 nunca pode ser confundido com 0.** Host inalcançável não produz relatório de
conformidade; produz mensagem de erro e nada mais.

## Inventário coletado

| Campo | Conteúdo |
| --- | --- |
| `host.endereco` | o endereço usado na conexão, como recebido |
| `host.hostname` | o que o próprio host reporta |
| `host.coletado_em` | instante da coleta, ISO 8601 em UTC com `Z` |
| `so.distribuicao`, `so.versao` | de `/etc/os-release` |
| `kernel.versao` | `uname -r` |
| `servicos[]` | `nome`, `tipo` (`service` ou `socket`), `estado` |
| `swap.habilitado`, `swap.tamanho` | de `/proc/swaps` |
| `portas_em_escuta[]` | `porta`, `bind`, `processo` |
| `chaves_ssh[]` | `identificacao` de cada chave autorizada |
| `ssh.login_de_root` | configuração **efetiva**, `null` se não verificável |
| `ntp.sincronizado`, `ntp.mecanismo` | estado e qual mecanismo |

`servicos` distingue `service` de `socket` porque o baseline proíbe duas unidades
que são socket, e `telnet.socket` não aparece numa listagem só de `.service`.

`portas_em_escuta` traz o `bind` porque "9100 aberta para o mundo" e "9100 só no
endereço interno" são conformidades diferentes.

## Conformidade

Uma entrada por regra do baseline, sempre as mesmas 9, na mesma ordem, com:
`regra`, `esperado`, `encontrado`, `veredito`, e `severidade` quando o veredito é
`desvio` ou `motivo` quando é `nao_verificado`.

As 9 regras: `so.distribuicao`, `so.versao_minima`, `kernel.versao_minima`,
`servicos.ativos`, `servicos.proibidos`, `swap.habilitado`,
`portas_em_escuta.publicas_permitidas`, `portas_em_escuta.somente_rede_interna`,
`chaves_ssh.emitidas_por`, `ssh.login_de_root`, `ntp.sincronizado`.

### As perguntas que o brainstorm deixou abertas, respondidas

**O que é porta pública.** `bind` em `0.0.0.0` ou `::` é pública. Qualquer outro
endereço — `127.0.0.1`, `::1`, ou um IP de interface — não é. Um IP de rede
interna não é tratado como público, e é isso que faz a regra
`somente_rede_interna` ter sentido: a 9100 em `10.0.0.5` é conforme, em `0.0.0.0`
é desvio.

**Chave sem comentário.** É **desvio**, não `nao_verificado`. O arquivo foi lido
com sucesso e a chave está lá; o que falta é a identificação que o baseline exige.
Uma chave que não se pode atribuir a ninguém é exatamente o risco que a regra
existe para pegar. `identificacao` vem como `null` e o `encontrado` diz
`"chave sem identificação"`.

**Serviço instalado mas parado.** O baseline pede `ativos`. Parado não é ativo:
é desvio de `servicos.ativos`, com o `encontrado` dizendo o estado real
(`inactive`, `failed`), não `ausente`. A distinção importa no plantão — unidade
`failed` é chamado diferente de unidade que nunca foi instalada.

**Comparação de versão.** `so.versao_minima` e `kernel.versao_minima` comparam
por componente numérico, não por string: `22.04.5` ≥ `22.04`, e `5.15.0-317` <
`6.5`. Sufixo não numérico é ignorado na comparação.

### Regras de veredito

- `conforme` — a regra foi verificada e o host atende.
- `desvio` — a regra foi verificada e o host não atende. Carrega a `severidade`
  que o **baseline** atribui, nunca uma severidade inventada pela ferramenta.
- `nao_verificado` — o dado não pôde ser lido. Carrega `motivo` em texto curto.

Uma regra cujo insumo não foi coletado é sempre `nao_verificado`, nunca
`conforme` e nunca `desvio`.

## Saída

Dois formatos do **mesmo** dado, e o `--formato ambos` escreve os dois.

- **JSON** — `host`, `inventario`, `conformidade[]`, `resumo`. O `resumo` traz as
  contagens por veredito e, dentro de `por_severidade`, só os desvios.
- **Markdown** — título com hostname e endereço, instante e versão do baseline;
  seção de desvios em tabela ordenada por severidade (crítico → alto → médio);
  seção de não verificados com o motivo; e a lista de conformes em uma linha.

Seção sem conteúdo não é impressa vazia: um host conforme não mostra tabela de
desvios.

## Invariantes

**Só lê.** Nenhum comando da coleta escreve, instala ou altera estado. Duas
execuções seguidas devolvem o mesmo veredito para cada regra; só `coletado_em`
muda. Isso é critério de aceite testável, não intenção.

> **Correção durante a implementação.** A primeira versão desta seção dizia
> apenas "só lê", e a implementação mostrou que isso é mais difícil do que
> parece. `timedatectl` fala por D-Bus e **ativa** `systemd-timedated` — uma
> unidade que então aparecia na listagem de serviços da execução seguinte,
> quebrando a idempotência sem que nada tivesse sido escrito no host. "Só
> leitura" no nível da intenção não basta: um comando de consulta pode mudar o
> que outro comando de consulta observa. A coleta passou a preferir fontes que
> não ativam unidade (`/run/systemd/timesync/synchronized`, `chronyc`), a usar
> `timedatectl` só como último recurso, e a excluir do inventário a unidade que
> a própria coleta ativa. Medir não pode virar parte do medido.

**A chave é credencial.** O conteúdo da chave nunca é lido pelo processo — o
caminho é repassado ao `ssh`, que a usa. Nem o conteúdo nem o caminho aparecem
em saída, log ou mensagem de erro; qualquer mensagem que os contenha é depurada
antes de ser impressa.

## Erro de host inalcançável

Endereço errado, chave recusada, SSH fora do ar e timeout produzem mensagem de
uma linha dizendo o que houve, exit code 2, e **nenhum relatório**. Sem stack
trace. As quatro situações são distinguidas na mensagem, porque a ação do
operador é diferente em cada uma.
