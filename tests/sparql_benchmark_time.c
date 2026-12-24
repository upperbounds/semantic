/* Run one command from a small process so the Python runner's RSS does not
 * become part of the measured child's high-water mark. */
#define _DEFAULT_SOURCE
#define _DARWIN_C_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

int main(int argc, char **argv) {
    if (argc < 3) return 2;

    int output = open(argv[1], O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (output < 0) {
        perror("open benchmark output");
        return 2;
    }

    struct timespec start, end;
    if (clock_gettime(CLOCK_MONOTONIC, &start) < 0) {
        perror("clock_gettime");
        return 2;
    }
    pid_t child = fork();
    if (child < 0) {
        perror("fork");
        return 2;
    }
    if (child == 0) {
        if (dup2(output, STDOUT_FILENO) < 0) {
            perror("redirect benchmark output");
            _exit(2);
        }
        if (output != STDOUT_FILENO) close(output);
        execv(argv[2], &argv[2]);
        perror("exec benchmark command");
        _exit(2);
    }
    close(output);

    struct rusage usage;
    int status;
    pid_t waited;
    do {
        waited = wait4(child, &status, 0, &usage);
    } while (waited < 0 && errno == EINTR);
    if (waited < 0) {
        perror("wait4");
        return 2;
    }
    if (clock_gettime(CLOCK_MONOTONIC, &end) < 0) {
        perror("clock_gettime");
        return 2;
    }
    if (!WIFEXITED(status)) return WIFSIGNALED(status) ? 128 + WTERMSIG(status) : 2;
    if (WEXITSTATUS(status) != 0) return WEXITSTATUS(status);

    long long elapsed = (end.tv_sec - start.tv_sec) * 1000000000LL + end.tv_nsec - start.tv_nsec;
    long long bytes = usage.ru_maxrss;
#ifdef __linux__
    bytes *= 1024; /* macOS already reports bytes. */
#endif
    printf("%lld %lld\n", elapsed, bytes);
    return 0;
}
