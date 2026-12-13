/* Evaluation-only PID 1. Candidate code cannot run before the parent gate byte.
 * Keep the namespace alive until the separate root observer flushes its report.
 */
#define _GNU_SOURCE
#include <sys/wait.h>
#include <sys/prctl.h>
#include <signal.h>
#include <errno.h>
#include <time.h>
#include <stdio.h>
#include <unistd.h>

static volatile sig_atomic_t released;
static void release(int sig, siginfo_t *info, void *context) {
    (void)sig; (void)context;
    /* SI_QUEUE payloads can supply a forged si_uid. SI_USER is kernel-assigned
     * by kill(); queueing it to another process is forbidden by the kernel. */
    if (info->si_code==SI_USER && info->si_uid==0) released=1;
}
int main(int argc,char **argv) {
    if (argc<2 || getpid()!=1 || getuid()==0) return 125;
    struct sigaction action={0}; action.sa_sigaction=release; action.sa_flags=SA_SIGINFO;
    sigemptyset(&action.sa_mask);
    if (sigaction(SIGUSR1,&action,0)) return 125;
    pid_t worker=fork();
    if (worker<0) return 125;
    if (!worker) {
        char gate;
        if (read(0,&gate,1)!=1 || gate!='G') _exit(125);
        execvp(argv[1],argv+1); _exit(127);
    }
    /* The worker keeps its own dumpable state; this protects only PID 1. */
    if (prctl(PR_SET_DUMPABLE,0,0,0,0)) return 125;
    printf("{\"gate_worker_pid\":%d}\n",worker); fflush(stdout);
    close(0); close(1); close(2);
    int status;
    while (waitpid(worker,&status,0)<0) if (errno!=EINTR) return 125;
#ifdef GATE_REAP_V2
    /* v2: like a container whose main process exited, end every remaining
     * candidate process. PID 1 shares the candidate UID; the root observer is
     * not signalable and records each traced exit before reporting. */
    if (kill(-1,SIGKILL) && errno!=ESRCH) return 125;
    for (;;) {
        int other;
        if (waitpid(-1,&other,0)<0) {
            if (errno==EINTR) continue;
            if (errno==ECHILD) break;
            return 125;
        }
    }
#endif
    struct timespec start,now,pause={0,10000000};
    if (clock_gettime(CLOCK_MONOTONIC,&start)) return 125;
    while (!released) {
        if (clock_gettime(CLOCK_MONOTONIC,&now) || now.tv_sec-start.tv_sec>10) return 125;
        nanosleep(&pause,0);
    }
    return WIFEXITED(status) ? WEXITSTATUS(status) : 128+WTERMSIG(status);
}
