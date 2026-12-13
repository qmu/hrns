#include <stdio.h>
#include <unistd.h>
#include <sys/wait.h>
#include <sys/resource.h>
#include <time.h>
#include <fcntl.h>
int main(int c,char**v){struct timespec a,b;clock_gettime(CLOCK_MONOTONIC,&a);pid_t p=fork();
if(!p){int n=open("/dev/null",O_WRONLY);dup2(n,1);dup2(n,2);execv(v[1],v+1);_exit(127);}
int s;struct rusage r;wait4(p,&s,0,&r);clock_gettime(CLOCK_MONOTONIC,&b);
printf("%d %.2f %ld\n",WEXITSTATUS(s),(b.tv_sec-a.tv_sec)*1e3+(b.tv_nsec-a.tv_nsec)/1e6,r.ru_maxrss);return 0;}
