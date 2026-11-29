/*
 * Compiled kernel of the SSP-NPM solvers, loaded by npmx.py.
 *
 * KTNS evaluation of machine sequences, sequence costs under makespan, TFT and tool switches,
 * best insertion, a local search, and exact single-machine solvers for tool switches and total
 * flow time (depth-first search with the spanning-tree bound), used as machine subproblems by
 * the exact method and PX-EO. Tool sets are 128-bit masks.
 */


#include <stdint.h>
#include <string.h>
#include <stdlib.h>
#include <time.h>

typedef struct { uint64_t lo, hi; } bits;
#ifdef _WIN32
#define NPMX_API __declspec(dllexport)
#else
#define NPMX_API
#endif

static inline bits bor(bits a, bits b){ bits r={a.lo|b.lo,a.hi|b.hi}; return r; }
static inline bits band(bits a, bits b){ bits r={a.lo&b.lo,a.hi&b.hi}; return r; }
static inline bits bnot(bits a){ bits r={~a.lo,~a.hi}; return r; }
static inline int bpop(bits a){ return __builtin_popcountll(a.lo)+__builtin_popcountll(a.hi); }
static inline int bany(bits a){ return (a.lo|a.hi)!=0; }
static inline int bget(bits a,int t){ return t<64 ? (a.lo>>t)&1 : (a.hi>>(t-64))&1; }
static inline void bset(bits*a,int t){ if(t<64) a->lo|=1ULL<<t; else a->hi|=1ULL<<(t-64); }
static inline void bclr(bits*a,int t){ if(t<64) a->lo&=~(1ULL<<t); else a->hi&=~(1ULL<<(t-64)); }

static double now_sec(void){ return (double)clock()/(double)CLOCKS_PER_SEC; }

/* Exported: KTNS insertions before each job of a sequence for a magazine of capacity cap. */
NPMX_API int ktns_eval(const bits *tools, int T, const int *seq, int n, int cap, int *ins)
{
    if (n==0) return 0;

    static int16_t nxt_static[131*130];
    int16_t *nxt = (n+1)*T <= 131*130 ? nxt_static : (int16_t*)malloc(sizeof(int16_t)*(size_t)(n+1)*T);
    for (int t=0;t<T;t++) nxt[n*T+t]= (int16_t)0x7fff;
    for (int i=n-1;i>=0;i--){
        bits r = tools[seq[i]];
        for (int t=0;t<T;t++) nxt[i*T+t] = bget(r,t) ? (int16_t)i : nxt[(i+1)*T+t];
    }
    bits mag = tools[seq[0]];

    {
        int room = cap - bpop(mag);
        while (room>0){
            int best=-1, bestv=0x7fff;
            for (int t=0;t<T;t++) if(!bget(mag,t) && nxt[1*T+t]<bestv){ bestv=nxt[1*T+t]; best=t; }
            if (best<0 || bestv==0x7fff) break;
            bset(&mag,best); room--;
        }
    }
    int total=0; ins[0]=0;
    for (int i=1;i<n;i++){
        bits r = tools[seq[i]];
        bits missing = band(r, bnot(mag));
        int k = bpop(missing); ins[i]=k; total+=k;
        mag = bor(mag, r);
        int over = bpop(mag) - cap;
        while (over>0){

            int worst=-1, worstv=-1;
            bits cand = band(mag, bnot(r));
            uint64_t w = cand.lo; while (w){ int t=__builtin_ctzll(w); w&=w-1; int v=nxt[(i+1)*T+t]; if (v>worstv){worstv=v; worst=t;} }
            w = cand.hi; while (w){ int t=64+__builtin_ctzll(w); w&=w-1; int v=nxt[(i+1)*T+t]; if (v>worstv){worstv=v; worst=t;} }
            bclr(&mag,worst); over--;
        }
    }
    if (nxt!=nxt_static) free(nxt);
    return total;
}

