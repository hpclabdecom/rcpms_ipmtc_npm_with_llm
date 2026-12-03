# Revisão técnica da pasta `source`

**Data da revisão:** 2026-08-06  
**Escopo:** correção algorítmica, aderência à formulação de Pesquisa Operacional, protocolo experimental, robustez, reprodutibilidade, desempenho e qualidade do Python/C.  
**Artefatos teóricos consultados:** `README.md`, `papers_thesis/paperPT.pdf` (definições de SSP/IPMTC/RCPMS e GPCA), `papers_thesis/paper2022_brkga.pdf` (formulação e semântica do RCPMS), além dos comentários e notas de projeto referenciados pelo código.

## 1. Parecer executivo

O núcleo científico tem boas ideias e algumas salvaguardas acima da média para código de pesquisa: os avaliadores são independentes dos solvers; a recorrência de cortes do IPMTC está isolada; o kernel C é confrontado com o port Python; as campanhas são organizadas por run; e existe uma tentativa explícita de separar calibração, smoke tests e campanha final.

Os avaliadores centrais também resistiram aos testes desta revisão:

- o avaliador Python do RCPMS coincidiu com o executável C++ em **40 escalonamentos aleatórios**;
- o GPCA Python do IPMTC coincidiu com o executável C++ em **40 escalonamentos aleatórios**;
- o kernel C do IPMTC passou o self-test em uma instância IPMTC-II e terminou em ótimo local de Or-opt/2-opt em **100 sequências aleatórias**;
- `L_struct = min(C0, L1)` não excedeu o ótimo global em **24 instâncias pequenas enumeradas exaustivamente**, e `C0` coincidiu com a enumeração exata do regime não fragmentado;
- após corrigir apenas em memória o sufixo de arquivo usado por `rcpms_final_validate.py`, os **1200 resultados arquivados do RCPMS** foram reavaliados sem divergência;
- os testes de propriedades existentes do IPMTC, do particionamento RCPMS e do split de treinamento passaram.

Apesar disso, **não recomendo iniciar nem publicar uma nova campanha com o código exatamente como está**. Há um defeito reproduzível no subset-sum usado pelo solver final RCPMS, risco real de mistura de protocolos durante retomada, orçamento de tempo não estritamente respeitado, referências PT com menos de dez runs e scripts de validação que hoje não executam no layout atual. Esses pontos afetam diretamente a auditabilidade científica.

### Prioridades

| prioridade | quantidade | interpretação |
|---|---:|---|
| P0 - crítico | 2 | pode alterar o algoritmo ou contaminar silenciosamente uma campanha |
| P1 - alto | 6 | pode invalidar uma comparação, ocultar falha ou quebrar a validação final |
| P2 - médio | 9 | dívida técnica/metodológica relevante, sem evidência de objetivo final incorreto no acervo atual |
| P3 - melhoria | várias | manutenção, portabilidade e clareza |

## 2. Achados P0 - corrigir antes de qualquer nova campanha

### P0.1 - O subset-sum confunde o job `0` com a sentinela e devolve resultado inconsistente

**Local:** `source/rcpms/solver_v2.py:142-159`; consumidores em `solver_v3.py`, `solver_v4.py`, `bseo.py`, `bseo_cem.py` e `global_pack.py`.

`best_subset` guarda o identificador do último job em `sums[ns]`, mas usa o valor `0` como sentinela na reconstrução:

```python
sums = {0: 0}
...
while sm and sm in sums and sums[sm] != 0:
```

Logo, se o job de índice `0` estiver no subconjunto, a reconstrução termina antes de incluí-lo. Reprodução confirmada:

```text
tax = [5, 4, 3]
best_subset([0, 1], tax, 9)    -> ([1], 9)
best_subset([1, 0], tax, 9)    -> ([], 9)
best_subset([0, 1, 2], tax, 12)-> ([2, 1], 12)
```

