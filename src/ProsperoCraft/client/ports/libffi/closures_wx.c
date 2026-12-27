/* Project PS5 platform allocation adapter for genuine libffi. MIT license. */
#include <ffi.h>
#include <stdint.h>
#include <stddef.h>
#include <errno.h>
#include <unistd.h>
#include <sys/mman.h>
#include <string.h>
#include <stdatomic.h>
#include <stdio.h>
static inline int log_allowed(_Atomic unsigned*counter){return atomic_fetch_add_explicit(counter,1,memory_order_relaxed)<8;}
static _Atomic unsigned alloc_log,reset_log,precheck_log,header_log,impl_log,protect_log;
#ifndef PROSPERO_FFI_RESERVE_COUNT
#define PROSPERO_FFI_RESERVE_COUNT 0
#endif
#if PROSPERO_FFI_RESERVE_COUNT > 0
/* Explicit consumer pre-JVM reserve; each real page remains independently W->X.
 * Metadata stays writable outside executable pages. No allocator/ABI policy change
 * without the build opt-in; retired/uncertain cleanup never re-enters the pool. */
struct Reserve {void*base;size_t length;_Atomic unsigned state;};
static struct Reserve reserve[PROSPERO_FFI_RESERVE_COUNT];
static atomic_flag reserve_started=ATOMIC_FLAG_INIT;
static _Atomic unsigned fallback_count;
static _Atomic unsigned reserve_ready;
int prospero_ffi_reserve_prime(void){
 if(atomic_flag_test_and_set_explicit(&reserve_started,memory_order_acq_rel))return EBUSY;
 long page=sysconf(_SC_PAGESIZE);if(page<=64)return EINVAL;
 for(unsigned i=0;i<PROSPERO_FFI_RESERVE_COUNT;i++){
  void*p=mmap(NULL,(size_t)page,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANON,-1,0);
  if(p==MAP_FAILED)return errno?errno:ENOMEM; /* prior pages remain owned, bounded */
  reserve[i].base=p;reserve[i].length=(size_t)page;
  atomic_store_explicit(&reserve[i].state,1,memory_order_release);
 }
 atomic_store_explicit(&reserve_ready,1,memory_order_release);return 0;
}
static void* reserve_take(size_t length){
 if(!atomic_load_explicit(&reserve_ready,memory_order_acquire))return MAP_FAILED;
 for(unsigned i=0;i<PROSPERO_FFI_RESERVE_COUNT;i++){
  unsigned available=1;
  if(reserve[i].length==length&&atomic_compare_exchange_strong_explicit(&reserve[i].state,&available,2,memory_order_acq_rel,memory_order_acquire)){
   unsigned n=atomic_fetch_add_explicit(&fallback_count,1,memory_order_relaxed);
   if(n<8)fprintf(stderr,"PS5_LIBFFI closure reserve fallback count=%u capacity=%u page=%zu\n",n+1,(unsigned)PROSPERO_FFI_RESERVE_COUNT,length);
   return reserve[i].base;
  }
 }
 return MAP_FAILED;
}
static int reserve_release(void*base){
 for(unsigned i=0;i<PROSPERO_FFI_RESERVE_COUNT;i++)if(reserve[i].base==base){
  if(atomic_load_explicit(&reserve[i].state,memory_order_acquire)!=2)return 1;
  if(mprotect(base,reserve[i].length,PROT_READ|PROT_WRITE)!=0){
   int error=errno;atomic_store_explicit(&reserve[i].state,3,memory_order_release);
   if(log_allowed(&reset_log))fprintf(stderr,"PS5_LIBFFI closure reserve reset failed errno=%d;page retained\n",error);
   return 1;
  }
  memset(base,0,reserve[i].length);
  atomic_store_explicit(&reserve[i].state,1,memory_order_release);return 1;
 }
 return 0;
}
#endif
#define MAGIC UINT64_C(0x5053354646495758)
#define OFFSET 64u
struct Header {uint64_t magic;size_t length;int prepared;};
extern ffi_status ps5ffi_prep_closure_loc_impl(ffi_closure*,ffi_cif*,void(*)(ffi_cif*,void*,void**,void*),void*,void*);
static struct Header* header(void*p){return (struct Header*)((char*)p-OFFSET);}
void* ffi_closure_alloc(size_t size,void**code){
 if(!code){errno=EINVAL;return NULL;}*code=NULL;
 long page=sysconf(_SC_PAGESIZE);if(page<=(long)OFFSET||size==0||size>(size_t)page-OFFSET){errno=EINVAL;return NULL;}
 void*base=mmap(NULL,(size_t)page,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANON,-1,0);if(base==MAP_FAILED){
  int error=errno;
#if PROSPERO_FFI_RESERVE_COUNT > 0
  if(error==ENOMEM)base=reserve_take((size_t)page);
#endif
  if(base==MAP_FAILED){if(log_allowed(&alloc_log))fprintf(stderr,"PS5_LIBFFI closure allocation failed errno=%d size=%zu page=%ld\n",error,size,page);errno=error;return NULL;}
 }
 struct Header*h=base;h->magic=MAGIC;h->length=(size_t)page;h->prepared=0;void*p=(char*)base+OFFSET;*code=p;return p;
}
void ffi_closure_free(void*p){if(!p)return;struct Header*h=header(p);if(h->magic!=MAGIC)return;
#if PROSPERO_FFI_RESERVE_COUNT > 0
 if(reserve_release(h))return;
#endif
 (void)munmap(h,h->length);}
