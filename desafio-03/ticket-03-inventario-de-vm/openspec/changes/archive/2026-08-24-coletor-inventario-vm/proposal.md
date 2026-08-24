# Coletor de inventário e drift de VM

## Por quê

O Roster é uma página que o Mouse mantém à mão desde quando o parque tinha trinta
hosts. Ela envelheceu: host que mudou de papel, agente instalado numa madrugada
de incidente e nunca registrado, chave SSH que entrou para desbloquear alguém e
ficou. Quando o Seraph pergunta quantas VMs estão fora do padrão, a resposta
honesta é "não sei".

Este é o primeiro pedaço da substituição: responder com precisão a pergunta
menor — **este host está no padrão?** — de forma que a pergunta maior seja a soma
de N respostas dessas.

## O que

Uma ferramenta de linha de comando que roda na estação de quem opera, recebe
endereço, usuário e chave privada de uma VM, entra por SSH, levanta o retrato
real daquele host e o compara com o `baseline.yaml` versionado pelo time,
apontando cada desvio e sua severidade.

Ela roda de fora porque **não existe agente instalado nas VMs do parque e ninguém
vai instalar um só para isso**. O que existe em toda VM é acesso por chave.

Saída em dois formatos do mesmo dado: JSON, porque o Roster vai consumir isso
automaticamente quando existir; e Markdown, porque o plantão vai ler no terminal
às três da manhã.

## Vereditos

Três, não dois: `conforme`, `desvio` (com a severidade que o baseline atribui) e
`nao_verificado`. O terceiro existe porque a coleta entra com usuário comum e
parte do que o baseline pede só se lê com privilégio. Reportar isso como conforme
seria mentira; abortar a execução inteira por causa disso seria inútil.

## Invariantes

1. **Só lê.** Nada é instalado, escrito ou corrigido do outro lado da conexão.
   Duas execuções seguidas devolvem o mesmo veredito para cada regra, mudando
   entre elas apenas o instante da coleta.
2. **A chave privada é credencial.** Não aparece na saída, nem no log, nem em
   mensagem de erro.

## Fora de escopo

- Corrigir o desvio. A ferramenta que audita não é a que muda.
- Varrer o parque inteiro, guardar histórico, descobrir hosts. São os pedaços
  seguintes, e todos dependem de a saída ser consumível por máquina — que é o que
  este pedaço entrega.
- Rodar como root. O usuário comum é premissa, não limitação a contornar.

## Critérios de aceite

1. Host conforme sai sem desvio e com código 0.
2. Host com desvios sai com cada um classificado pela severidade do baseline, e
   com código 1.
3. Regra que não pôde ser verificada aparece como `nao_verificado` com motivo,
   distinta de conforme.
4. Host inalcançável — endereço errado, chave recusada, SSH fora do ar — falha
   com mensagem que diz o que houve, sem stack trace cru, com código 2, e sem
   ser confundido com host conforme.
5. Execução repetida devolve o mesmo retrato, exceto o instante da coleta.
6. A chave privada não aparece em nenhuma das saídas acima.