Em todos os casos, `sum(tax[j] for j in subset) != returned_sum`.

**Impacto:**

- nos movimentos de re-slicing, o campo `work` é debitado/creditado por uma soma que não corresponde aos jobs movidos;
- no amostrador CEM (`bseo_cem.py:162-169`), `rem_w` é reduzido como se o job 0 tivesse sido removido, embora ele permaneça em `remaining`; o job pode desaparecer da estrutura construída;
- estruturas inválidas podem alimentar arquivo de elites/modelo, alterar a trajetória da busca ou fazer a validação final abortar se uma delas virar incumbente;
- mesmo quando a solução final continua viável, o algoritmo executado não é o algoritmo de subset-sum descrito.

**Correção proposta:** armazenar explicitamente `(soma_anterior, job)` e usar `None` apenas para o estado zero. Exemplo conceitual:

```python
parent = {0: None}
...
parent[new_sum] = (old_sum, job)
...
while parent[current] is not None:
    current, job = parent[current]
    subset.append(job)
```

Adicionar invariantes obrigatórios após a reconstrução:

```python
assert len(subset) == len(set(subset))
assert set(subset) <= set(jobs)
assert sum(tax[j] for j in subset) == best_sum
```

Esses invariantes devem ser exceções explícitas no código de produção, não `assert` removível por `python -O`.

**Consequência experimental:** corrigir este erro muda o solver. As campanhas já arquivadas continuam com objetivos válidos - os 1200 arquivos RCPMS foram reavaliados -, mas representam a versão defeituosa. Uma campanha posterior à correção deve ter novo identificador de protocolo; resultados antes/depois não devem ser misturados.

### P0.2 - Retomada e diretórios permitem misturar smoke, orçamento escalado e campanha final

**Locais principais:**

- `source/rcpms/rcpms_final_campaign.py:190-191, 291, 301, 333-334`;
- `source/ipmtc/ipmtc_final_campaign.py:265-266, 358, 373, 426-427`;
- `source/panel_campaign.py:168-169, 268-269`.

Os drivers consideram uma tarefa concluída apenas porque o caminho final **existe**. O arquivo é escrito diretamente nesse caminho, sem temporário, `fsync` e `os.replace`. Uma queda de energia pode deixar JSON truncado; a próxima execução o pula como concluído e só falha muito depois, durante agregação.

Além disso, nos dois drivers finais:

- `--select smoke` usa por padrão o mesmo `DEFAULT_OUT` da campanha;
- `--scale != 1` também usa o mesmo diretório;
- o nome do arquivo não incorpora escala, configuração, prior, número de workers ou versão do solver;
- um arquivo já existente não é revalidado contra o protocolo pedido.

Isso contradiz a regra do README de que smokes nunca devem escrever no diretório da campanha. É especialmente perigoso porque um teste com orçamento reduzido pode ocupar exatamente o nome que a campanha completa verificará com `.exists()`.

**Correção proposta:**

1. escrita atômica em `<nome>.tmp`, flush, `os.fsync`, `os.replace`;
2. antes de pular, abrir o JSON e validar schema, partição, makespan e `protocol_hash`;
3. gerar um manifesto imutável por diretório contendo método, configuração completa, seed base, workers, escala, prior, hashes do solver/kernel/instâncias, plataforma e horário;
4. calcular `protocol_hash` desse manifesto e gravá-lo em todo resultado;
5. recusar resultado com hash diferente, em vez de agregá-lo ou pulá-lo;
6. escolher automaticamente diretórios distintos para `smoke`, `scale != 1`, `--use-prior` e parâmetros alternativos;
7. no mínimo, abortar se `--select smoke` ou `--scale != 1` usar o diretório padrão da campanha.

## 3. Achados P1 - alta prioridade

### P1.1 - As referências PT não têm dez runs para todas as instâncias, mas o protocolo assume que têm

**Locais:** `source/rcpms/rcpms_pt_reference_ii.py:137-169` e `source/ipmtc/ipmtc_pt_reference_ii.py:145-179`.