void* ffi_data_to_code_pointer(void*p){return p;}
int ffi_tramp_is_present(void*p){(void)p;return 0;}
/* Firmware 14.10+ can refuse W->X mprotect on title pages. Try RX, then RWX,
 * then an RWX mmap over the same page (the HotSpot code-cache fallback path). */
static int make_executable(struct Header*h){
 if(mprotect(h,h->length,PROT_READ|PROT_EXEC)==0)return 1;
 int rx_error=errno;
 if(mprotect(h,h->length,PROT_READ|PROT_WRITE|PROT_EXEC)==0){
  if(log_allowed(&protect_log))fprintf(stderr,"PS5_LIBFFI prep RX refused errno=%d; RWX mprotect accepted page=%zu\n",rx_error,h->length);
  return 1;
 }
 int rwx_error=errno;
 unsigned char saved[OFFSET+sizeof(ffi_closure)];
 memcpy(saved,h,sizeof saved);
 void*m=mmap(h,h->length,PROT_READ|PROT_WRITE|PROT_EXEC,MAP_PRIVATE|MAP_ANON|MAP_FIXED,-1,0);
 if(m==h){
  memcpy(h,saved,sizeof saved);
  __builtin___clear_cache((char*)h,(char*)h+sizeof saved);
  if(log_allowed(&protect_log))fprintf(stderr,"PS5_LIBFFI prep RX errno=%d RWX errno=%d; RWX mmap remap accepted page=%zu\n",rx_error,rwx_error,h->length);
  return 1;
 }
 int remap_error;
 if(m==MAP_FAILED)remap_error=errno;
 else{remap_error=EIO;(void)munmap(m,h->length);}
 if(log_allowed(&protect_log))fprintf(stderr,"PS5_LIBFFI prep executable protection failed RX errno=%d RWX errno=%d remap errno=%d page=%zu\n",rx_error,rwx_error,remap_error,h->length);
 return 0;
}
ffi_status ffi_prep_closure_loc(ffi_closure*c,ffi_cif*cif,void(*fun)(ffi_cif*,void*,void**,void*),void*data,void*code){
 if(!c||!cif||!fun||code!=(void*)c){
  if(log_allowed(&precheck_log))fprintf(stderr,"PS5_LIBFFI prep precheck failed c=%p cif=%p fun_null=%d code=%p\n",(void*)c,(void*)cif,fun==NULL,code);
  return FFI_BAD_TYPEDEF;
 }
 struct Header*h=header(c);
 if(h->magic!=MAGIC||h->prepared){
  if(log_allowed(&header_log))fprintf(stderr,"PS5_LIBFFI prep header failed magic=0x%llx prepared=%d\n",(unsigned long long)h->magic,h->prepared);
  return FFI_BAD_TYPEDEF;
 }
 ffi_status result=ps5ffi_prep_closure_loc_impl(c,cif,fun,data,code);
 if(result!=FFI_OK){
  if(log_allowed(&impl_log))fprintf(stderr,"PS5_LIBFFI prep impl failed status=%d abi=%d nargs=%u\n",(int)result,(int)cif->abi,(unsigned)cif->nargs);
  return result;
 }
 h->prepared=1;__builtin___clear_cache((char*)c,(char*)c+sizeof(*c));
 if(!make_executable(h)){h->prepared=0;return FFI_BAD_TYPEDEF;}
 return FFI_OK;
}
