// PID 1 of a diskless, single-use AnTT checker guest.
#define _GNU_SOURCE
#include <grp.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/io.h>
#include <sys/mount.h>
#include <sys/prctl.h>
#include <sys/reboot.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static int check(char *const argv[]) {
    pid_t pid = fork();
    if (pid < 0) return 125;
    if (!pid) {
        if (setgroups(0, NULL) || setgid(1000) || setuid(1000) ||
            prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0)) _exit(125);
        execv(argv[0], argv);
        perror("exec");
        _exit(126);
    }
    int status;
    struct rusage usage;
    if (wait4(pid, &status, 0, &usage) != pid || !WIFEXITED(status)) return 125;
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    printf("\n%s rc=%d rss_kib=%ld guest_ms=%ld\n", argv[0], WEXITSTATUS(status),
           usage.ru_maxrss, t.tv_sec * 1000 + t.tv_nsec / 1000000);
    return WEXITSTATUS(status);
}

int main(void) {
    setbuf(stdout, NULL);
    if (mount("proc", "/proc", "proc", 0, NULL) || chown("/tmp", 1000, 1000) ||
        chdir("/work") || ioperm(0xf4, 4, 1)) {
        perror("guest setup");
        reboot(RB_POWER_OFF);
        return 1;
    }
    // The checker reserves 1 GiB of virtual stack per thread. Guest RAM stays capped.
    FILE *policy = fopen("/proc/sys/vm/overcommit_memory", "w");
    if (!policy || fputs("1", policy) < 0 || fclose(policy)) return 1;
    setenv("HOME", "/tmp", 1);
    setenv("ANTT_CACHE_DIR", "/tmp/cache", 1);
    int rc = check((char *[]){"/antt", "check", "--arena-nodes", "1048576", "-j", "1", "src", NULL});
    if (!rc) rc = check((char *[]){"/antt-core", "--arena-nodes", "1048576", "--show", "pilot.certify", "/tmp/cache", NULL});
    // Power-off, crashes and timeouts cannot be mistaken for the success code.
    usleep(50000);  // Drain the serial console before exiting QEMU.
    outl(rc == 0 ? 10 : rc < 10 ? 11 : 12, 0xf4);
    return 1;
}