Os geradores gravam qualquer quantidade disponível de observações; não exigem `runs == 10`. Auditoria dos CSVs atuais:

| conjunto | 10 runs | 9 runs | 8 runs |
|---|---:|---:|---:|
| RCPMS-II (180) | 178 | 2 | 0 |
| IPMTC-II (1440) | 1430 | 7 | 3 |

RCPMS incompleto:

- `RCPMS_Instance_128_m=7_n=200_t=11` - 9 runs;
- `RCPMS_Instance_168_m=10_n=200_t=11` - 9 runs.

IPMTC incompleto:

- 9 runs: instâncias 1118, 1245, 1400, 1401, 306, 426 e 459;
- 8 runs: instâncias 841, 842 e 843.

Os arquivos brutos ausentes realmente não estão no repositório; não foi apenas falha de regex/cache.

**Impacto:** `pt_best` dessas instâncias é o melhor de 8/9, enquanto o método novo é comparado pelo melhor de 10. Isso favorece o método novo em W-T-L e gaps por instância. A frase “dez runs publicados” e os budgets derivados de “dez runs” também não é literalmente verdadeira nesses casos.

**Correção proposta:** falhar fechado se a intenção for um painel estritamente 10x10. Se os resultados ausentes não puderem ser recuperados, marcar `reference_runs`, separar as instâncias incompletas nas tabelas e evitar W-T-L best-of-10 contra best-of-8/9. Para agregados de artigo, preferir os valores publicados por estrato quando disponíveis e explicar a limitação do repositório bruto. Não sintetizar runs faltantes.

### P1.2 - O orçamento wall-clock não é um limite rígido, principalmente no pool IPMTC

**Locais:** `ipmtc_preo2.py:970-1006`, `ipmtc_pool.py:128-158`; RCPMS em `bseo_par.py:181-189, 232-243`.

No IPMTC, cada worker recebe `budget` relativo e inicia seu próprio relógio apenas depois de ser criado. O custo de spawn sequencial no Windows fica fora do orçamento global. As três construções iniciais e parte do self-test/kernel também não consultam o deadline entre si.

Reproduções nesta máquina:

```text
IPMTC solve, budget 0.01 s, 1 stream -> 0.943 s
IPMTC pool, budget 0.10 s, 4 workers -> 2.034 s externos; 1.671 s registrados
RCPMS pool, budget 0.01 s, 1 worker -> 0.725 s
```

Orçamentos normais amortizam parte desse custo, mas a alegação metodológica é “wall clock PT-matched”. O limite deve incluir spawn, inicialização, self-test e finalização ou deve ser renomeado com precisão.

**Correção proposta:** criar um deadline absoluto no processo pai com `time.perf_counter()`, passá-lo a todos os workers e fazer toda fase custosa consultá-lo. Pré-validar o kernel fora da região cronometrada apenas se o mesmo tratamento de preparação for definido para todos os métodos. Registrar `requested_budget`, `algorithm_time`, `end_to_end_wall_time` e `overrun`; abortar/invalidar run acima de uma tolerância predefinida.

### P1.3 - Falhas de workers podem ser silenciosamente aceitas

**Locais:** `source/ipmtc/ipmtc_pool.py:128-165` e `source/rcpms/bseo_par.py:233-245`.

Os processos não envolvem o corpo em `try/except` com envio de erro estruturado. Após `join`, não há exigência de `exitcode == 0` nem de exatamente `workers` respostas. No IPMTC, se um worker falhar e outro retornar, o run continua com menos poder computacional, contrariando o protocolo. `Queue.empty()` também não é uma base robusta para decidir quantas mensagens receber.

**Correção proposta:** cada worker deve sempre enviar `{ok, result|traceback, worker_id}` em `finally`; o pai deve fazer `get` exatamente `workers` vezes com timeout, verificar todos os `exitcode`, terminar e juntar processos remanescentes, e invalidar o run se qualquer worker falhar. Registrar a contagem efetiva de workers.

