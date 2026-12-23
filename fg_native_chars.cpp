// Offline experimental character-sequence scorer. No file or network inputs other than local n-gram counts.
#include <cstdint>
#include <cstdio>
#include <cmath>
#include <cstring>
#include <vector>
#include <array>
#include <algorithm>
#include <stdexcept>
#include <memory>
#include <string>

#ifdef _WIN32
#define FG_API __declspec(dllexport)
#else
#define FG_API __attribute__((visibility("default")))
#endif

using namespace std;
static string data_dir;
extern "C" FG_API void fg_set_data_dir(const char* root) {
 data_dir = root ? root : "";
}
#include <codecvt>
#include <locale>

using u64=uint64_t;using u32=uint32_t;using u16=uint16_t;
constexpr int K=3755, A=K+1, BOS=K+1;
constexpr u64 MASK=(1ull<<48)-1;
constexpr int DMAX=100;
#pragma pack(push,1)
struct Rec{u64 key;u32 ct;};
#pragma pack(pop)
struct Row{
 const Rec *a=nullptr,*b=nullptr;
 float weight=0,inv=0;
 bool empty()const{return !a||a==b;}
 float get(int c)const{
  if(empty())return 0;
  auto p=lower_bound(a,b,c,[](const Rec&r,int v){return int(r.key&4095)<v;});
  return p==b||int(p->key&4095)!=c?0:float(p->ct);
 }
};
struct Table{
 int n=0,shift=0;
 vector<Rec> rec; vector<int> cut;
 void init(int m,bool rev){
  n=m; const string file=string("lm_")+(rev?"r":"f")+to_string(n)+".rec";
  const auto path=data_dir+"/"+file;
#ifdef _WIN32
  FILE* f=_wfopen(wstring_convert<codecvt_utf8_utf16<wchar_t>>().from_bytes(path).c_str(),L"rb");
#else
  FILE* f=fopen(path.c_str(),"rb");
#endif
  if(!f)throw runtime_error(file);
  fseek(f,0,SEEK_END);long len=ftell(f);rewind(f);
  if(len<=0||len%sizeof(Rec)){fclose(f);throw runtime_error("bad record length");}
  rec.resize(len/sizeof(Rec));
  if(fread(rec.data(),sizeof(Rec),rec.size(),f)!=rec.size()){fclose(f);throw runtime_error("bad lm");}
  fclose(f);
  u64 prev=0;
  for(const auto& r:rec) {
   if((r.key&4095)>K || r.key<=prev || (r.key>>(12*(n-1)))>BOS || !r.ct)
      throw runtime_error("invalid character count");
   prev=r.key;
  }
  int bits=min(20,12*(n-1));shift=12*n-bits;
  cut.resize((1<<bits)+1);
  size_t k=0;
  for(size_t i=0;i<cut.size();i++){
   while(k<rec.size()&&(rec[k].key>>shift)<i)++k;
   cut[i]=int(k);
  }
 }
 Row row(u64 h,float tau)const{
  u64 target=(h&((1ull<<(12*(n-1)))-1))<<12;
  int ix=int(target>>shift);
  const Rec *a=rec.data()+cut[ix],*b=rec.data()+cut[ix+1];
  if(a==b)return {};
  if(n>2) {
   a=lower_bound(a,b,target,[](const Rec& r,u64 k){return r.key<k;});
   if(a==b||a->key>=target+4096)return {};
   const Rec* z=a;
   while(z<b&&z->key<target+4096)++z;
   b=z;
  }
  float total=0;
  for(auto p=a;p<b;p++)total+=float(p->ct);
  // Interpolate empirical counts with shorter histories; sparse high orders are pruned in training.
  float prior=tau*((b-a)*(n==2?.65f:n==3?1.9f:n==4?2.6f:3.4f)+(n==2?1.f:n==3?3.f:4.f));
  return {a,b,total/(total+prior),1.f/(total+prior)};
 }
};
struct Model{
 array<Table,6> tables;
 array<float,A> uni,uniform;
 vector<float> bi;
 int ord;
 float tau;
 void init(bool rev,int order,float softness){
  ord=order;tau=softness;
  for(int j=2;j<=max(ord,2);j++)tables[j].init(j,rev);
  uniform.fill(1.f/A);uni.fill(.1f);
  for(auto c:tables[2].rec)uni[c.key&4095]+=c.ct;
  double total=0;for(auto u:uni)total+=u;
  for(auto&u:uni)u=float(u/total);
  bi.resize((BOS+1)*A);
  for(int p=0;p<=BOS;p++){
   auto row=tables[2].row(p,tau);
   auto ptr=&bi[p*A];
   for(int j=0;j<A;j++)ptr[j]=uni[j]*(1-row.weight);
   for(auto z=row.a;z!=row.b;++z)ptr[z->key&4095]+=z->ct*row.inv;
  }
 }
 const float* root(u64 h,int order)const{return order<1?uniform.data():order==1?uni.data():&bi[(h&4095)*A];}
 float prob(u64 h,int token,int order)const{
  float p=root(h,order)[token];
  for(int n=3;n<=min(ord,order);n++){
   if(h<(1ull<<((n-2)*12)))break;
   auto r=tables[n].row(h,tau);
   p=(1-r.weight)*p+r.inv*r.get(token);
  }
  return p;
 }
 void dense(u64 h,int order,float* out)const{
  auto a=root(h,order);
  Row rows[6];float scale=1;
  for(int n=min(ord,order);n>=3;n--){
   if(h<(1ull<<((n-2)*12)))continue;
   auto r=tables[n].row(h,tau);
   rows[n]=r;rows[n].inv*=scale;scale*=1-r.weight;
  }
  for(int t=0;t<A;t++)out[t]=a[t]*scale;
  for(int n=3;n<=min(ord,order);n++)
   for(auto r=rows[n].a;r!=rows[n].b;r++)out[r->key&4095]+=r->ct*rows[n].inv;
 }
};
static unique_ptr<Model> LM[2];
static inline u64 extend(u64 h,int c){return ((h<<12)|c)&MASK;}
static inline float neglog(float x){return -logf(max(x,1e-32f));}

