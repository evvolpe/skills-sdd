# Tarefas

## 1. Esqueleto e contrato de saída

- [x] 1.1 CLI com `--host`, `--user`, `--key`, `--baseline`, `--formato`, `--porta`, `--timeout`, `--strict`
- [x] 1.2 Carregar e validar o `baseline.yaml`; PyYAML ausente → `INDISPONIVEL:` e código 3
- [x] 1.3 Função de depuração de saída (caminho da chave → `<chave>`, suprimir `PRIVATE KEY`)

## 2. Coleta

- [x] 2.1 Script remoto único com marcadores `###CAMPO###`, só comandos de leitura
- [x] 2.2 Executar via subprocesso `ssh` com `BatchMode=yes` e timeout
- [x] 2.3 Classificar falha de conexão em quatro casos e sair com código 2
- [x] 2.4 Fatiar a resposta por marcador; bloco ausente ou vazio vira `None`

## 3. Normalização do inventário

- [x] 3.1 `so`, `kernel`, `hostname`, `coletado_em` em UTC com `Z`
- [x] 3.2 `servicos[]` com `tipo` derivado do sufixo da unidade
- [x] 3.3 `swap` de `/proc/swaps`, com tamanho legível
- [x] 3.4 `portas_em_escuta[]` com `porta`, `bind` e `processo`
- [x] 3.5 `chaves_ssh[]` com `identificacao`; chave sem comentário → `None`
- [x] 3.6 `ssh.login_de_root` efetivo; sem privilégio → `None`
- [x] 3.7 `ntp` com `sincronizado` e `mecanismo`

## 4. Conformidade

- [x] 4.1 Comparação de versão por componente numérico
- [x] 4.2 As 9 regras, sempre na mesma ordem
- [x] 4.3 Severidade lida do baseline, nunca decidida pela ferramenta
- [x] 4.4 `nao_verificado` com motivo para insumo ausente
- [x] 4.5 `resumo` com contagens e `por_severidade` só de desvios

## 5. Saída

- [x] 5.1 JSON no formato do anexo
- [x] 5.2 Markdown com desvios ordenados por severidade; seção vazia não é impressa
- [x] 5.3 `--formato ambos`

## 6. Validação contra os critérios de aceite

- [x] 6.1 Host com desvios: cada um com a severidade do baseline, código 1
- [x] 6.2 Regra não verificada aparece distinta de conforme
- [x] 6.3 Host inalcançável: quatro mensagens distintas, código 2, sem stack trace
- [x] 6.4 Duas execuções seguidas: mesmo veredito, só `coletado_em` muda
- [x] 6.5 A chave não aparece em nenhuma saída
- [x] 6.6 Host conforme sai com código 0