### P1.4 - Os scripts anunciados como validação final estão quebrados ou não falham fechado

**Locais:**

- `source/ipmtc/test_ipmtc_oracle.py:15-21`;
- `source/rcpms/rcpms_final_validate.py:90-109, 131-133`;
- `source/rcpms/rcpms_final_stats.py:1-4, 33-48`;
- `source/rcpms/check_manuscript.py:31-33`;
- defaults de `source/rcpms/rcpms_aggregate.py:304-312`.

Problemas reproduzidos:

1. `test_ipmtc_oracle.py` procura instâncias e `harness2.exe` sob `source/...`; ambos estão na raiz. O teste documentado aborta antes de comparar qualquer solução.
2. `rcpms_final_validate.py` acrescenta `.txt` aos nomes das instâncias, mas os arquivos de `RCPMSII` não têm extensão. O script aborta no primeiro arquivo.
3. Se houver divergências, `rcpms_final_validate.py` apenas as imprime e continua gerando tabelas; deveria retornar código não zero.
4. `rcpms_final_stats.py` afirma reavaliar cada schedule, mas só lê o makespan reportado da primeira linha; não lê permutação/cortes nem chama o avaliador.
5. `check_manuscript.py` usa por padrão `manuscript_nature_v15.tex`, inexistente; o arquivo atual é `manuscript_v20_AIJ.tex` na raiz.
6. Os defaults de instância/oráculo/saída em `rcpms_aggregate.py` dependem do CWD e não coincidem com a regra do README.
7. `rcpms_final_stats.py` só recupera certificados de `results/rcpms/rcpms_10runs/instance_summary.csv`, arquivo atualmente ausente. Reexecutá-lo agora pode sobrescrever as tabelas finais sem os bounds que aparecem no CSV já arquivado.

Depois de corrigir somente o caminho em memória, o oráculo IPMTC passou 40 casos e os 1200 schedules RCPMS não apresentaram divergência. Portanto, o problema observado é do pipeline de validação, não evidência de objetivos arquivados errados.

**Correção proposta:** todos os caminhos derivados de `Path(__file__).resolve()` e da raiz; um único comando `python -m ... validate` que execute validação Python+C++, verifique contagens esperadas, runs, duplicatas e hashes, e retorne código não zero a qualquer divergência.

### P1.5 - A seleção de constantes dá pesos maiores a instâncias de objetivo maior

**Local:** `source/select_constants.py:182-212, 251-282`.

A docstring de `evaluate` diz que a média por instância faz escalas diferentes “pesarem igual”, mas a função devolve makespans brutos e calcula a média desses valores. Instâncias de 200 jobs e/ou maior custo dominam a decisão em unidades absolutas.

Além disso, o OFAT é sequencial (`config` incorpora fatores previamente adotados), mas `base` e `base_mean` nunca são atualizados depois de uma adoção. Fatores posteriores seriam comparados contra o incumbente original, não contra a configuração corrente.

No acervo atual nenhuma alternativa foi adotada, então o segundo erro não mudou a configuração publicada. A conclusão estatística, contudo, continua baseada em uma função de agregação diferente da descrita.

**Correção proposta:** usar diferenças relativas pareadas por instância, por exemplo `(candidate - baseline) / baseline`, e então média/mediana, intervalo bootstrap e teste pareado. Após adoção, atualizar explicitamente baseline e reavaliar a configuração combinada. Gravar no relatório a função-objetivo exata da calibração.

### P1.6 - “Retomável” não inclui proveniência suficiente para reproduzir o experimento

Os JSONs finais não registram a configuração resolvida, hash do código, hash da instância, versão/fingerprint do kernel, prior efetivo, plataforma ou política de timing. É possível executar o mesmo nome de arquivo com código/configuração diferentes e o agregador não detectará.

