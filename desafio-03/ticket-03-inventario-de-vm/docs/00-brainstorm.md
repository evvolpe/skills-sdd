# Brainstorm — maturação do escopo

Anotações da conversa com a Sati antes de existir qualquer documento formal. O
que interessa aqui é o que foi **cortado** e por quê.

## O pedido cru

"Substituir o Roster manual." Isso é grande demais para virar tarefa. O Roster
manual falha em três coisas diferentes, e só uma delas é o primeiro pedaço:

1. Ninguém sabe o retrato real de um host → **é este projeto**.
2. Ninguém sabe o retrato do parque inteiro → precisa de agregação e de um lugar
   para guardar. Depois.
3. Ninguém sabe o que mudou desde ontem → precisa de histórico. Depois.

O corte é 1. A pergunta que a ferramenta responde é "**este** host está no
padrão?", não "quantas VMs estão fora do padrão". A segunda pergunta é a da
Sati e do Seraph, e ela se responde rodando a primeira N vezes e somando — o que
só funciona se a saída for consumível por máquina, e é por isso que o JSON não é
opcional.

## O que está fora, e por quê

| Fora | Motivo |
| --- | --- |
| Corrigir o desvio | A ferramenta que audita não é a que muda. Um binário que faz as duas coisas vira aquele que ninguém deixa rodar em prod. |
| Instalar agente | Não existe agente nas VMs do parque e ninguém vai instalar um. O que existe em toda VM é acesso por chave. |
| Varrer o parque inteiro | Precisa de lista de hosts, paralelismo e um lugar para guardar. É o segundo pedaço. |
| Guardar histórico | Idem. Hoje o consumidor do JSON é quem guarda. |
| Descobrir hosts | O inventário de endereços é problema do Construct. |
| Rodar como root | O usuário da coleta é comum. Aceitar isso é o que produz o terceiro veredito. |

## A decisão que quase passou batido

A primeira versão do escopo tinha **dois** vereditos: conforme e desvio. Foi a
Trinity que apontou o buraco — a coleta entra com usuário comum, e
`PermitRootLogin` efetivo só se lê com `sshd -T`, que pede privilégio.

Com dois vereditos só existem duas saídas ruins:

- reportar como **conforme** o que não foi lido → o relatório mente, e mente
  justamente na regra de segurança;
- **abortar** a execução inteira → o operador perde as outras 8 regras por causa
  de 1.

O terceiro veredito, `nao_verificado`, não é um detalhe de formato: é o que
permite a ferramenta ser honesta e útil ao mesmo tempo. Ele carrega **motivo**,
porque "não verificado" sem explicação é indistinguível de bug.

## O que faz a ferramenta ser confiável

Duas propriedades, e nenhuma das duas é sobre a qualidade da coleta:

1. **Ela só lê.** Duas execuções seguidas devolvem o mesmo veredito para cada
   regra. Se alguém desconfiar que a auditoria mexeu no host, a auditoria acabou.
2. **A chave é credencial.** Não aparece na saída, no log, nem em mensagem de
   erro. Um relatório de conformidade vai por e-mail, entra em ticket e é colado
   em canal de chat.

## Perguntas que ficaram abertas para a spec

- O que é "porta pública"? `0.0.0.0` é óbvio; e `::`? E uma porta em `10.x`?
- Uma chave sem comentário é desvio ou não verificado?
- Se `chrony` está instalado mas parado, é ausente ou é desvio diferente?
- Exit code: `nao_verificado` sozinho reprova o pipeline?
