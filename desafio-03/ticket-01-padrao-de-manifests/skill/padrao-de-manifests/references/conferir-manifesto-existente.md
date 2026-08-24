# Conferir manifesto existente

É o uso frequente: no parque se mexe em manifesto pronto o tempo todo. A
diferença para o modo de escrita é que aqui você não escolhe nada — você acha o
que está errado, diz qual regra cada coisa fere, e propõe a correção.

## 1. Rode as duas ferramentas

```bash
python3 scripts/validar_manifesto.py CAMINHO
trivy config DIRETORIO
```

Passe o conjunto inteiro, não um objeto de cada vez: a 1.4 só é verificável
quando o Service e o workload estão na mesma entrada.

## 2. Abra o projeto

O que as ferramentas devolvem é a metade mecânica. A outra metade é se o que
está escrito faz sentido para **aquela** aplicação, e isso exige o projeto na
mão — `regras-que-exigem-ler-o-projeto.md`. Confira nesta ordem:

1. A porta do manifesto é a porta em que o processo escuta?
2. Os endpoints das probes existem? Um deles depende do banco? Qual?
3. As variáveis de ambiente são as que a aplicação lê? **Com o nome certo?**
4. Os valores de `resources` têm relação com o consumo real?

O item 3 é o que mais escapa: variável com nome errado não gera erro em lugar
nenhum — nem no script, nem no Trivy, nem no apply. A aplicação sobe, cai no
default e falha em runtime.

## 3. Escreva a conferência

Uma entrada por achado, agrupada por gravidade, cada uma com quatro coisas: a
regra, o que está no manifesto, por que é problema **nesta** aplicação, e a
correção. Sem as duas do meio a conferência vira lista de lint e o autor não
aprende nada.

Ordem: proibido, obrigatório, recomendado. Dentro de cada nível, primeiro o que
quebra em runtime, depois o que quebra na revisão.

## 4. Feche dizendo o que não dá para saber

Nem toda pendência se resolve no YAML. Liste explicitamente o que ficou em
aberto — o valor de `limits` sem medição, a tag que o Loom promoveu, o Secret que
precisa existir antes do apply — em vez de inventar valor plausível.