**Correção proposta:** manifesto de protocolo e `protocol_hash` conforme P0.2. Incluir também versão do Python, SO, CPU, afinidade, número de workers solicitado/efetivo e hash SHA-256 da instância/solver/kernel. O campo `instance` deve ser relativo à raiz mais hash, não caminho absoluto dependente da máquina.

## 4. Achados P2 - prioridade média

### P2.1 - `exact_resplit` não percorre todos os vetores de corte, apesar da alegação

**Local:** `source/ipmtc/ipmtc_preo2.py:884-903`; chamada em `1019-1025`.

Quando `max_segment` é omitido, o wrapper impõe `span = int(3*n/m)`. Portanto, a DP é exata apenas entre cortes cujos segmentos respeitam esse teto. O README e comentários dizem “every cut vector”/“unconditionally exact”. Em 12 soluções arquivadas de 200 jobs o teto não foi ativo, mas não há prova de que nunca seja.

**Correção proposta:** passar `max_segment=None` para a DP quando a alegação for exatidão global; ou renomear para `bounded_resplit`, documentar a restrição e não usá-la em teorema/claim de eliminação exata.

### P2.2 - Ciclo de vida do kernel compilado pode usar binário obsoleto ou impedir rebuild

**Local:** `source/ipmtc/ipmtc_ckernel.py:29-35, 93-114, 168-188`.

- se a DLL/SO existe, não se verifica se é mais antiga que `ipmtc_kernel.c`;
- se existe mas falha em `ctypes.CDLL`, `_load` não tenta recompilar;
- binários `-march=native` estão dentro de `source`, portanto podem ser incompatíveis com outra CPU/ABI;
- `selftest` sorteia tamanho entre 1 e 45 sem limitar por `inst.jobs`, falhando em IPMTC-I/sintéticos com menos de 45 jobs;
- o self-test confirma custo e não piora da descida, mas não mede a identidade exata de toda a vizinhança.

O erro de instância pequena foi reproduzido com a instância sintética de seis jobs. Para IPMTC-II (n >= 50), o kernel atual passou.

**Correção proposta:** artefatos em diretório de build ignorado pelo Git, nomeado por hash de fonte+flags+plataforma; reconstrução se hash/mtime divergir ou load falhar; `size = rng.randint(1, min(45, inst.jobs))`; teste de ótimo local, já exercitado nesta revisão, incorporado à suíte.

### P2.3 - Validação por `assert` e checagem de cobertura incompleta

**Locais:** `rcpms_core.py:25, 161-164`, `bseo_par.py:247`, `ipmtc_preo2.py:247-250, 1075-1082`, `ipmtc_pool.py:170-174`.

`len == n` e `len(set) == n` não garantem IDs no intervalo: `[-1, 0, ..., n-2]` passa. `python -O` remove os asserts. Os drivers finais fazem uma checagem `sorted == range` em alguns caminhos, mas CLIs, pool e funções reutilizáveis não têm a mesma garantia.

**Correção proposta:** função única de validação explícita, chamada na fronteira de todo solver/adapter/writer, verificando número de máquinas, segmentos não vazios, IDs, unicidade, cobertura, consistência de blocos e objetivo redecodificado.

### P2.4 - A métrica `decodes` do IPMTC não conta decodificações reais

**Local:** `ipmtc_preo2.py:662-671`.

No caminho C, o código soma `cap // 4`, um orçamento estimado, mesmo se o kernel terminar muito antes. Um JSON arquivado registra mais de 42 bilhões de decodes em cerca de 698 s, incompatível com a própria taxa comentada. O objetivo permanece correto, mas essa métrica não deve aparecer como contagem de avaliações.

**Correção proposta:** retornar `evals` do kernel C por ponteiro/struct; ou renomear o campo para `estimated_decode_budget` e não usá-lo em comparações.

### P2.5 - Condição sempre verdadeira no sampler CEM