struct Config {
 int beam,order,keep,threads;
 float lm,slack,center,end,preview,unseen,scale;
 int reset,prior,cutoff,punct;
 float cap;
};
struct Cost{
 float low,hi,mid,inside,outer,add;
 inline float eval(float v)const{
  float z=v+add;
  float a=max(0.f,max(low-z,z-hi));
  float d=z-mid;
  return a*a*outer+d*d*inside;
 }
};
inline Cost getcost(float low,float high,float extra,float mu,Config c){
 float half=max((high-low)*.5f,0.f);
 float var=c.slack*c.slack+extra;
 return {low,high,(low+high)*.5f,.5f*c.scale*(c.center+(1.f-c.center)*extra/((half*half)+extra+1e-6f))/(var+half*half*.333333f),.5f*c.scale/var,mu};
}
struct Col{
 int f,prior=-1,next=-1;
 const float* z;
 float mu=0,var=0;
};
struct Step{vector<Col> cols;int first,last;int pending=0;};
struct Search {
 int L,F;Config cfg;const Model*m;
 vector<Step> steps;
 vector<int> first,last;
 vector<float> avg,var;
 Search(int n,int width,const int* ranges,const float* mat,Config opt,const Model* model):L(n),F(width),cfg(opt),m(model){
  steps.resize(L);first.assign(F,L);last.assign(F,-1);
  avg.assign(F,0);var.assign(F,0);
  int off=0;
  for(int i=0;i<L;i++){
   int x=ranges[i*2],nd=ranges[i*2+1];steps[i].first=x;steps[i].last=x+nd;
   for(int j=0;j<nd;j++){
    int f=x+j;if(f<0||f>=F)throw runtime_error("feature");
    steps[i].cols.push_back({f,-1,-1,mat+(off+j)*A,0,0});
    first[f]=min(first[f],i);last[f]=i;
   }
   off+=nd;
  }
  vector<int> carry(F,-1);
  for(int i=0;i<L;i++)for(auto&col:steps[i].cols){
   int f=col.f;
   if(first[f]<i)col.prior=carry[f];
   if(last[f]>i){
    if(steps[i].pending>=DMAX)throw runtime_error("overlap");
    carry[f]=steps[i].pending++;col.next=carry[f];
   }
  }
  for(int i=L-1;i>=0;--i)for(auto&col:steps[i].cols){
   if(first[col.f]==last[col.f])continue;
   col.mu=avg[col.f];col.var=var[col.f];
   double u=0,u2=0,sw=0;
   for(int j=1;j<=K;j++){
    float w=cfg.prior?m->uni[j]:1.f;
    u+=w*col.z[j];u2+=w*col.z[j]*col.z[j];sw+=w;
   }
   avg[col.f]+=u/sw;
   var[col.f]+=max(0.,u2/sw-u*u/(sw*sw))*cfg.unseen;
  }
 }
 struct State{
  u64 h=BOS; float fixed=0;
  array<float,DMAX> carry;
 };
 struct Cand{
  float f;int prev,token;
  bool operator<(const Cand&o)const{return f<o.f;}
 };
 void run(const float* bounds,int* answer,float* ansval,const float*external)const{
  int B=cfg.beam;
  vector<State> current(B),next(B);
  vector<int> back(L*B),tok(L*B);
  int nc=1;
  vector<Cand> heap;heap.reserve(B+4);
  alignas(16) float base[A],visual[A],future[A],probs[A];
  int sorted[A];
  for(int i=0;i<L;++i){
   auto &step=steps[i];
   const bool final=i==L-1;
   const bool end=cfg.end>0&&(final||(cfg.reset>0&&(i+1)%cfg.reset==0));
   heap.clear();
   int t0=cfg.punct?0:1;
   if(external)copy(external+i*A,external+(i+1)*A,base);else fill(base,base+A,0);
   vector<const Col*> remain;
   vector<Cost> costs;
   for(auto&col:step.cols){
    auto z=col.z;
    Cost cost=getcost(bounds[2*col.f],bounds[2*col.f+1],col.var,col.mu,cfg);
    if(col.prior<0&&col.next<0){for(int t=t0;t<A;t++)base[t]+=cost.eval(z[t]);}
    else{remain.push_back(&col);costs.push_back(cost);}
   }
   // Keep likely states using the already completed cells plus a partial-cell look-ahead.
   float worst=1e30f;
   bool gate=cfg.cutoff>0 || cfg.cap>0;
   int ns=A-t0;
   if(gate){
    float cut=cfg.cap>0?*min_element(base+t0,base+A)+cfg.cap:1e28f;
    ns=0;
    for(int t=t0;t<A;t++) if(base[t]<=cut)sorted[ns++]=t;
    auto cmp=[&](int a,int b){return base[a]<base[b]||(base[a]==base[b]&&a<b);};
    if(cfg.cutoff>0&&ns>cfg.cutoff){
     nth_element(sorted,sorted+cfg.cutoff,sorted+ns,cmp);
     ns=cfg.cutoff;
    }
    sort(sorted,sorted+ns,cmp);
   }
   for(int h=0;h<nc;h++){
    auto&st=current[h];float fixed=st.fixed;
    u64 state=(cfg.reset>0&&i%cfg.reset==0)?BOS:st.h;
    if(fixed>=worst||(gate&&(ns<1||fixed+base[sorted[0]]>=worst)))continue;
    bool light=gate&&ns<15;
    if(cfg.order&&!light) m->dense(state,cfg.order,probs);
    if(!remain.empty()){
     if(!gate||ns>300){copy(base,base+A,visual);fill(future,future+A,0);}
     else for(int u=0;u<ns;u++){int t=sorted[u];visual[t]=base[t];future[t]=0.f;}
    }
    for(size_t j=0;j<remain.size();j++){
     auto&col=*remain[j];auto cc=costs[j];
     auto z=col.z;
     if(col.prior>=0)cc.add+=st.carry[col.prior];
     float *acc=col.next<0?visual:future;
     if(!gate||ns>300){for(int t=t0;t<A;t++) acc[t]+=cc.eval(z[t]);}
     else for(int u=0;u<ns;u++){int t=sorted[u];acc[t]+=cc.eval(z[t]);}
    }
    float zmin=worst-fixed;
    float prob_min=cfg.order>0&&cfg.lm>0&&zmin<65.f*cfg.lm?expf(-zmin/cfg.lm):0.f;
    for(int u=0;u<ns;u++){
     int t=gate?sorted[u]:u+t0;
     if(gate&&fixed+base[t]>=worst)break;
     float score=fixed+(remain.empty()?base[t]:visual[t]+cfg.preview*future[t]);
     if(score>=worst)continue;
     if(cfg.order){
      float pr=light?m->prob(state,t,cfg.order):probs[t];
      if(pr<prob_min)continue;
      score+=cfg.lm*neglog(pr);
      if(score>=worst)continue;
      if(end&&t){score+=cfg.end*cfg.lm*neglog(m->prob(extend(state,t),0,cfg.order));if(score>=worst)continue;}
     }
     if((int)heap.size()==B){pop_heap(heap.begin(),heap.end());heap.pop_back();}
     heap.push_back({score,h,t});push_heap(heap.begin(),heap.end());
     if((int)heap.size()==B){
      worst=heap.front().f;
      zmin=worst-fixed;
      if(cfg.order&&cfg.lm>0)prob_min=zmin<65.f*cfg.lm?expf(-zmin/cfg.lm):0.f;
     }
    }
   }
   sort_heap(heap.begin(),heap.end());nc=(int)heap.size();
   for(int j=0;j<nc;j++){
    auto z=heap[j];
    auto&old=current[z.prev];auto&s=next[j];
    s.h=z.token==0?BOS:extend((cfg.reset>0&&i%cfg.reset==0)?BOS:old.h,z.token);
    float preview=0;
    for(size_t k=0;k<remain.size();k++){
     auto&col=*remain[k];if(col.next<0)continue;
     float v=col.z[z.token]+(col.prior<0?0:old.carry[col.prior]);
     s.carry[col.next]=v;
     preview+=costs[k].eval(v);
    }
    s.fixed=max(0.f,z.f-cfg.preview*preview);
    back[i*B+j]=z.prev;tok[i*B+j]=z.token;
   }
   current.swap(next);
  }
  for(int j=0;j<cfg.keep;j++){
   if(j>=nc){fill(answer+j*L,answer+(j+1)*L,0);ansval[j]=1e30f;continue;}
   int h=j;
   ansval[j]=current[j].fixed;
   for(int i=L-1;i>=0;i--){answer[j*L+i]=tok[i*B+h];h=back[i*B+h];}
  }
 }
};
extern "C"{
FG_API int init_lm(int rev,int order,float tau){
 try{if(rev<0||rev>1||order>5)return -3;LM[rev]=make_unique<Model>();LM[rev]->init(rev!=0,order,tau);return 0;}catch(...){return -1;}
}
FG_API int run_solver(int rev,int N,int L,int F,const int* ranges,const float* mat,const float* bounds,int* answer,float* ansval,Config* cfg,const float* external){
 if(!LM[rev]||L<1||L>120||cfg->keep>cfg->beam||cfg->beam<1||cfg->threads<1)return -2;
 try{
  Search engine(L,F,ranges,mat,*cfg,LM[rev].get());
  #pragma omp parallel for num_threads(cfg->threads) schedule(dynamic,1)
  for(int i=0;i<N;i++)engine.run(bounds+i*F*2,answer+i*cfg->keep*L,ansval+i*cfg->keep,external?(external+i*L*A):nullptr);
  return 0;
 }catch(...){return -1;}
}
FG_API int sentences(int rev,int order,int N,int L,const int* words,float* losses,float end,int reset,int threads){
 auto m=LM[rev].get(); if(!m)return -1;
 #pragma omp parallel for num_threads(threads) schedule(static)
 for(int i=0;i<N;i++){
  u64 h=BOS;float r=0;
  for(int j=0;j<L;j++){
   int t=words[i*L+j];
   if(reset>0&&j%reset==0)h=BOS;
   r+=neglog(m->prob(h,t,order));h=(t==0?BOS:extend(h,t));
   if(t&&end>0&&((reset>0&&(j+1)%reset==0)||j==L-1))r+=end*neglog(m->prob(h,0,order));
  }
  losses[i]=r;
 }
 return 0;
}
FG_API int distribution(int rev,int order,int N,int L,const int* words,float* probs){
 auto m=LM[rev].get();if(!m)return -1;
 for(int i=0;i<N;i++){
  u64 h=BOS;for(int j=0;j<L;j++)h=extend(h,words[i*L+j]);
  m->dense(h,order,probs+i*A);
 }
 return 0;
}
}
