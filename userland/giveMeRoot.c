#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <limits.h>
#include <sys/types.h>

extern int proc_pidpath(int pid, void *buffer, uint32_t buffersize);

static int is_sileo_parent(char *pbuf, size_t sz) {
    int n = proc_pidpath(getppid(), pbuf, (uint32_t)sz);
    if (n <= 0) { pbuf[0] = 0; return 0; }
    pbuf[n < (int)sz ? n : (int)sz - 1] = '\0';
    const char *suffix = "/Sileo.app/Sileo";
    size_t plen = strlen(pbuf), slen = strlen(suffix);
    return plen >= slen && strcmp(pbuf + plen - slen, suffix) == 0;
}

static int ends_with(const char *s, const char *suf) {
    if (!s || !suf) return 0;
    size_t a = strlen(s), b = strlen(suf);
    return a >= b && strcmp(s + a - b, suf) == 0;
}

int main(int argc, char *argv[]) {
    char pbuf[PATH_MAX];
    int ok_parent = is_sileo_parent(pbuf, sizeof(pbuf));
    if (geteuid() != 0) {
        fprintf(stderr, "giveMeRoot: not setuid root (euid=%d)\n", (int)geteuid());
        return 1;
    }
    if (!ok_parent && getuid() != 0) {
        fprintf(stderr, "giveMeRoot: parent process is not Sileo (%s)\n", pbuf);
        return 1;
    }
    if (setuid(0) != 0 || setgid(0) != 0) {
        perror("giveMeRoot: setuid/setgid");
        return 1;
    }
    setenv("PATH", "/var/jb/usr/sbin:/var/jb/usr/bin:/var/jb/sbin:/var/jb/bin:/usr/sbin:/usr/bin:/sbin:/bin", 1);

    int start = (argc >= 1 && (strcmp(argv[0], "giveMeRoot") == 0 || ends_with(argv[0], "/giveMeRoot"))) ? 1 : 0;
    if (start >= argc) {
        return 0;
    }
    if (strcmp(argv[start], "whoami") == 0) {
        puts("root");
        return 0;
    }
    execvp(argv[start], &argv[start]);
    perror("giveMeRoot: execvp");
    return 127;
}
