# Literature

No article or thesis is redistributed in this repository; this file lists them.

## Documents given to the language models with the prompts (`prompts/`)

| document | role |
|---|---|
| PhD thesis on the Parallel Tempering (PT) metaheuristic and its parallel implementation, by the first author of Almeida, Lima and Carvalho (2025), in Portuguese | chapters 4 to 8 were given to the models: how the PT works and how the authors implemented it in parallel (chapters 4 and 5), and the problems RCPMS and IPMTC |
| Almeida, Lima and Carvalho (2025), *Revisiting the parallel tempering algorithm: high-performance computing and applications in operations research* | the PT reference results and wall-clock budgets for RCPMS and IPMTC |
| Almeida, Lima and Carvalho, PT applied to RCPMS, Simpósio Brasileiro de Pesquisa Operacional (SBPO), 2024 | attached to the RCPMS prompts as state-of-the-art reading |
| Soares and Carvalho (2022), *Application of a hybrid evolutionary algorithm to resource-constrained parallel machine scheduling with setup times* | the BRKGA reference for RCPMS, attached to the prompts as a competitive solution to take inspiration from |

The repository of the PT authors that the prompts point to is referenced in `calmels_pt_git/README.md`; their evaluation code is in `validator_PT/`.

## References

1. L. C. R. Soares, M. A. M. de Carvalho, Application of a hybrid evolutionary algorithm to resource-constrained parallel machine scheduling with setup times, Computers & Operations Research 139 (2022) 105637. <https://doi.org/10.1016/j.cor.2021.105637>.
2. A. C. Beezão, J.-F. Cordeau, G. Laporte, H. H. Yanasse, Scheduling identical parallel machines with tooling constraints, European Journal of Operational Research 257 (2017) 834–844. <https://doi.org/10.1016/j.ejor.2016.08.008>.
3. L. C. R. Soares, M. A. M. Carvalho, Biased random-key genetic algorithm for scheduling identical parallel machines with tooling constraints, European Journal of Operational Research 285 (2020) 955–964. <https://doi.org/10.1016/j.ejor.2020.02.047>.
4. C. S. Tang, E. V. Denardo, Models arising from a flexible manufacturing machine, Part I: Minimization of the number of tool switches, Operations Research 36 (1988) 767–777. <https://doi.org/10.1287/opre.36.5.767>.
5. Y. Crama, A. W. J. Kolen, A. G. Oerlemans, F. C. R. Spieksma, Minimizing the number of tool switches on a flexible machine, International Journal of Flexible Manufacturing Systems 6 (1994) 33–54. <https://doi.org/10.1007/BF01324874>.
6. D. Calmels, An iterated local search procedure for the job sequencing and tool switching problem with non-identical parallel machines, European Journal of Operational Research 297 (2022) 66–85. <https://doi.org/10.1016/j.ejor.2021.05.005>.
7. A. L. B. de Almeida, J. de C. Lima, M. A. M. de Carvalho, Revisiting the parallel tempering algorithm: high-performance computing and applications in operations research, Computers & Operations Research 178 (2025) 107000. <https://doi.org/10.1016/j.cor.2025.107000>.
8. L. C. R. Soares, M. A. M. Carvalho, Biased random-key genetic algorithm for the job sequencing and tool switching problem with non-identical parallel machines, Computers & Operations Research 163 (2024) 106509. <https://doi.org/10.1016/j.cor.2023.106509>.
9. M. Cherniavskii, B. Goldengorin, An almost linear time complexity algorithm for the Tool Loading Problem, preprint (2022). <https://arxiv.org/abs/2207.02004>.
10. K. Hadj Salem, A. Kramer, A. Robbes, Job sequencing and tool switching problem with non-identical parallel machines: mathematical formulations and modeling improvements, European Journal of Operational Research 330 (2026) 416–426. <https://doi.org/10.1016/j.ejor.2025.09.026>.
11. A. Locatelli, J.-F. Côté, L. C. Coelho, An exact combinatorial branch-and-bound algorithm for the job sequencing and tool switching problem, preprint (2026). <https://arxiv.org/abs/2609.03219>.
12. Y. Crama, L. S. Moonen, F. C. R. Spieksma, E. Talloen, The tool switching problem revisited, European Journal of Operational Research 182 (2007) 952–957. <https://doi.org/10.1016/j.ejor.2006.07.028>.
13. C. Ráduly-Baka, O. S. Nevalainen, The modular tool switching problem, European Journal of Operational Research 242 (2015) 100–106. <https://doi.org/10.1016/j.ejor.2014.09.052>.
14. L. Fanjul-Peyro, F. Perea, R. Ruiz, Models and matheuristics for the unrelated parallel machine scheduling problem with additional resources, European Journal of Operational Research 260 (2017) 482–493. <https://doi.org/10.1016/j.ejor.2017.01.002>.
15. B. Romera-Paredes, M. Barekatain, A. Novikov, M. Balog, M. P. Kumar, E. Dupont, et al., Mathematical discoveries from program search with large language models, Nature 625 (2024) 468–475. <https://doi.org/10.1038/s41586-023-06924-6>.
16. F. Liu, X. Tong, M. Yuan, X. Lin, F. Luo, Z. Wang, et al., Evolution of Heuristics: Towards efficient automatic algorithm design using large language model, in: Proceedings of the 41st International Conference on Machine Learning, PMLR 235, 2024, pp. 32201–32223. <https://proceedings.mlr.press/v235/liu24bs.html>.
17. H. Ye, J. Wang, Z. Cao, F. Berto, C. Hua, H. Kim, et al., ReEvo: Large language models as hyper-heuristics with reflective evolution, in: Advances in Neural Information Processing Systems 37, 2024. <https://doi.org/10.52202/079017-1381>.
18. A. Novikov, et al., AlphaEvolve: A coding agent for scientific and algorithmic discovery, preprint (2025). <https://arxiv.org/abs/2506.13131>.
19. Y. Sun, F. Ye, Z. Chen, K. Wei, S. Cai, Discovering heuristics in a complex SAT solver with large language models, Nature Communications 17 (2026) 9008. <https://doi.org/10.1038/s41467-026-74949-2>.
20. İ. O. Çetinkaya, İ. E. Büyüktahtakın, P. Shojaee, C. K. Reddy, Discovering heuristics with large language models (LLMs) for mixed-integer programs: Single-machine scheduling, Computers & Operations Research 186 (2026) 107325. <https://doi.org/10.1016/j.cor.2025.107325>.
21. C. Yang, X. Wang, Y. Lu, H. Liu, Q. V. Le, D. Zhou, et al., Large language models as optimizers, in: The Twelfth International Conference on Learning Representations, 2024. <https://openreview.net/forum?id=Bb4VGOWELI>.
22. X. Jiang, Y. Wu, M. Li, Z. Cao, Y. Zhang, Large language models as end-to-end combinatorial optimization solvers, in: Advances in Neural Information Processing Systems 38, 2025. <https://doi.org/10.52202/085713-5495>.
23. Y. Bengio, A. Lodi, A. Prouvost, Machine learning for combinatorial optimization: A methodological tour d'horizon, European Journal of Operational Research 290 (2021) 405–421. <https://doi.org/10.1016/j.ejor.2020.07.063>.
24. P. Sanders, Algorithm engineering: an attempt at a definition, in: S. Albers, H. Alt, S. Näher (Eds.), Efficient Algorithms, Lecture Notes in Computer Science 5760, Springer, 2009, pp. 321–340. <https://doi.org/10.1007/978-3-642-03456-5_22>.
25. M. López-Ibáñez, J. Dubois-Lacoste, L. Pérez Cáceres, T. Stützle, M. Birattari, The irace package: iterated racing for automatic algorithm configuration, Operations Research Perspectives 3 (2016) 43–58. <https://doi.org/10.1016/j.orp.2016.09.002>.
26. S. Boettcher, A. G. Percus, Optimization with extremal dynamics, Physical Review Letters 86 (2001) 5211–5214. <https://doi.org/10.1103/PhysRevLett.86.5211>.
27. Y.-W. Chen, Y.-Z. Lu, G.-K. Yang, Hybrid evolutionary algorithm with marriage of genetic algorithm and extremal optimization for production scheduling, The International Journal of Advanced Manufacturing Technology 36 (2008) 959–968. <https://doi.org/10.1007/s00170-006-0904-9>.
28. E. Reihani, A. Sarikhani, M. Davodi, M. Davodi, Reliability based generator maintenance scheduling using hybrid evolutionary approach, International Journal of Electrical Power & Energy Systems 42 (2012) 434–439. <https://doi.org/10.1016/j.ijepes.2012.04.018>.
29. R. Y. Rubinstein, The cross-entropy method for combinatorial and continuous optimization, Methodology and Computing in Applied Probability 1 (1999) 127–190. <https://doi.org/10.1023/A:1010091220143>.
30. P. Auer, N. Cesa-Bianchi, P. Fischer, Finite-time analysis of the multiarmed bandit problem, Machine Learning 47 (2002) 235–256. <https://doi.org/10.1023/A:1013689704352>.
31. W. A. Horn, Technical note—Minimizing average flow time with parallel machines, Operations Research 21 (1973) 846–847. <https://doi.org/10.1287/opre.21.3.846>.
