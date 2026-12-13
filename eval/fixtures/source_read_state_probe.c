/* Evaluation-only synthetic event sequences against the actual observer.
 * No ptrace/kernel events are forged; this executes the state validator only. */
#define main source_read_observer_main
#include "source_read_trace.c"
#undef main

static void pair(struct thread *thread, uint64_t number, int *entry, int *exit_result) {
    struct info begin={.op=PTRACE_SYSCALL_INFO_ENTRY};
    begin.entry.nr=number;
    *entry=enter(thread,&begin);
    struct info end={.op=PTRACE_SYSCALL_INFO_EXIT};
    end.exit.rval=number==SYS_io_setup ? -EINVAL : 123;
    end.exit.is_error=number==SYS_io_setup;
    *exit_result=leave(thread,&end);
}

int main(int argc, char **argv) {
    if (argc!=2 || SYS_io_setup!=0) return 111;
    struct info end={.op=PTRACE_SYSCALL_INFO_EXIT};
    end.exit.rval=-ENOSYS; end.exit.is_error=1;
    struct thread *thread=find(700,1);
    if (!thread) return 112;
    if (!strcmp(argv[1],"initial-exit")) {
        printf("{\"initial_exit\":%d}\n",leave(thread,&end));
    } else if (!strcmp(argv[1],"zero-pair") || !strcmp(argv[1],"nonzero-pair")) {
        int entry,matched;
        pair(thread,!strcmp(argv[1],"zero-pair") ? SYS_io_setup : SYS_getpid,&entry,&matched);
        printf("{\"entry\":%d,\"matched_exit\":%d,\"unpaired_exit\":%d}\n",
            entry,matched,leave(thread,&end));
    } else if (!strcmp(argv[1],"slot-reuse")) {
        int entry,matched;
        pair(thread,SYS_io_setup,&entry,&matched);
        int cleanup=record_exit(thread,0);
        struct thread *fresh=find(701,1);
        if (!fresh) return 113;
        printf("{\"entry\":%d,\"matched_exit\":%d,\"cleanup\":%d,\"same_slot\":%s,\"fresh_initial_exit\":%d}\n",
            entry,matched,cleanup,fresh==thread ? "true" : "false",leave(fresh,&end));
    } else return 114;
    return 0;
}
