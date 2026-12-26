// libsileo_fix.dylib — Fixes rootless Sileo on HakiOS:
// 1. Remaps /bin/{mv,rm,mkdir,chmod,cp,sh,...} -> /var/jb/bin/ or /var/jb/usr/bin/ (stock iOS has no /bin tools)
// 2. Routes Sileo's privileged spawns through /var/jb/Applications/Sileo.app/giveMeRoot so apt-get/dpkg/mv/chown run as uid 0
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <limits.h>

static const char *GMR = "/var/jb/Applications/Sileo.app/giveMeRoot";

static int resolve_path(const char *path, char *out, size_t outsz) {
    if (!path) return 0;
    if (access(path, X_OK) == 0) {
        snprintf(out, outsz, "%s", path);
        return 1;
    }
    if (strncmp(path, "/bin/", 5) == 0 || strncmp(path, "/usr/bin/", 9) == 0 ||
        strncmp(path, "/sbin/", 6) == 0 || strncmp(path, "/usr/sbin/", 10) == 0) {
        snprintf(out, outsz, "/var/jb%s", path);
        if (access(out, X_OK) == 0) return 1;
        const char *base = strrchr(path, '/');
        if (base) {
            snprintf(out, outsz, "/var/jb/usr/bin%s", base);
            if (access(out, X_OK) == 0) return 1;
            snprintf(out, outsz, "/var/jb/bin%s", base);
            if (access(out, X_OK) == 0) return 1;
            snprintf(out, outsz, "/var/jb/usr/sbin%s", base);
            if (access(out, X_OK) == 0) return 1;
        }
    }
    snprintf(out, outsz, "%s", path);
    return 0;
}

static int needs_root(const char *resolved) {
    const char *base = strrchr(resolved, '/');
    base = base ? base + 1 : resolved;
    return strcmp(base, "apt-get") == 0 ||
           strcmp(base, "dpkg") == 0 ||
           strcmp(base, "mv") == 0 ||
           strcmp(base, "rm") == 0 ||
           strcmp(base, "cp") == 0 ||
           strcmp(base, "mkdir") == 0 ||
           strcmp(base, "chmod") == 0 ||
           strcmp(base, "chown") == 0 ||
           strcmp(base, "uicache") == 0;
}

static int my_posix_spawn(pid_t *pid, const char *path, const posix_spawn_file_actions_t *fa,
                          const posix_spawnattr_t *attr, char *const argv[], char *const envp[]) {
    char resolved[PATH_MAX];
    resolve_path(path, resolved, sizeof(resolved));

    if (geteuid() != 0 && strcmp(resolved, GMR) != 0 && needs_root(resolved) && access(GMR, X_OK) == 0) {
        int argc = 0;
        while (argv && argv[argc] && argc < 120) argc++;
        char *new_argv[124];
        new_argv[0] = (char *)GMR;
        new_argv[1] = resolved;
        for (int i = 1; i < argc; i++) new_argv[i + 1] = argv[i];
        new_argv[argc + 1] = NULL;
        return posix_spawn(pid, GMR, fa, attr, new_argv, envp);
    }
    return posix_spawn(pid, resolved, fa, attr, argv, envp);
}

static int my_posix_spawnp(pid_t *pid, const char *file, const posix_spawn_file_actions_t *fa,
                           const posix_spawnattr_t *attr, char *const argv[], char *const envp[]) {
    if (file && file[0] == '/') {
        return my_posix_spawn(pid, file, fa, attr, argv, envp);
    }
    return posix_spawnp(pid, file, fa, attr, argv, envp);
}

__attribute__((used, section("__DATA,__interpose")))
static struct { void *a, *b; } interposes[] = {
    { (void *)my_posix_spawn, (void *)posix_spawn },
    { (void *)my_posix_spawnp, (void *)posix_spawnp },
};