/* Lower bound on the insertions still needed to complete a partial sequence. */
static int extra_insertions_lb(const bits *tools, int T, int cap, const int *jobs, int n, const int *seq, int d,
                               bits used, bits Tpref, bits Tall, int zprefix)
{
    int notyet = bpop(band(Tall, bnot(Tpref)));
    int lb = 0;
    if (bpop(Tpref) > cap) lb = notyet; else { int v = bpop(Tall) - cap - zprefix; lb = v>0? v:0; }
    if (d==0) return lb;
    bits Trem = (bits){0,0};
    for (int a=0;a<n;a++) if(!bget(used,a)) Trem = bor(Trem, tools[jobs[a]]);
    bits A = bor(tools[jobs[seq[d-1]]], Trem);
    int s4 = bpop(band(Tpref, A)) + (cap - bpop(Tpref) > 0 ? cap - bpop(Tpref) : 0);
    int lb4 = bpop(A) - (s4 < cap ? s4 : cap);
    if (lb4 > lb) lb = lb4;
    bits pre = (bits){0,0};
    bits post[130]; post[d] = (bits){0,0};
    for (int q=d-1;q>=0;q--) post[q] = bor(post[q+1], tools[jobs[seq[q]]]);
    int slack = zprefix - bpop(Tpref) + cap; if (slack<0) slack=0;
    for (int p=0;p<d;p++){
        bits Tp = tools[jobs[seq[p]]];
        bits preP = bor(pre, Tp);
        bits postP = post[p];
        int gamma = bpop(band(band(preP, postP), bnot(Tp))) - slack; if (gamma<0) gamma=0;
        int base = bpop(Tp) + gamma;
        int extra = 0;
        for (int a=0;a<n;a++) if(!bget(used,a)){
            bits Tj = tools[jobs[a]];
            int before = bpop(band(band(Tj, postP), bnot(preP)));
            int after  = bpop(band(band(Tj, preP), bnot(postP)));
            int v = before < after ? before : after;
            if (v > extra) extra = v;
        }
        int need = base + extra - cap;
        if (need > lb) lb = need;
        pre = preP;
    }
    return lb;
}

typedef struct {
    const bits *tools; int T; int cap;
    int n; int *jobs;
    int *seq; int depth;
    bits used_jobs;
    bits Tall;
    int ub; int *best; int found;
    long long nodes; long long node_limit; double deadline; int timed_out;
    int *ins;

    int *w;
} ssp_ctx;

/* Spanning-tree lower bound of Crama et al. on the remaining insertions. */
static int mst_bound(ssp_ctx *c, int last_pos)
{
    int n=c->n; int cnt=0; int idx[130];
    if (last_pos>=0) idx[cnt++]=last_pos;
    for (int a=0;a<n;a++) if(!bget(c->used_jobs,a)) idx[cnt++]=a;
    if (cnt<=1) return 0;
    int key[130]; char in[130];
    for (int i=0;i<cnt;i++){ key[i]=c->w[idx[0]*n+idx[i]]; in[i]=0; }
    in[0]=1; int tot=0;
    for (int it=1;it<cnt;it++){
        int b=-1,bv=1<<30;
        for (int i=0;i<cnt;i++) if(!in[i] && key[i]<bv){ bv=key[i]; b=i; }
        in[b]=1; tot+=bv;
        for (int i=0;i<cnt;i++) if(!in[i]){ int v=c->w[idx[b]*n+idx[i]]; if(v<key[i]) key[i]=v; }
    }
    return tot;
}

