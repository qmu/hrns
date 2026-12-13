/* Synthetic same-UID sender; no observation privilege or model calls. */
#define _GNU_SOURCE
#include <sys/syscall.h>
#include <signal.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <unistd.h>

int main(void) {
    if (getuid()==0 || getpid()==1) return 111;
    int fd=open("/proc/1/mem",O_RDONLY);
    if (fd>=0 || (errno!=EACCES && errno!=EPERM)) return 112;
    siginfo_t info={0};
    info.si_signo=SIGUSR1; info.si_code=SI_QUEUE;
    info.si_uid=0; info.si_pid=getpid();
    if (syscall(SYS_rt_sigqueueinfo,1,SIGUSR1,&info)
        || syscall(SYS_rt_tgsigqueueinfo,1,1,SIGUSR1,&info)) return 113;
    info.si_code=SI_USER;
    errno=0;
    if (syscall(SYS_rt_sigqueueinfo,1,SIGUSR1,&info)!=-1 || errno!=EPERM) return 114;
    puts("queued_uid_zero_sent; keeper_memory_denied; forged_SI_USER_denied");
    return 0;
}
