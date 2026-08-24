# Decisões técnicas

O que a ferramenta não carrega sozinha. Cada decisão traz as alternativas
descartadas, porque quem pegar o código daqui a um ano vai perguntar por quê e o
commit não responde.

---

## D1 — Como a ferramenta conversa com o host remoto

**Decisão: subprocesso do binário `ssh` do sistema.**

O `ssh` do OpenSSH já resolve, e bem, tudo o que uma biblioteca teria que
reimplementar: `~/.ssh/config`, `known_hosts`, `ProxyJump`, agente, chave com
passphrase, algoritmos negociados. E — o que decide — **o processo Python nunca
toca no conteúdo da chave privada**. Ele passa um caminho; quem lê o arquivo é o
`ssh`. Um invariante que a linguagem garante é melhor que um que o programador
promete.

**Descartado: paramiko.** É a escolha óbvia em Python e seria melhor em
tipagem e tratamento de erro. Mas exige `pip install`, e **a máquina de
referência de quem opera não tem pip** (`python3 -m pip` → `No module named pip`).
Uma ferramenta de auditoria que começa pedindo para instalar dependência não roda
no dia do incidente. Além disso, paramiko carregaria a chave para dentro do
processo, o que enfraquece o segundo invariante.

**Descartado: fabric.** paramiko com mais camadas — herda o problema da
dependência e acrescenta abstração que não se paga para nove comandos de leitura.

**O que se perde:** o erro do `ssh` chega como texto em stderr, e distinguir
"chave recusada" de "host fora do ar" vira casamento de string. Aceito, e o
código isola isso em um único ponto.

---

## D2 — Uma sessão SSH, não nove

**Decisão: uma conexão, um script composto, saída delimitada por marcadores.**

A coleta manda um único script pelo stdin do `ssh` e lê a resposta inteira,
separando os blocos por marcadores `###CAMPO###`.

Duas razões, e a segunda é a que importa. A primeira é custo: nove conexões são
nove handshakes. A segunda é **atomicidade do retrato** — nove conexões colhem
nove instantes diferentes, e um serviço que cai no meio aparece ativo numa regra
e ausente em outra. O relatório passa a descrever um host que nunca existiu.

**Descartado: um comando por campo.** Mais fácil de depurar, e o erro fica
localizado. Perde a atomicidade e multiplica a latência por nove.

**Descartado: multiplexação com `ControlMaster`.** Teria os dois benefícios, mas
cria socket de controle no disco da estação e deixa conexão viva depois do fim do
processo. Estado persistente numa ferramenta que se vende como "só lê" é dívida
que não vale a economia.

**O que se perde:** um comando que falha no meio do script pode contaminar o
bloco seguinte. Mitigado por marcador explícito e por cada bloco ser lido de
forma independente — bloco ausente vira `nao_verificado`, não erro global.

---

## D3 — O que acontece quando um dado não pode ser coletado

**Decisão: o dado vira `null`, a regra vira `nao_verificado` com motivo, e a
execução continua.**

Cada bloco da coleta é independente. Se `sshd -T` sai com erro por falta de
privilégio, o campo `ssh.login_de_root` fica `null` e a regra correspondente sai
com `veredito: nao_verificado` e
`motivo: "exige privilegio que o usuario da coleta nao tem"`. As outras oito
regras saem normalmente.

**Descartado: abortar.** Perder oito regras por causa de uma é inútil, e joga no
operador a decisão de rodar de novo com sudo — que ele não tem.

**Descartado: assumir o valor do arquivo `sshd_config`.** É o que quase todo
script de auditoria faz, e é onde eles mentem: o arquivo pode dizer
`PermitRootLogin no` e um `Match` mais abaixo, ou um arquivo em
`sshd_config.d/`, sobrescrever. O baseline pede a configuração **efetiva**.
Reportar o que está escrito como se fosse o que vale é pior que dizer "não sei".

---

## D4 — Linguagem e dependências

**Decisão: Python 3, biblioteca padrão, arquivo único. Única dependência externa:
PyYAML, para ler o baseline.**

Python 3 está em toda estação do time e não tem passo de build; o arquivo único
se copia por `scp` no meio de um incidente. PyYAML é a única exceção, e é
inevitável: o baseline é YAML versionado pelo time e escrever um parser de YAML à
mão é trocar uma dependência por uma classe de bug.

Quando o PyYAML falta, a ferramenta **não** solta `ImportError`: imprime
`INDISPONIVEL: PyYAML não instalado` com o comando de instalação, e sai com 3.

**Descartado: Go.** Binário único sem runtime, ótimo para distribuir no parque.
Mas exige toolchain e passo de compilação para cada mudança, e o time que mantém
isso é de infraestrutura — a barreira de contribuição sobe.

**Descartado: shell puro.** Roda em qualquer lugar e seria o mais leve. Mas
montar JSON aninhado em `bash` sem `jq` é sofrimento, e comparar versão por
componente em shell é onde nascem os bugs sutis de auditoria.

---

## D5 — Códigos de saída

**Decisão: 0 conforme, 1 desvio, 2 host inalcançável, 3 erro de uso.**

O requisito operacional é que **host inalcançável nunca seja confundido com host
conforme**. Separar 2 de 0 e de 1 é o que garante isso: um `for` sobre o parque
distingue "reprovou" de "não consegui olhar", que são chamados diferentes.

`nao_verificado` sozinho **não** reprova. A causa mais comum dele é a decisão da
plataforma de coletar com usuário comum — reprovar por isso quebraria todo
pipeline no primeiro dia e ensinaria o time a ignorar o código de saída. Quem
quiser o rigor tem `--strict`.

**Descartado: 0/1 apenas.** Cabe em `if`, mas apaga a distinção que o requisito
pede.

**Descartado: código por severidade** (2 para crítico, 3 para alto...). Parece
informativo e não é: o processo já devolve o detalhe no JSON, e código de saída
com semântica rica é o tipo de coisa que ninguém lembra de consultar.

---

## D6 — Como a chave privada é protegida

**Decisão: o processo nunca lê o arquivo da chave, e toda saída passa por um
depurador antes de ser impressa.**

Duas camadas. A primeira é estrutural (D1): o conteúdo nunca entra no processo,
então não há o que vazar. A segunda é defensiva: toda mensagem de erro — que vem
do `ssh` e não é controlada por nós — passa por uma função que substitui o
caminho da chave por `<chave>` e corta qualquer linha que contenha
`PRIVATE KEY`.

**Descartado: confiar só na primeira camada.** Basta alguém acrescentar um
`--verbose` que repasse o comando montado para o caminho vazar em log. A segunda
camada custa dez linhas.

**Descartado: ler a chave e passar por stdin.** Daria controle sobre o formato do
erro. Coloca a credencial na memória do processo e no `argv`/pipe — exatamente o
que se quer evitar.
