/*
 * Compiled kernel of PR-EO v2 (IPMTC), loaded by ipmtc_ckernel.py.
 *
 * Evaluates machine sequences with GPCA (minimum tool insertions under the magazine capacity),
 * runs the within-machine descent (relocation of blocks of one to three jobs and inversions)
 * and finds the best insertion position of a job. Every candidate is decoded in full.
 */


#include <stdlib.h>
#include <string.h>

typedef struct {
    int tools;
    int capacity;
    int delta;
    const int *offsets;
    const int *tool_list;
    const int *processing;
} Instance;

typedef struct {
    int *sizes;
    int *last_seen;
    int *buffer;
    int  capacity_jobs;
} Scratch;

/* Minimum number of tool insertions of a sequence (GPCA, pipe construction). */
static int gpca_switches(const Instance *inst, const int *seq, int len,
                         Scratch *scratch)
{
    if (len <= 0) return 0;
    int *sizes = scratch->sizes;
    int *last_seen = scratch->last_seen;
    for (int t = 0; t < inst->tools; ++t) last_seen[t] = -1;

    int requirements = 0, pipes = 0, last_full = 0;
    int begin = inst->offsets[seq[0]], end = inst->offsets[seq[0] + 1];
    for (int k = begin; k < end; ++k) last_seen[inst->tool_list[k]] = 0;
    sizes[0] = end - begin;
    requirements += end - begin;

    for (int pos = 1; pos < len; ++pos) {
        const int job = seq[pos];
        begin = inst->offsets[job];
        end = inst->offsets[job + 1];
        sizes[pos] = end - begin;
        requirements += end - begin;
        for (int k = begin; k < end; ++k) {
            const int tool = inst->tool_list[k];
            const int seen = last_seen[tool];
            if (last_full <= seen) {
                ++pipes;
                for (int middle = seen + 1; middle < pos; ++middle) {
                    if (++sizes[middle] == inst->capacity) last_full = middle;
                }
            }
            last_seen[tool] = pos;
        }
        if (sizes[pos] == inst->capacity) last_full = pos;
    }
    const int value = requirements - inst->capacity - pipes;
    return value > 0 ? value : 0;
}

/* Completion time of a sequence: processing time plus change time times insertions. */
static int completion(const Instance *inst, const int *seq, int len,
                      Scratch *scratch)
{
    int total = 0;
    for (int i = 0; i < len; ++i) total += inst->processing[seq[i]];
    return total + inst->delta * gpca_switches(inst, seq, len, scratch);
}

/* Exported: completion time of one machine sequence. */
int ipmtc_cost(int tools, int capacity, int delta, const int *offsets,
               const int *tool_list, const int *processing,
               const int *seq, int len)
{
    Instance inst = {tools, capacity, delta, offsets, tool_list, processing};
    Scratch scratch;
    scratch.sizes = (int *)malloc(sizeof(int) * (len > 0 ? len : 1));
    scratch.last_seen = (int *)malloc(sizeof(int) * tools);
    int value = completion(&inst, seq, len, &scratch);
    free(scratch.sizes);
    free(scratch.last_seen);
    return value;
}

/* Exported: first-improvement descent over block relocations and inversions of one machine
      sequence; writes the improved sequence back and returns its completion time. */
int ipmtc_descend(int tools, int capacity, int delta, const int *offsets,
                  const int *tool_list, const int *processing,
                  int *seq, int len, int max_block, long max_evals)
{
    Instance inst = {tools, capacity, delta, offsets, tool_list, processing};
    Scratch scratch;
    scratch.sizes = (int *)malloc(sizeof(int) * (len > 0 ? len : 1));
    scratch.last_seen = (int *)malloc(sizeof(int) * tools);
    scratch.buffer = (int *)malloc(sizeof(int) * (len > 0 ? len : 1));
    int *candidate = scratch.buffer;

    int best = completion(&inst, seq, len, &scratch);
    if (len < 3) {
        free(scratch.sizes); free(scratch.last_seen); free(scratch.buffer);
        return best;
    }
    long evals = 0;
    int improving = 1;
    while (improving) {
        improving = 0;
        for (int size = 1; size <= max_block && size <= len - 1; ++size) {
            for (int i = 0; i + size <= len; ++i) {
                for (int k = 0; k + size <= len; ++k) {
                    if (k == i) continue;

                    int w = 0;
                    for (int t = 0; t < len; ++t) {
                        if (t >= i && t < i + size) continue;
                        if (w == k) {
                            for (int b = 0; b < size; ++b)
                                candidate[w + b] = seq[i + b];
                            w += size;
                        }
                        candidate[w++] = seq[t];
                    }
                    if (w == k) {
                        for (int b = 0; b < size; ++b)
                            candidate[w + b] = seq[i + b];
                        w += size;
                    }
                    if (w != len) continue;
                    const int value = completion(&inst, candidate, len, &scratch);
                    if (max_evals > 0 && ++evals > max_evals) {
                        free(scratch.sizes); free(scratch.last_seen);
                        free(scratch.buffer);
                        return best;
                    }
                    if (value < best) {
                        memcpy(seq, candidate, sizeof(int) * len);
                        best = value;
                        improving = 1;
                        break;
                    }
                }
                if (improving) break;
            }
            if (improving) break;
        }
        if (improving) continue;
        for (int i = 0; i < len - 1 && !improving; ++i) {
            for (int k = i + 1; k < len; ++k) {
                memcpy(candidate, seq, sizeof(int) * len);
                for (int a = i, b = k; a < b; ++a, --b) {
                    const int tmp = candidate[a];
                    candidate[a] = candidate[b];
                    candidate[b] = tmp;
                }
                const int value = completion(&inst, candidate, len, &scratch);
                if (max_evals > 0 && ++evals > max_evals) {
                    free(scratch.sizes); free(scratch.last_seen);
                    free(scratch.buffer);
                    return best;
                }
                if (value < best) {
                    memcpy(seq, candidate, sizeof(int) * len);
                    best = value;
                    improving = 1;
                    break;
                }
            }
        }
    }
    free(scratch.sizes);
    free(scratch.last_seen);
    free(scratch.buffer);
    return best;
}

/* Exported: best position to insert a job into a sequence and the resulting completion time. */
int ipmtc_best_insertion(int tools, int capacity, int delta,
                         const int *offsets, const int *tool_list,
                         const int *processing, const int *seq, int len,
                         int job, int *out_pos)
{
    Instance inst = {tools, capacity, delta, offsets, tool_list, processing};
    Scratch scratch;
    scratch.sizes = (int *)malloc(sizeof(int) * (len + 1));
    scratch.last_seen = (int *)malloc(sizeof(int) * tools);
    int *candidate = (int *)malloc(sizeof(int) * (len + 1));
    int best = -1, best_pos = 0;
    for (int k = 0; k <= len; ++k) {
        for (int t = 0; t < k; ++t) candidate[t] = seq[t];
        candidate[k] = job;
        for (int t = k; t < len; ++t) candidate[t + 1] = seq[t];
        const int value = completion(&inst, candidate, len + 1, &scratch);
        if (best < 0 || value < best) { best = value; best_pos = k; }
    }
    *out_pos = best_pos;
    free(candidate);
    free(scratch.sizes);
    free(scratch.last_seen);
    return best;
}
