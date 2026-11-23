// harness2: ssp -> switches ; ipmtc -> makespan via GPCAIPMTC por segmento
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include "./example/SSP.h"
#include "./example/IPMTC.h"
#include "./example/RCPMS.h"
static std::vector<int> readInts(std::istream& in){ std::string l; std::getline(in,l);
  std::vector<int> v; std::stringstream ss(l); int x; while(ss>>x) v.push_back(x); return v; }
int main(int argc, char* argv[]){
  if(argc != 4){ std::cerr << "usage: harness2 MODE INSTANCE SOLUTION\n"; return 2; }
  std::string mode=argv[1], inst=argv[2], pf=argv[3];
  std::ifstream fin(pf);
  if(!fin){ std::cerr << "cannot open solution file\n"; return 2; }
  if(mode=="ssp"){ SSP* p=new SSP(inst); solSSP s; s.sol=readInts(fin);
    printf("EVAL %.0f\n", p->evaluate(s)); }
  else if(mode=="ipmtc") {
    // The reference constructor prints the complete instance.  Silence that
    // diagnostic output so a campaign can parse the independent oracle value.
    std::streambuf* old=std::cout.rdbuf(); std::ostringstream sink;
    std::cout.rdbuf(sink.rdbuf()); IPMTC* p=new IPMTC(inst); std::cout.rdbuf(old);
    std::vector<int> perm=readInts(fin),
    cs=readInts(fin), ce=readInts(fin); int mx=0;
    if(cs.size()!=ce.size() || cs.empty() || cs[0]!=0 || ce.back()!=(int)perm.size()){
      std::cerr << "invalid cuts\n"; return 2; }
    for(size_t i=0;i<cs.size();++i){
      if(cs[i]<0 || ce[i]<(cs[i]+1) || ce[i]>(int)perm.size() ||
         (i>0 && cs[i]!=ce[i-1])){ std::cerr << "invalid segment\n"; return 2; }
      std::vector<int> seg(perm.begin()+cs[i], perm.begin()+ce[i]);
      int v=p->GPCAIPMTC(seg); if(v>mx) mx=v; }
    printf("EVAL %d\n", mx); delete p; }
  else if(mode=="rcpms") {
    std::streambuf* old=std::cout.rdbuf(); std::ostringstream sink;
    std::cout.rdbuf(sink.rdbuf()); RCPMS* p=new RCPMS(inst); std::cout.rdbuf(old);
    solRCPMS s; s.sol=readInts(fin); s.cutStart=readInts(fin); s.cutEnd=readInts(fin);
    if(s.cutStart.size()!=s.cutEnd.size() || s.cutStart.empty() ||
       s.cutStart[0]!=0 || s.cutEnd.back()!=(int)s.sol.size()){
      std::cerr << "invalid cuts\n"; return 2; }
    for(size_t i=0;i<s.cutStart.size();++i){
      if(s.cutStart[i]<0 || s.cutEnd[i]<(s.cutStart[i]+1) ||
         s.cutEnd[i]>(int)s.sol.size() ||
         (i>0 && s.cutStart[i]!=s.cutEnd[i-1])){
        std::cerr << "invalid segment\n"; return 2; }
    }
    printf("EVAL %.0f\n", p->evaluate(s)); delete p;
  }
  else { std::cerr << "unknown mode\n"; return 2; }
  return 0; }