**Local:** `source/rcpms/bseo_cem.py:118`.

```python
base = 1.2 if not any(groups[j] for j in range(m)) or True else 1.0
```

`or True` torna o ramo `else` inalcançável. Isso parece resíduo de depuração e muda a distribuição declarada do sampler.

### P2.6 - Agregadores produzem estatísticas parciais como se fossem grupos

`rcpms_final_campaign.aggregate`, `ipmtc_final_campaign.aggregate` e `panel_campaign.aggregate` calculam S*, mu e gaps com qualquer subconjunto encontrado. Eles mostram a contagem de completos, mas ainda escrevem linhas de grupo incompletas, incluem runs fora do horizonte pedido e não verificam identidade de protocolo.

**Correção proposta:** modo `--partial` explicitamente rotulado para acompanhamento; modo final deve exigir cardinalidade esperada por estrato, runs exatamente `1..R`, cinco instâncias quando aplicável e protocolo único.

### P2.7 - Caches PT e de inventário não têm invalidação por conteúdo

Os caches são reutilizados apenas pelo nome do diretório/contagem. Alterar um arquivo bruto ou mover a raiz pode deixar dados obsoletos. Adicionar SHA-256/mtime+tamanho do conjunto de entrada ao manifesto do cache e revalidar cardinalidade.

### P2.8 - Pré-condições matemáticas não estão codificadas

`exact_unfragmented_optimum` é correto para o domínio usado (RCPMS-II tem moulds suficientes e positivos), mas o código genérico não exige `t >= m`, todos os moulds usados, tempos positivos e segmentos não vazios. Se `t < m`, o regime não fragmentado com todas as máquinas não vazias pode ser inviável, enquanto a função ainda retorna um número.

**Correção proposta:** documentar e validar as hipóteses no loader/objeto de instância. Separar “bound válido no benchmark” de API genérica.

### P2.9 - Drivers históricos continuam apresentados como executáveis de produção

`source/rcpms/campanha_final.py` ainda aponta para `source/rcpms/codigo`, `source/instances/rcpms_all` e instâncias com sufixo `.txt`, caminhos que não existem no layout atual. Os `solver_v1..v5` também convivem com o solver final e fazem monkey-patching de `v3.candidates`, o que torna a ordem de imports parte do comportamento.

**Correção proposta:** mover a linhagem histórica para `legacy/` ou `archive/`, manter um único driver canônico por experimento e substituir monkey-patching por composição explícita de vizinhanças.

## 5. Observações de Pesquisa Operacional e estatística

### 5.1 Semântica confirmada

- O IPMTC implementa a fórmula GPCA apresentada no paper: `sum |T_j| - C - pipes`, com carregamento inicial gratuito e custo de troca constante multiplicando inserções.
- O RCPMS respeita os aspectos relevantes do avaliador do artigo: um único molde compartilhado, conflito entre máquinas, setup inicial gratuito e makespan como objetivo.
- A decomposição do IPMTC por sequências independentes por máquina é válida porque as cópias de ferramentas são privadas por máquina.
- O bound estrutural do RCPMS é plausível e passou enumeração exaustiva pequena. Para publicação, a prova deve declarar claramente a dicotomia “não fragmentado versus ao menos um molde fragmentado” e as hipóteses de não vazio/positividade.

### 5.2 Comparações estocásticas

Para fortalecer o paper e reduzir objeções de revisão:

1. manter S* e mu nas definições do paper de referência;
2. complementar com mediana do gap relativo por instância e IC bootstrap pareado de 95%;
3. usar teste pareado por instância e correção de multiplicidade quando houver várias famílias/métodos;
4. nunca comparar best-of-10 com best-of-8/9 sem rotular;
5. publicar todos os seeds e o valor de cada run, não apenas agregados;
6. separar resultado de qualidade do tempo end-to-end e reportar overruns;
7. evitar afirmar “independência” forte entre runs apenas porque os seeds diferem; prefira “streams pseudoaleatórios distintos”.

