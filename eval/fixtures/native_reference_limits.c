/* Trusted macOS reference launcher. Limits are inherited by CLI/server/tool children. */
#include <sys/resource.h>
#include <unistd.h>
#ifdef RELATIVE_NPROC
#include <stdlib.h>
#include <sys/sysctl.h>

/* Versioned v2: RLIMIT_NPROC counts every process of this UID, including
 * unrelated ones, so allow RELATIVE_NPROC processes beyond those present now. */
static rlim_t relative_nproc(void) {
  int query[4] = {CTL_KERN, KERN_PROC, KERN_PROC_UID, (int)getuid()};
  size_t bytes = 0;
  if (sysctl(query, 4, NULL, &bytes, NULL, 0) != 0 || bytes == 0) return 0;
  bytes += 64 * sizeof(struct kinfo_proc); /* the first call is only an estimate */
  struct kinfo_proc *list = malloc(bytes);
  if (!list) return 0;
  int ok = sysctl(query, 4, list, &bytes, NULL, 0) == 0;
  free(list);
  return ok && bytes ? (rlim_t)(bytes / sizeof(struct kinfo_proc)) + RELATIVE_NPROC : 0;
}
#endif

static int cap(int resource, rlim_t maximum) {
  struct rlimit current;
  if (getrlimit(resource, &current) != 0) return -1;
  if (current.rlim_max != RLIM_INFINITY && current.rlim_max < maximum) maximum = current.rlim_max;
  current.rlim_cur = current.rlim_max = maximum;
  return setrlimit(resource, &current);
}

int main(int argc, char **argv) {
#ifdef RELATIVE_NPROC
  rlim_t processes = relative_nproc();
  if (processes == 0) return 125;
#else
  rlim_t processes = 512;
#endif
  if (argc < 2 || cap(RLIMIT_CORE, 0) || cap(RLIMIT_FSIZE, 32 * 1024 * 1024) ||
      cap(RLIMIT_CPU, 180) || cap(RLIMIT_NOFILE, 512) || cap(RLIMIT_NPROC, processes)) return 125;
  execv(argv[1], argv + 1);
  return 126;
}
