> **Translation notice.** The SSP-NPM study started from the instruction below, given in Portuguese to Fable 5.1 (`prompts npm PORT.txt`) after the RCPMS and IPMTC work had been completed; the three prompts of the other two problems were to be considered identical, with NPM in place of RCPMS/IPMTC. This English rendering is provided only for readers. Informal wording of the original is kept. Passages marked [...] refer to work of our group that is not yet published and were omitted; the rest is the original instruction.

npm project

The first article to read is calmels2022b.

The folder where there is already work done by the opus5 model is called NPM.

There are gits from Calmels and from our research group (ILS_SSP-NPM and [...]).

There are papers on NPM in papers_thesis. [...]

You will see in the project that we have already closed two problems with the discoveries made (rcpms and ipmtc). In the case of rcpms we tested against other LLMs and Fable5 did best. Fable 5 and Opus5 also did better than the PT (results for ipmtc with 200 jobs are still missing, but the partial ones indicate a gain for Opus5).

Your mission is the 3rd problem, NPM. There are 3 prompts in each file (prompts ipmtc PORT- claude and prompts rcpms PORT- chatgpt, claude ai e gemini ai), so you may consider yours identical, however NPM instead of rcpms or ipmtc.

In NPM Calmels defines 3 objectives, while more recent works use only makespan. We will experiment with the largest instances and always using 10% of them. That split should already exist in what we have on NPM (please check those 10% of the instances to build your solution).

See how parallelism was done in rcpms and ipmtc. Although a different problem, we found similarity with another problem. See whether that holds. Look at the structural invariances of the other problems, in case they help. See how optima were found in rcpms. In NPM, on Calmels' 160 instances, it seems we found the optima. It seems we also found errors in Calmels on these smaller instances. Check everything, because there is already an attempt at an invariance.

We used extremal optimization in rcpms and ipmtc. I do not know whether it is worth continuing, since metaheuristics like PT and SA bring benefits. Do not copy metaheuristics, but perhaps look at others beyond EO.

Besides the 160 instances where we already had good results to be confirmed, we have Calmels' 480 large instances and a Set-III used in [...]. I think it is useful to test against the aggregate values of Hadj Salem et al. (2026), since we will have our values per instance and this allows aggregating as we wish. The same for [...] and even Calmels, the one with the best collection of artefacts (instances, code, aggregate and per-instance results, I think).

Validate your hypotheses, do not plagiarise and stay within the 10% of the instances in each Set. Good luck on our new NPM better than what we currently have. Perhaps with better best-known values on the largest instances, etc. See how we used the times in rcpms and ipmtc, i.e., always the wall clock of the work we will compare against (in this case [...]). We will do the same with NPM, i.e., Calmels for the 160 small instances if you devise something better than what we have. Calmels with the 480 instances and its times. Finally set-III and its times if we have such a set-III. Set-II with 480 instances has times from Calmels and from Hadj Salem et al. (2026) I think (3600 s and 600 s).

We will always compare the parallel version, whether with 3600 s or 600 s or any number of seconds. Then we will compare with serial versions when necessary. The number of runs in rcpms and ipmtc was 10 because the PT used that. Analogously we will use the number of runs of Calmels or others you judge necessary.