### 5.3 Hardware e tempo

O protocolo documenta corretamente que máquinas diferentes não devem ser comparadas diretamente. Falta transformar isso em invariantes executáveis: afinidade/worker count, fingerprint de hardware, deadline externo e tolerância de overrun. Uma campanha de semanas precisa detectar throttling, suspensão do sistema e clock change; `time.perf_counter()` deve ser o relógio padrão.

## 6. Engenharia Python/C

### Pontos positivos

- uso predominante apenas da biblioteca padrão;
- tipos e dataclasses no núcleo IPMTC;
- avaliadores separados dos solvers;
- seeds explícitos;
- escrita por run, favorável à retomada;
- checagem Python versus C no kernel;
- drivers run-major;
- comentários explicam decisões algorítmicas, não apenas sintaxe.

### Melhorias estruturais

1. Criar `pyproject.toml` e pacotes `rcpms`/`ipmtc` reais, com imports relativos; remover `sys.path.insert` e dependência do CWD.
2. Separar `source/legacy/solver_v1..v5` do solver publicado. Hoje código histórico, drivers obsoletos e produção convivem na mesma pasta.
3. Remover de `source` `__pycache__`, `.pyc`, `.dll`, `.so`, `.lib` e `.pdb`; reproduzir binários via build versionado.
4. Adicionar `.gitignore`, commit inicial e tags para cada campanha. Sem um commit, o hash científico do algoritmo não existe.
5. Centralizar `atomic_write_json`, `validate_solution`, `protocol_manifest`, `load_config_strict` e utilitários de caminhos.
6. Trocar dicionários RCPMS por dataclasses imutáveis para instância e uma classe de solução com método `validate()` completo.
7. Validar parâmetros: budget/scale > 0, workers >= 1, probabilidades em `[0,1]`, somas de probabilidades e chaves desconhecidas em `.args`.
8. Substituir `time.time()` por `time.perf_counter()` para durações.
9. Remover resíduos claros: `out[j and 0 or 0]` em `solver_v2.py:65` e `or True` no CEM.
10. Usar um pool persistente no IPMTC para amortizar spawn e self-test, preservando um deadline global por run.

## 7. Suíte de testes recomendada

### Bloqueadores de regressão

1. **Subset-sum:** casos contendo job 0; propriedade `sum(tax[j] for j in sub) == sm` em milhares de entradas aleatórias; comparação com brute force em instâncias pequenas.
2. **Estrutura RCPMS:** após todo movimento/sampler, jobs formam exatamente `range(n)` e `work[b] == sum(tax[j] for j in jobs[b])`.
3. **Sampler CEM:** gerar milhares de estruturas em todas as famílias RCPMS-II e validar cobertura antes de avaliar.
4. **Oráculos:** testes diferenciais Python-C++ para RCPMS e IPMTC no CI, com caminhos derivados da raiz.
5. **Kernel:** custo, inserção, ótimo local, instâncias com menos de 45 jobs, binário obsoleto e falha de load seguida de rebuild.
6. **Campanha:** fault injection de JSON truncado, worker que lança exceção, kill durante escrita, escala diferente e manifesto incompatível.
7. **Referências:** exigir cardinalidade esperada e emitir lista formal de artefatos ausentes.
8. **Timing:** teste de orçamento curto com limite de overrun; todos os workers recebem o mesmo deadline absoluto.

### Propriedades matemáticas

1. DP de corte IPMTC versus enumeração de cortes para vários `m`, não só duas máquinas.
2. `L_struct <= OPT` e `C0 == OPT_unfragmented` por enumeração para instâncias pequenas aleatórias.
3. Invariância por reversão, permutação de máquinas e jobs de mesma assinatura.
4. `machine_floor <= machine_cost` para conjuntos/ordens aleatórios.
5. Comparar `exact_resplit` limitado e ilimitado; se o limite for mantido, procurar/registrar casos em que ele é ativo.

