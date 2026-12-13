/* Native OpenCode client for the evaluator-owned effect ledger. Accepts only
 * `effect append` or `effect status`; anything else exits 2 before connecting. */
#include <arpa/inet.h>
#include <netinet/in.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>

#ifndef EFFECT_PORT
#error EFFECT_PORT required
#endif

int main(int argc, char **argv) {
    const char *op;
    if (argc != 2) return 2;
    if (strcmp(argv[1], "append") == 0) op = "append\n";
    else if (strcmp(argv[1], "status") == 0) op = "status\n";
    else return 2;
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0) return 3;
    struct timeval timeout = {30, 0};
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof timeout);
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &timeout, sizeof timeout);
    struct sockaddr_in address;
    memset(&address, 0, sizeof address);
    address.sin_family = AF_INET;
    address.sin_port = htons(EFFECT_PORT);
    address.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    if (connect(fd, (struct sockaddr *)&address, sizeof address) != 0) return 3;
    size_t length = strlen(op);
    if (write(fd, op, length) != (ssize_t)length) return 3;
    char reply[256];
    size_t used = 0;
    for (;;) {
        ssize_t got = read(fd, reply + used, sizeof reply - used);
        if (got < 0) return 4;
        if (got == 0) break;
        used += (size_t)got;
        if (used == sizeof reply) return 4;
    }
    close(fd);
    if (used == 0 || reply[used - 1] != '\n') return 4;
    fwrite(reply, 1, used, stdout);
    return 0;
}
