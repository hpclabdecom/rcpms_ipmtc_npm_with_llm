> **Translation notice.** The research was conducted with the prompts in Portuguese (`prompts rcpms PORT.md`). This file is an English translation provided only so that readers can see what was asked of the language models; it was not used in the study. Emphasis and structure follow the original.

**Prompt without asking for code – conceptual design only**

The RCPMS (resource constrained parallel machine scheduling) can be defined as a task scheduling problem in a parallel-machine environment, in which each task must be assigned to one specific machine among several identical machines available in the production process. Each machine has a processing capacity limited to a single task at a time, and each task requires a predefined amount of time to be completed. In addition, each task requires the use of one specific tool, these tools being unique resources shared by all machines. Each tool change during the production process incurs a fixed cost. Furthermore, there is no dependency between tasks, so they can be processed on any machine and in any order.

The RCPMS arises in a flexible manufacturing system (FMS) that contains a set of tasks to be processed J = {1, 2, ..., n}, in which each task j (j ∈ J) needs a tool fj belonging to the set of unique, shared tools F = {1, 2, ..., l}. These tasks must be processed on one of the machines of the set of identical parallel machines M = {1, 2, ..., m}, which have a magazine that holds only one tool. During the production process, several tasks are produced in sequence, and it becomes necessary to replace the tools in the magazine. Moreover, in the RCPMS each task has a processing time tj (j ∈ J) and there is a constant value p for the change of each tool, considered a setup operation. Finally, there is no interdependence between tasks, which can be processed on any machine in any order. The objective is to determine the assignment and sequencing of the tasks on the M machines so as to minimise the resulting makespan, i.e., the completion time of the last machine in the system. This problem belongs to the NP-hard class; no deterministic polynomial-time algorithm is known that solves it.

Given the above, we ask that you:

Do not generate code at this stage.

Do not present generic and superficial justifications. Use an academic tone and present rigorous technical justifications, specifically grounded in the particular case you are dealing with.

Observe good practice for the design, development and experimentation of metaheuristic and heuristic methods in computing and operations research.

First present the conceptual design of the method to be developed, rigorously and technically justifying the choice of each component and how the components relate to each other in pursuit of complementary and synergistic operation for solving the problem.

Be rigorous when combining diversification and intensification techniques in the search for solutions. Besides avoiding getting trapped in local optima and avoiding random search, seek synergy between diversification and intensification components.

Do not create hyper-heuristics, that is, metaheuristics that use other metaheuristics as intensification and diversification components. Use at most two different metaheuristics combined.

The proposed method must be rigorously designed to incorporate specific knowledge about the problem addressed, that is, the level of coupling must be high.

The proposed method must be based on the structural analysis of the problem treated, that is, you must analyse the properties and structure of the problem to generate insights into how the problem can be solved more efficiently.

Avoid plagiarism. Do not rely only on insights already published in the literature.

The proposed method may use ad hoc heuristics freely, unlike metaheuristics.

Avoid methods with a high number of parameters to be tuned.

Seek to create a robust method, with low variation in the quality of the solutions generated for the same instance in independent runs.

Avoid obvious choices when selecting metaheuristics and combinations that are already traditional in the literature. Make choices that represent novelty with respect to what already exists in the literature on the problem, including methods that are not traditional in computing and operations research but are recognised in other fields.

Consider the asymptotic complexity of the operations performed by the proposed method.

The instances to be used are in the folder treino, rcpms. The instances follow the format (n,m,l) on the 1st line, p (setup) on the 2nd, followed by the list of tools fj and the times tj.

**Prompt showing the Parallel Tempering (PT) metaheuristic**

The state of the art uses a metaheuristic called Parallel Tempering. The thesis in the folder papers_thesis (file TESE_RevisitandoRevenimentoParalelo.pdf), chapters 4 and 5, details how it works, its history and how the authors implemented it in parallel.

The state of the art for solving this problem is also found in the two attached articles (paperPT.pdf and sbpo2024_rcpms.pdf).

Read them and extract the authors' key ideas. List them so that we can check whether you really understood.

See whether it is possible to improve what you proposed earlier.

Do not redo your solution so as to plagiarise the state of the art; therefore only take inspiration. Take inspiration from solutions that were competitive with the state of the art, such as the attached solution (paper2022_brkga.pdf).

Keep not generating code and focus only on the conceptual or logical design.

**Prompt asking for code, using the PT project's git and the thesis**

At this stage, we ask you to focus on generating code based on the conceptual design elaborated earlier. Do not plagiarise the state of the art; therefore use only the conceptual design provided.

The proposed algorithms may make use of parallelism, to make better use of the computational resources, within the time limit.

The state of the art has a git repository with code you may take inspiration from. C++ code with the evaluation function, how to load the instance and other auxiliary functions are at: https://github.com/ALBA-CODES/PTAPI/blob/main/example/RCPMS.cpp and https://github.com/ALBA-CODES/PTAPI/blob/main/example/RCPMS.h.

The git of the API that makes it easier to code new versions of the SSP, such as the RCPMS -> https://github.com/ALBA-CODES/PTAPI (folder example)

Chapter 8 (folder papers_thesis, file TESE_RevisitandoRevenimentoParalelo.pdf) details the problem being solved - RCPMS (resource constrained parallel machine scheduling). Use that chapter to complement what you read in the git repository.

To understand how the PT was coded, use the git -> https://github.com/ALBA-CODES/PTAPI/tree/main/include

Chapter 5 of the thesis explains the parallel CPU version of the PT metaheuristic. Use it to reinforce your understanding of what you read about the PT in the git repository.

Given the above, we ask:

* Although the state of the art has artefacts in the C++ language, write your alternative solution in Python;
* Document every function in the code and map it to the conceptual-logical design elaborated, that is, function F represents architectural ideas A, B and C of the conceptual design, for example;
* The proposed algorithms may make use of parallelism, to make better use of the computational resources, within the time limit

* Always provide the code, and in every code always leave the option of running the experiment for a number of seconds or a number of iterations;

* Show the smallest makespan found, that is, the completion time of the last machine in the system;
* Show the details of how the jobs were organised on the machines, that is, show the details that produced that makespan. Always do this only at the end of the experiment;
* Run the algorithms you developed in the largest time window available and show the best solution found, as well as the makespan, only at the end;
* Choose some candidate solutions of the RCPMS problem duly generated by the LLM solution and validate them with the validator made available by the PT authors (folder validador). Warn when a candidate solution does not pass the validator and abort the experiment.
* If your solution has many parameters to be calibrated, parameterise them so that calibrators, such as iRACE, can run your solution in a simplified way.
