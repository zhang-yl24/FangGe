// Marginalised letter evidence for variable-spacing synthetic point-grid readings.
// No files, network or platform-specific image calls. All array bounds checked by Python driver.
#include <algorithm>
#include <cmath>

#ifdef _WIN32
#define FG_API __declspec(dllexport)
#else
#define FG_API __attribute__((visibility("default")))
#endif

#include <vector>
#include <cstddef>
#include <cstdint>
using namespace std;
using Byte=unsigned char;
extern "C" FG_API int mobile_evidence(int n,int stride,int step,int k,int chrom,int output,int threads,
 const Byte*image,const int*index,const int*columns,const Byte*Y,const Byte*C,const float*T,const float*U,
 const float*prior,float*loss,float*full){
 if(n<1||step<1||stride<k||k<1||threads<1)return -1;
 #pragma omp parallel num_threads(threads)
 {
  vector<float> values(k);
  #pragma omp for schedule(static)
  for(int j=0;j<n;j++){
   const int*pos=index+j*step;
   const int*pattern=columns+j*step;
   fill(values.begin(),values.end(),0.f);
   float base=0.f;
   for(int i=0;i<step&&pos[i]>=0;i++){
    const Byte*v=image+2*pos[i];
    const auto*yt=T+size_t(v[0])*256;
    const auto*yn=Y+size_t(pattern[i])*stride;
    base+=yt[0];
    if(chrom){
     const float*ct=U+size_t(v[1])*256;
     const auto*cn=C+size_t(pattern[i])*stride;
     base+=ct[0];
     for(int a=0;a<k;a++)values[a]+=yt[yn[a]]+ct[cn[a]];
    }else{
     for(int a=0;a<k;a++)values[a]+=yt[yn[a]];
    }
   }
   float low=1e12f;
   if(output)for(int a=0;a<k;a++)full[size_t(j)*k+a]=values[a]-base;
   for(int a=0;a<k;a++){values[a]+=prior[a];low=min(low,values[a]);}
   double s=0;
   for(int a=0;a<k;a++)if(values[a]<low+22.f)s+=expf(low-values[a]);
   loss[j]=low-logf(float(s))-base;
  }
 }
 return 0;
}