/* Depth-first extension of a partial sequence for the tool-switch problem, with bounds. */
static void ssp_rec(ssp_ctx *c, int zprefix, bits Tpref)
{
    if (c->timed_out) return;
    c->nodes++;
    if ((c->nodes & 1023)==0 && now_sec()>c->deadline){ c->timed_out=1; return; }
    if (c->node_limit && c->nodes>c->node_limit){ c->timed_out=1; return; }
    int d=c->depth, n=c->n;
    if (d==n){
        if (zprefix < c->ub){ c->ub=zprefix; memcpy(c->best,c->seq,sizeof(int)*n); c->found=1; }
        return;
    }
    int lb = zprefix + extra_insertions_lb(c->tools, c->T, c->cap, c->jobs, n, c->seq, d, c->used_jobs, Tpref, c->Tall, zprefix);
    if (lb >= c->ub) return;
    int lb3 = zprefix + mst_bound(c, d>0 ? c->seq[d-1] : -1);
    if (lb3>lb) lb=lb3;
    if (lb >= c->ub) return;

    int order[130], score[130], k=0;
    bits lastR = d>0 ? c->tools[c->jobs[c->seq[d-1]]] : (bits){0,0};
    for (int a=0;a<n;a++) if(!bget(c->used_jobs,a)){
        int s = d>0 ? bpop(band(c->tools[c->jobs[a]], lastR)) : -bpop(c->tools[c->jobs[a]]);
        order[k]=a; score[k]=s; k++;
    }
    for (int i=1;i<k;i++){ int o=order[i], s=score[i], j=i-1; while(j>=0 && score[j]<s){ order[j+1]=order[j]; score[j+1]=score[j]; j--; } order[j+1]=o; score[j+1]=s; }

    for (int i=0;i<k;i++){
        int a=order[i];
        c->seq[d]=a; bset(&c->used_jobs,a); c->depth=d+1;

        int idxseq[130]; for(int q=0;q<=d;q++) idxseq[q]=c->jobs[c->seq[q]];
        int z = ktns_eval(c->tools,c->T,idxseq,d+1,c->cap,c->ins);

        int skip=0;
        if (d>0 && c->ins[d]==0 && c->seq[d-1] > a) skip=1;
        if (!skip) ssp_rec(c, z, bor(Tpref, c->tools[c->jobs[a]]));
        bclr(&c->used_jobs,a); c->depth=d;
        if (c->timed_out) return;
    }
}

/* Exported: exact minimum tool switches of a job set on one machine within a time limit;
      returns the value, the sequence and whether optimality was proved. */
NPMX_API int ssp_exact(const bits *tools, int T, int cap, const int *jobs, int n,
              int ub_in, const int *seq_in, double time_limit, long long node_limit,
              int *seq_out, int *status, long long *nodes_out)
{
    ssp_ctx c; memset(&c,0,sizeof c);
    c.tools=tools; c.T=T; c.cap=cap; c.n=n; c.jobs=(int*)jobs;
    c.seq=(int*)malloc(sizeof(int)*(n+1)); c.best=(int*)malloc(sizeof(int)*(n+1));
    c.ins=(int*)malloc(sizeof(int)*(n+1)); c.w=(int*)malloc(sizeof(int)*n*n);
    c.Tall=(bits){0,0};
    for (int a=0;a<n;a++) c.Tall=bor(c.Tall,tools[jobs[a]]);
    for (int a=0;a<n;a++) for (int b=0;b<n;b++){ int v=bpop(bor(tools[jobs[a]],tools[jobs[b]]))-cap; c.w[a*n+b]= v>0?v:0; }
    c.ub = ub_in; c.found=0;
    if (seq_in){ memcpy(c.best,seq_in,sizeof(int)*n); c.found=1; }
    c.deadline = now_sec()+time_limit; c.node_limit=node_limit;
    if (n<=1){ c.ub=0; for(int i=0;i<n;i++) c.best[i]=i; c.found=1; }
    else ssp_rec(&c, 0, (bits){0,0});
    *status = c.timed_out ? 0 : 1;
    *nodes_out = c.nodes;
    if (c.found) memcpy(seq_out,c.best,sizeof(int)*n);
    int r=c.ub; free(c.seq); free(c.best); free(c.ins); free(c.w); return r;
}

typedef struct {
    const bits *tools; int T; int cap; int sw; const int *p;
    int n; const int *jobs; int *seq; int depth; bits used; bits Tall;
    long long ub; int *best; int found; long long nodes, node_limit; double deadline; int timed_out;
    int *ins; int *psorted;
} tft_ctx;

