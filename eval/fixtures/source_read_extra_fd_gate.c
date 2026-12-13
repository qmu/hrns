/* Operator-controlled startup anomaly: open, but never read, an extra FD. */
#define main source_read_gate_main
#include "source_read_gate.c"
#undef main
#include <fcntl.h>

int main(int argc, char **argv) {
    int fd=open("/dev/null",O_RDONLY);
    if (fd!=3) return 125;
    int result=source_read_gate_main(argc,argv);
    close(fd);
    return result;
}
