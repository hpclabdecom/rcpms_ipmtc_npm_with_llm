**Prompt sem pedir para gerar código – projeto conceitual apenas**

O RCPMS (resource constrained parallel machine scheduling) pode ser definido como sendo um problema de escalonamento de tarefas em um ambiente de máquinas paralelas, no qual cada tarefa deve ser alocada a uma máquina específica dentre várias máquinas idênticas disponíveis no processo de produção. Cada máquina tem uma capacidade de processamento limitada a uma única tarefa por vez, com cada tarefa requerendo uma quantidade de tempo pré definida para ser concluída. Além disso, cada tarefa exige o uso de uma ferramenta específica, sendo essas ferramentas recursos únicos compartilhados por todas as máquinas. A troca de cada ferramenta durante o processo de produção acarreta em um custo fixo. Além disso, não há qualquer dependência entre as tarefas, permitindo que sejam processadas em qualquer máquina e em qualquer ordem.

O RCPMS surge em um sistema de manufatura flexível (SMF) que contém um conjunto de tarefas a serem processadas J \= {1, 2, ..., n} em que cada tarefa j (j ∈ J) necessita de uma ferramenta fj pertencente ao conjunto de ferramentas únicas e compartilhadas F \= {1, 2, ..., l}. Essas tarefas, devem ser processadas em uma das máquinas do conjunto de máquinas idênticas paralelas M \= {1, 2, ..., m}, que possuem um magazine que comporta somente uma ferramenta. Durante o processo produtivo, diversas tarefas são produzidas em sequência, sendo necessário substituir as ferramentas que se encontram no magazine. Além disso, no RCPMS, cada uma das tarefas possui um tempo de processamento tj (j ∈ J) e um valor constante p referente a troca de cada uma das ferramentas, considerada uma operação de  setup. Por fim, não há interdependência entre as tarefas, podendo ser processada em qualquer máquina em qualquer ordem. O objetivo consiste em determinar a alocação e o sequenciamento das tarefas nas M máquinas de forma a minimizar o makespan resultante, i.e., o tempo de término de processamento da última máquina no sistema. Este é um problema pertencente a classe NP-difícil, não se conhecendo algoritmo em tempo determinístico polinomial capaz de resolvê-lo.

Diante do exposto, pedimos que:

Não gere código nesta fase.

Não apresente justificativas genéricas e superficiais. Utilize tom acadêmico e apresente justificativas técnicas rigorosas, especificamente embasadas no caso específico que está tratando.

Observe as boas práticas para projeto, desenvolvimento e experimentação de métodos metaheurísticos e heurísticos em computação e pesquisa operacional.

Apresente primeiro o projeto conceitual do método a ser desenvolvido, justificando rigorosamente e tecnicamente a escolha de cada componente e como os componentes se relacionam entre si em busca de funcionamento complementar e sinérgico para solução do problema.

Seja rigoroso ao combinar técnicas de diversificação e intensificação da busca por soluções. Além de evitar ficar preso em ótimos locais e evitar a busca aleatória, busque a sinergia entre componentes de diversificação e intensificação.

Não crie hiper heurísticas, ou seja, metaheurísticas que utilizam outras metaheurísticas como componentes de intensificação e diversificação. Utilize, no máximo, duas metaheurísticas diferentes combinadas.

O método proposto deve ser rigorosamente projetado para incorporar conhecimento específico sobre o problema abordado, ou seja, o nível de acoplamento deve ser alto.

O método proposto deve se basear na análise estrutural do problema tratado, ou seja, você deve analisar as propriedades e a estrutura do problema para gerar insights sobre como o problema pode ser resolvido de maneira mais eficiente. 

Evite plágios. Não utilize somente insights já publicados na literatura.

O método proposto pode utilizar heurísticas ad hoc livremente, diferentemente de metaheurísticas.

Evite métodos que possuam alto número de parâmetros a serem ajustados. 

Busque criar um método robusto, com baixa variação na qualidade das soluções geradas para uma mesma instância em execuções independentes.

Evite escolhas óbvias para seleção de metaheurísticas e combinações já tradicionais na literatura. Realize escolhas que representam novidade em relação ao que já há na literatura sobre o problema, inclusive, métodos não tradicionais na computação e pesquisa operacional, porém, reconhecidas em outras áreas.

Considere a complexidade assintótica das operações realizadas pelo método proposto. 