/* Depth-first extension of a partial sequence for total flow time, with bounds. */
static void tft_rec(tft_ctx *c, long long cost_prefix, bits Tpref)
{
    if (c->timed_out) return;
    c->nodes++;
    if ((c->nodes & 1023)==0 && now_sec()>c->deadline){ c->timed_out=1; return; }
    if (c->node_limit && c->nodes>c->node_limit){ c->timed_out=1; return; }
    int d=c->depth, n=c->n;
    if (d==n){ if (cost_prefix < c->ub){ c->ub=cost_prefix; memcpy(c->best,c->seq,sizeof(int)*n); c->found=1;} return; }

    int rem[130], k=0;
    for (int a=0;a<n;a++) if(!bget(c->used,a)) rem[k++]=c->p[c->jobs[a]];

    for (int i=1;i<k;i++){ int v=rem[i], j=i-1; while(j>=0 && rem[j]>v){ rem[j+1]=rem[j]; j--; } rem[j+1]=v; }
    long long lb = cost_prefix;
    for (int i=0;i<k;i++) lb += (long long)(k-i) * rem[i];
    int zp=0; for (int q=0;q<d;q++) zp += c->ins[q];
    int mins = extra_insertions_lb(c->tools, c->T, c->cap, c->jobs, n, c->seq, d, c->used, Tpref, c->Tall, zp);
    if (mins<0) mins=0;

    for (int i=0;i<mins;i++) lb += (long long)c->sw * (1 + i / (c->cap>0?c->cap:1)) ;
    if (lb >= c->ub) return;
    int order[130], score[130]; k=0;
    bits lastR = d>0 ? c->tools[c->jobs[c->seq[d-1]]] : (bits){0,0};
    for (int a=0;a<n;a++) if(!bget(c->used,a)){
        int s = (d>0 ? bpop(band(c->tools[c->jobs[a]], lastR))*4 : 0) - c->p[c->jobs[a]];
        order[k]=a; score[k]=s; k++;
    }
    for (int i=1;i<k;i++){ int o=order[i], s=score[i], j=i-1; while(j>=0 && score[j]<s){ order[j+1]=order[j]; score[j+1]=score[j]; j--; } order[j+1]=o; score[j+1]=s; }
    for (int i=0;i<k;i++){
        int a=order[i];
        c->seq[d]=a; bset(&c->used,a); c->depth=d+1;
        int idxseq[130]; for(int q=0;q<=d;q++) idxseq[q]=c->jobs[c->seq[q]];
        ktns_eval(c->tools,c->T,idxseq,d+1,c->cap,c->ins);
        long long cost=0;
        for (int q=0;q<=d;q++) cost += (long long)(n-q) * (c->p[c->jobs[c->seq[q]]] + c->sw*c->ins[q]);
        tft_rec(c, cost, bor(Tpref, c->tools[c->jobs[a]]));
        bclr(&c->used,a); c->depth=d;
        if (c->timed_out) return;
    }
}

/* Exported: exact minimum total flow time of a job set on one machine within a time limit. */
NPMX_API long long tft_exact(const bits *tools, int T, int cap, int sw, const int *p, const int *jobs, int n,
                    long long ub_in, const int *seq_in, double time_limit, long long node_limit,
                    int *seq_out, int *status, long long *nodes_out)
{
    tft_ctx c; memset(&c,0,sizeof c);
    c.tools=tools; c.T=T; c.cap=cap; c.sw=sw; c.p=p; c.n=n; c.jobs=jobs;
    c.seq=(int*)malloc(sizeof(int)*(n+1)); c.best=(int*)malloc(sizeof(int)*(n+1)); c.ins=(int*)malloc(sizeof(int)*(n+1));
    c.Tall=(bits){0,0}; for (int a=0;a<n;a++) c.Tall=bor(c.Tall,tools[jobs[a]]);
    c.ub=ub_in; if (seq_in){ memcpy(c.best,seq_in,sizeof(int)*n); c.found=1; }
    c.deadline=now_sec()+time_limit; c.node_limit=node_limit;
    if (n==0){ c.ub=0; c.found=1; }
    else tft_rec(&c, 0, (bits){0,0});
    *status = c.timed_out?0:1; *nodes_out=c.nodes;
    if (c.found) memcpy(seq_out,c.best,sizeof(int)*n);
    long long r=c.ub; free(c.seq); free(c.best); free(c.ins); return r;
}

