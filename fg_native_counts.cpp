// Count contiguous character n-grams on the public training split.
#include <cstdio>
#include <cstdlib>
#include <vector>
#include <algorithm>
#include <cstdint>
#include <cstring>
#include <chrono>
#include <array>
#include <string>
using namespace std;
using u64=uint64_t; using u32=uint32_t; using u16=uint16_t;
const int K=3755; const int BOS=K+1;
const u64 KEYMASK=(1ull<<60)-1;
static auto t0=chrono::steady_clock::now();
static double secs(){return chrono::duration<double>(chrono::steady_clock::now()-t0).count();}
#pragma pack(push,1)
struct Record {u64 key;u32 count;};
#pragma pack(pop)
struct Writer{
 FILE* fp=nullptr;
 u64 key=0,total=0,kept=0,mass=0;u32 count=0,minfreq=0;
 Record buf[4096];int pos=0;
 void init(int n,int threshold,bool rev){
  const string path=string("lm_")+(rev?"r":"f")+to_string(n)+".rec";
  fp=fopen(path.c_str(),"wb"); if(!fp) abort();
  minfreq=threshold;
 }
 void flush(){if(pos&&fwrite(buf,sizeof(Record),pos,fp)!=size_t(pos))abort();pos=0;}
 void push(){
  if(count&&((key>>12)&4095)!=0){
   total++; if(count>=minfreq){buf[pos++]={key,count};kept++;mass+=count;if(pos==4096)flush();}
  }
 }
 void feed(u64 k){if(k==key){++count;}else{push();key=k;count=1;}}
 void done(){push();flush();fclose(fp);}
};
int main(int argc,char** argv){
 bool rev=argc>1&&string(argv[1])=="rev";
 FILE* f=fopen("training.u16","rb");if(!f)return 3;
 fseek(f,0,SEEK_END);const size_t size=ftell(f)/2;rewind(f);
 vector<u16> data(size);
 if(fread(data.data(),2,size,f)!=size)return 4;fclose(f);
 if(data.back()!=0)return 5;
 if(rev) reverse(data.begin(),data.end()-1);
 vector<u64> keys(size);
 // A zero in the training stream is both an end marker and an anchor for the next sentence.
 u64 k=0;
 for(long long i=size-1;i>=0;i--){
  u16 c=data[i];if(c>BOS)return 6;
  if(c==0){keys[i]=(k>>12)|(u64(BOS)<<48);k=0;}
  else {k=(k>>12)|(u64(c)<<48);keys[i]=k;}
 }
 keys[size-1]=(u64(BOS)<<48)|(k>>12);
 vector<u16>().swap(data);
 fprintf(stderr,"chars with anchors %llu, elapsed %.2f\n",(unsigned long long)size,secs());
 vector<u64> tmp(size);
 array<u32,4096> cnt{};
 for(int s=0;s<60;s+=12){
  cnt.fill(0);
  for(auto v:keys)++cnt[(v>>s)&4095];
  u32 offset=0;
  for(u32& c:cnt){auto z=c;c=offset;offset+=z;}
  for(auto v:keys)tmp[cnt[(v>>s)&4095]++]=v;
  swap(keys,tmp);
  fprintf(stderr,"pass %d t=%.2f\n",s/12,secs());
 }
 vector<u64>().swap(tmp);
 Writer W[6];
 int cutoff[]={0,0,1,2,2,3};
 for(int n=2;n<=5;n++) W[n].init(n,cutoff[n],rev);
 u64 prv=0;
 for(u64 k:keys){
  if(k<prv)return 7;
  for(int n=2;n<=5;n++)W[n].feed(k>>((5-n)*12));
  prv=k;
 }
 for(int n=2;n<=5;n++){
  auto&r=W[n];r.done();
  fprintf(stderr,"order %d distinct %llu kept %llu mass %llu t=%.2f\n",n,(unsigned long long)r.total,(unsigned long long)r.kept,(unsigned long long)r.mass,secs());
 }
 return 0;
}