## 8. Verificações executadas nesta revisão

| verificação | resultado |
|---|---|
| `compileall` de `source` | OK |
| 24 CLIs com `ArgumentParser`, `--help` | OK |
| `test_ipmtc.py` | OK |
| `test_ipmtc_oracle.py` como está | FALHA - caminhos obsoletos |
| mesmo teste com caminhos corrigidos em memória, 40 schedules | OK |
| `test_rcpms_partition.py` | OK, 387 decisões |
| RCPMS Python versus C++, 40 schedules | OK |
| bound RCPMS versus enumeração, 24 instâncias pequenas | OK |
| `make_training_split.py --check` | OK, 18 RCPMS e 144 IPMTC |
| kernel IPMTC, self-test 120 em IPMTC-II | OK |
| kernel IPMTC, ótimo local em 100 sequências | OK |
| kernel IPMTC em instância de 6 jobs | FALHA - sample maior que população |
| `rcpms_final_validate.py` como está | FALHA - sufixo `.txt` inexistente |
| 1200 schedules RCPMS com caminho corrigido em memória | OK, zero divergências |
| `check_manuscript.py` sem argumento | FALHA - nome antigo |
| `check_manuscript.py ../../manuscript_v20_AIJ.tex` | OK |
| corte IPMTC limitado versus completo em 12 resultados | iguais nesses 12 casos |
| cardinalidade das referências PT | incompleta em 2 RCPMS e 10 IPMTC |

Observação de ambiente: o comando `python` documentado não estava disponível nesta máquina e o launcher `py` apontava para uma instalação Microsoft Store inacessível. Os testes foram executados com Python 3.12.13 do runtime do workspace. Isso reforça a necessidade de ambiente declarado e comando de bootstrap reproduzível.

## 9. Plano de correção recomendado

### Fase A - antes de rodar qualquer solver novamente

1. corrigir `best_subset` e adicionar invariantes/testes;
2. corrigir `or True` e validar toda estrutura CEM antes de avaliar;
3. tornar os writers atômicos e introduzir manifesto/hash de protocolo;
4. isolar automaticamente smoke/scale/prior/configuração;
5. fazer pools falharem se qualquer worker falhar;
6. corrigir todos os caminhos dos testes/validadores e fazê-los falhar fechado.

### Fase B - antes de uma nova campanha comparativa

1. decidir e documentar o tratamento dos runs PT ausentes;
2. corrigir deadline end-to-end e medir overrun;
3. normalizar a função de calibração e repetir a seleção de constantes;
4. versionar código, ambiente, manifestos e hashes das instâncias;
5. executar smoke em diretório próprio e validar automaticamente todos os JSONs;
6. congelar um `protocol_hash` antes do primeiro run.

### Fase C - antes da submissão/publicação

1. executar validação Python+C++ completa;
2. exigir cardinalidade total e protocolo único nos agregadores finais;
3. regenerar tabelas apenas a partir de resultados validados;
4. anexar dados por run, manifestos e script único de reprodução;
5. alinhar README/manuscrito com limitações reais: runs PT ausentes, corte limitado se mantido e definição exata do relógio.

## 10. Conclusão

O projeto contém uma base científica promissora e os dois avaliadores centrais parecem corretos no domínio testado. O principal risco não está na fórmula GPCA nem no simulador RCPMS, mas na camada entre algoritmo e experimento: subset-sum inconsistente, pipelines de retomada sem identidade de protocolo, deadlines frouxos, workers não auditados e validadores com caminhos obsoletos.

A ordem segura é: **corrigir o subset-sum e os invariantes; endurecer campanha/validação; resolver a referência PT incompleta; só então recalibrar e rodar novas campanhas**. Com essas mudanças, o código ficará muito mais defensável perante um revisor de Pesquisa Operacional e permitirá que os bons resultados algorítmicos sejam avaliados sem dúvidas de implementação ou protocolo.
