# Resposta à revisão técnica de `source` — verificação achado a achado

**Data:** 2026-08-06. Cada item foi **reproduzido no código** antes de ser
classificado. Onde a revisão acertou, está corrigido; onde superestimou, a
medição está aqui.

## Veredito por achado

| # | achado | veredito | ação |
|---|---|---|---|
| **P0.1** | subset-sum confunde job 0 com sentinela | **ERRO REAL** | corrigido |
| **P0.2** | smoke/escala podem escrever no diretório da campanha | **REAL, em parte já sanado** | guarda que aborta |
| **P1.1** | referências PT com menos de 10 execuções | **REAL** | declarado, não "consertado" |
| **P1.2** | orçamento não é limite rígido | **real, severidade superestimada** | ver abaixo |
| **P1.3** | falhas de worker aceitas em silêncio | **REAL** | pendente |
| **P1.4** | validadores quebrados | **REAL** | corrigidos |
| **P1.5** | calibração pesa instâncias grandes; baseline não atualizada | **REAL** | corrigido |
| **P1.6** | proveniência insuficiente no JSON | **REAL** | pendente |
| **P2.1** | `exact_resplit` é limitado, não exaustivo | **REAL** | documentado |
| **P2.2** | ciclo de vida do kernel; `randint(1,45)` | **REAL** | corrigido o sorteio |
| **P2.4** | `decodes` não conta decodificações | **REAL** | renomeado |
| **P2.5** | `or True` no sampler CEM | **REAL** | corrigido |
| — | `out[j and 0 or 0]` | **REAL** (resíduo inócuo) | removido |

## P0.1 — o único que muda o algoritmo

**Confirmado.** `sums[sm] != 0` servia de guarda de parada enquanto `sums[sm]`
guardava o *identificador do job*, e `0` é um job legítimo:

```
best_subset([0,1], [5,4,3], 9)  ->  ([1], 9)   soma real 4
best_subset([0],   [5,4,3], 5)  ->  ([],  5)   soma real 0
```

**Mas o impacto medido é mais estreito do que a revisão sugere, e isso importa
para decidir o que fazer com o acervo.** Gerando candidatos pelos geradores de
movimento reais em três instâncias:

| instância | candidatos | `work` inconsistente | cobertura quebrada |
|---|---|---|---|
| 110 (n=100) | 1552 | 34 (2,2%) | **0** |
| 121 (n=200) | 2484 | 1018 (41,0%) | **0** |
| 135 (n=200) | 2559 | 102 (4,0%) | **0** |

Dois fatos decidem a leitura:

1. **`S.eval_mk` e `S.eval_detail` calculam por `compose()` + `evaluate()`, nunca
   por `work`.** O objetivo é sempre o objetivo verdadeiro.
2. **A cobertura nunca quebrou** em 6.595 candidatos gerados.

Logo o defeito corrompia o **guia heurístico**, não a solução: `work` é lido em
dois pontos de decisão (`solver_v3.py:98` e `bseo.py:41`), então a busca
explorava uma trajetória diferente da descrita. Isso reconcilia com as 1200
execuções arquivadas terem sido revalidadas com **zero divergências** — pela
revisão e por nós.

A frase da revisão *"pode contaminar silenciosamente uma campanha"* superestima:
toda campanha re-decodifica cada escalonamento e aborta se a permutação não for
bijeção. Uma estrutura inválida faria barulho, não silêncio. O que é justo dizer
— e a revisão diz — é que **o algoritmo executado não era o algoritmo descrito**,
o que basta para corrigir.

**Correção.** Reconstrução com `parent[soma] = (soma_anterior, job)` e `None`
reservado para o estado vazio, mais verificação que levanta exceção (não
`assert`, que `python -O` remove). Verificado: 3000 casos aleatórios passam a
propriedade `sum(tax[j] for j in sub) == total`, e os geradores de movimento
passam a **0 inconsistências** nas mesmas três instâncias.

## Onde a revisão superestimou

**P1.2 — orçamento.** As reproduções citadas usam orçamentos de 0,01 s e 0,10 s,
onde o custo de criar processos domina por construção. Os orçamentos reais vão
de 90 s a 970 s, e o `wall_seconds` gravado nos JSON do smoke fica 3 a 5 segundos
acima do pedido — 1% a 4%, não 100×. O ponto de fundo continua correto e vale
corrigir: o deadline deve ser absoluto e compartilhado, e o overrun deve ser
gravado. Mas não é bloqueador.

**P0.2 — diretórios.** Era real e foi encontrado independentemente nesta sessão:
os dois smokes estavam nos diretórios padrão das campanhas e teriam sido contados
como progresso. Já movidos para `results/smoke/`. Agora há também uma **guarda
que aborta** se `--select smoke` ou `--scale != 1` apontar para o diretório da
campanha. As partes de escrita atômica e `protocol_hash` continuam válidas e
**pendentes**.

## Pendências assumidas

- **P1.3** — pools não exigem `exitcode == 0` nem contagem exata de respostas.
- **P1.6 / P0.2 (parte)** — escrita atômica, manifesto de protocolo e
  `protocol_hash` nos resultados.
- **P2.9** — `campanha_final.py` e a linhagem `solver_v1..v5` deveriam ir para
  `legacy/`.
- **Empacotamento** — `pyproject.toml`, `.gitignore` e primeiro commit.

Nenhuma delas altera resultado; todas afetam auditabilidade. Ficam para a janela
em que o Ryzen estiver livre.

## P1.1 — as referências PT incompletas

Confirmado: **RCPMS 2 instâncias com 9 execuções; IPMTC 3 com 8 e 7 com 9.**
Listadas em `results/pt_reference_incomplete.csv`. Não se sintetiza execução
faltante. A consequência é que nessas 12 o `pt_best` é o melhor de 8 ou 9 contra
o nosso melhor de 10, o que **favorece o nosso método**, e isso precisa aparecer
nas tabelas e no texto.

## Consequência experimental

A correção de P0.1 e de P2.5 **muda o solver**. Portanto:

* a campanha arquivada de 1200 execuções passa a ser explicitamente **a versão
  anterior** — os objetivos continuam válidos e revalidados, mas o algoritmo é
  outro; não misturar com a campanha nova;
* a varredura de constantes foi feita sobre o solver antigo e **deve ser
  refeita** (4,8 h + 4,8 h + 11,6 h);
* os testes de fumaça devem ser refeitos e viram a nova linha de base;
* a função de agregação da varredura também mudou (P1.5: diferenças relativas
  pareadas em vez de médias de makespan bruto), então a comparação anterior não é
  diretamente comparável à nova.