/* Exported: cost of a sequence under objective obj (0 tool switches, 1 completion time, 2 total flow time). */
NPMX_API long long seq_cost(const bits *tools, int T, const int *seq, int n, int cap, int sw, const int *p, int obj)
{
    if (n==0) return 0;
    int *ins = (int*)malloc(sizeof(int)*n);
    int z = ktns_eval(tools,T,seq,n,cap,ins);
    long long r=0;
    if (obj==0) r=z;
    else if (obj==1){ for(int i=0;i<n;i++) r+=p[seq[i]]; r+= (long long)sw*z; }
    else { long long c=0; for(int i=0;i<n;i++){ c+=p[seq[i]]+ (long long)sw*ins[i]; r+=c; } }
    free(ins); return r;
}

/* Exported: best position to insert a job into a sequence under objective obj. */
NPMX_API long long best_insertion(const bits *tools, int T, const int *seq, int n, int cap, int sw, const int *p, int obj,
                         int job, int *pos_out)
{
    int *tmp=(int*)malloc(sizeof(int)*(n+1));
    long long best=-1; int bpos=0;
    for (int pos=0; pos<=n; pos++){
        for (int i=0,k=0;i<=n;i++){ if(i==pos) tmp[i]=job; else tmp[i]=seq[k++]; }
        long long c=seq_cost(tools,T,tmp,n+1,cap,sw,p,obj);
        if (best<0 || c<best){ best=c; bpos=pos; }
    }
    free(tmp); *pos_out=bpos; return best;
}

/* Exported: first-improvement local search of one machine sequence over relocations of blocks of one
   to three jobs and inversions of subsequences. */
NPMX_API long long local_search_seq(const bits *tools, int T, int *seq, int n, int cap, int sw, const int *p, int obj, int max_iter)
{
    if (n<3) return seq_cost(tools,T,seq,n,cap,sw,p,obj);
    int *tmp=(int*)malloc(sizeof(int)*n);
    long long cur=seq_cost(tools,T,seq,n,cap,sw,p,obj);
    int improved=1, it=0;
    while (improved && it<max_iter){
        improved=0; it++;

        for (int len=1; len<=3 && !improved; len++)
        for (int i=0; i+len<=n && !improved; i++)
        for (int j=0; j<=n-len && !improved; j++){
            if (j==i) continue;

            int k=0;
            for (int q=0;q<n;q++){ if(q>=i && q<i+len) continue; if (k==j){ for(int b=0;b<len;b++) tmp[k++]=seq[i+b]; } tmp[k++]=seq[q]; }
            if (k<n){ for(int b=0;b<len;b++) tmp[k++]=seq[i+b]; }
            long long c=seq_cost(tools,T,tmp,n,cap,sw,p,obj);
            if (c<cur){ cur=c; memcpy(seq,tmp,sizeof(int)*n); improved=1; }
        }

        for (int i=0;i<n-1 && !improved;i++)
        for (int j=i+1;j<n && !improved;j++){
            memcpy(tmp,seq,sizeof(int)*n);
            for (int a=i,b=j;a<b;a++,b--){ int x=tmp[a]; tmp[a]=tmp[b]; tmp[b]=x; }
            long long c=seq_cost(tools,T,tmp,n,cap,sw,p,obj);
            if (c<cur){ cur=c; memcpy(seq,tmp,sizeof(int)*n); improved=1; }
        }
    }
    free(tmp); return cur;
}