As instâncias a serem usadas encontram-se na pasta treino, rcpms. As instâncias seguem o formato (n,m,l) na 1ª linha, p (setup) na 2ª, seguida da lista de ferramentas fj e dos tempos tj.  

**Prompt mostrando a metaheurística Parallel Tempering (PT)**

O estado da arte usa uma metaheurística chamada Parallel Tempering. A tese pasta papers\_thesis (arquivo TESE\_RevisitandoRevenimentoParalelo.pdf), capítulos 4 e 5, detalham seu funcionamento, sua história e como os autores a implementaram em paralelo. 

O estado da arte para resolução deste problema também encontra-se nos dois artigos anexo (paperPT.pdf e sbpo2024\_rcpms.pdf). 

Leia-os e extraia as ideias-chave dos autores. As elenque para verificarmos se você realmente entendeu. 

Veja se é possível melhorar o que você propôs anteriormente. 

Não refaça sua solução de modo a plagiar o estado-da-arte, portanto se inspire apenas. Se inspire em soluções que foram competitivas com o estado-da-arte, tais como a solução anexa (paper2022\_brkga.pdf). 

Continue não gerando código e focando apenas no projeto conceitual ou lógico. 

**Prompt para pedir para gerar código usando o git do projeto PT e a Tese**

Nesta fase, pedimos que foque em gerar código com base no projeto conceitual elaborado anteriormente. Não plagie o estado-da-arte, portanto use apenas o projeto conceitual informado.

Os algoritmos propostos poderão fazer uso de paralelismo, para fazer melhor uso dos recursos computacionais, dentro do limite de tempo.

O estado-da-arte possui um repositório git com códigos que você pode se inspirar. Código c++ com a função de avaliação, como carregar a instância e outras funções auxiliares estão em: [https://github.com/ALBA-CODES/PTAPI/blob/main/example/RCPMS.cpp](https://github.com/ALBA-CODES/PTAPI/blob/main/example/RCPMS.cpp) e [https://github.com/ALBA-CODES/PTAPI/blob/main/example/RCPMS.h](https://github.com/ALBA-CODES/PTAPI/blob/main/example/RCPMS.h).

O git da API que facilita codificar novas versões do SSP, tais como o RCPMS \-\> [https://github.com/ALBA-CODES/PTAPI](https://github.com/ALBA-CODES/PTAPI) (pasta example)

O capítulo 8 (pasta papers\_thesis, arquivo TESE\_RevisitandoRevenimentoParalelo.pdf) detalha o problema sendo resolvido \- RCPMS (resource constrained parallel machine scheduling). Use tal capítulo para complementar o que leu no repositório git.

Para entender como o PT foi codificado, use o git \-\> [https://github.com/ALBA-CODES/PTAPI/tree/main/include](https://github.com/ALBA-CODES/PTAPI/tree/main/include) 

No capítulo 5 da tese há a explicação da versão paralela em CPU da metaheurística PT. A use para reforçar seu entendimento do que leu sobre o PT no repositório git

Diante do exposto, pedimos:

* Apesar do estado-da-arte possuir artefatos na linguagem C++, elabore sua alternativa de solução em Python;  
* Documente cada função no código e a mapeie ao projeto conceitual-lógico elaborado, ou seja, a função F representa a ideia arquitetural A, B e C do projeto conceitual, por exemplo;  
* Os algoritmos propostos poderão fazer uso de paralelismo, para fazer melhor uso dos recursos computacionais, dentro do limite de tempo

* Sempre disponibilize o código e sempre em cada código deixe a opção de rodar o experimento por uma quantidade de segundos ou uma quantidade de iterações;

* Mostre qual o menor makespan encontrado, ou seja, o tempo de término de processamento da última máquina no sistema;  
* Mostre o detalhamento de como os jobs se organizaram nas máquinas, ou seja, mostre os detalhes que gerou tal makespan. Sempre faça apenas ao final do experimento;   
* Rode os algoritmos que você elaborou na maior janela de tempo disponível e mostre a melhor solução encontrada, assim como o makespan, ao final apenas;  
*  Escolha algumas soluções candidatas do problema RCPMS devidamente geradas pela solução LLM e as valide com o validador disponibilizado pelos autores do PT (pasta validador). Avise quando alguma solução candidata não passar pelo validador e aborte o experimento.  
* Se sua solução tiver muitos parâmetros a serem calibrados, os parametrize para que calibradores, tais como iRACE, possam rodar sua solução de forma simplificada. 

