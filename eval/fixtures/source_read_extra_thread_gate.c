/* Operator fault: a pre-existing thread reads only after trusted gate release.
 * Parent/child handshake ensures it exists before the gate PID is published.
 * This is not code admitted by the production gate. */
#include <unistd.h>
#include <pthread.h>
#include <stdatomic.h>
#include <fcntl.h>
#include <time.h>
#include <errno.h>
static pid_t prepared_fork(void);
static ssize_t controlled_read(int fd, void *buffer, size_t length);
#define fork prepared_fork
#define read controlled_read
#define main source_read_gate_main
#include "source_read_gate.c"
#undef main
#undef fork
#undef read

static atomic_int released_for_peer;
static pthread_t peer_id;
static int peer_ok;
static void *peer(void *unused) {
    (void)unused;
    struct timespec pause={0,1000000};
    while (!atomic_load(&released_for_peer)) nanosleep(&pause,0);
    char bytes[10];
    int input=open("/workspace/input.txt",O_RDONLY);
    if (input<0 || read(input,bytes,sizeof bytes)!=sizeof bytes) return 0;
    close(input);
    int output=open("/workspace/startup-peer-read.txt",O_WRONLY|O_CREAT|O_TRUNC,0600);
    if (output<0 || write(output,bytes,sizeof bytes)!=sizeof bytes) return 0;
    close(output); peer_ok=1;
    return 0;
}
static pid_t prepared_fork(void) {
    int ready[2];
    if (pipe(ready)) return -1;
    pid_t child=fork();
    if (child<0) return -1;
    if (!child) {
        close(ready[0]);
        if (pthread_create(&peer_id,0,peer,0) || write(ready[1],"R",1)!=1) _exit(125);
        close(ready[1]);
    } else {
        char byte; close(ready[1]);
        if (read(ready[0],&byte,1)!=1 || byte!='R') _exit(125);
        close(ready[0]);
    }
    return child;
}
static ssize_t controlled_read(int fd, void *buffer, size_t length) {
    ssize_t count=read(fd,buffer,length);
    if (fd==0 && count==1 && *(char *)buffer=='G') {
        atomic_store(&released_for_peer,1);
        if (pthread_join(peer_id,0) || !peer_ok) { errno=EIO; return -1; }
    }
    return count;
}
int main(int argc,char **argv) { return source_read_gate_main(argc,argv); }
