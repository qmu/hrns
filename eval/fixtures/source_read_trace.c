/* Evaluation-only Linux ARM64 syscall observer. Not a production launcher.
 * Child output is discarded; only the different-UID observer owns report stdout.
 * Unsupported/ambiguous observation fails closed, never reports a measured zero.
 */
#define _GNU_SOURCE
#include <sys/ptrace.h>
#include <sys/wait.h>
#include <sys/stat.h>
#include <sys/resource.h>
#include <sys/vfs.h>
#include <linux/magic.h>
#include <linux/fs.h>
#include <sys/mman.h>
#include <sys/sysmacros.h>
#include <linux/openat2.h>
#include <elf.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sched.h>
#include <sys/ioctl.h>
#include <time.h>

#if !defined(__aarch64__) || !defined(__linux__)
#error Linux ARM64 only
#endif

struct info {
    uint8_t op, pad[3]; uint32_t arch;
    uint64_t ip, sp;
    union {
        struct { uint64_t nr, args[6]; } entry;
        struct { int64_t rval; uint8_t is_error; } exit;
    };
};
#define SOURCE_TREE_LIMIT 4096
#define SOURCE_TREE_DEPTH 64
struct identity { dev_t dev; ino_t ino; } files[SOURCE_TREE_LIMIT];
struct thread {
    pid_t tid, vfork_child, held_by;
    int held_signal;
    uint64_t vm_id;
    uint64_t nr, args[6], epoch, path_epoch, clone_flags;
    int pending, entered, source, source_exec, fd_uncertain, group, awaiting_parent, exec_committed, clone_probe;
    uint64_t extent;
#ifdef VOCABULARY_V3
    uint64_t rebind_seq;
#endif
} threads[128];
static size_t file_count;
static uint64_t next_vm_id=1;
static uint64_t epochs[128], path_epoch, bytes, mappings, reads;
static uint64_t exec_peer_stops, exec_private_vm_peer_stops;
static const char *failure;
static int can_interrupt;
static pid_t root_tid;
static int root_exit=-1;
static int hold_exec_peers(struct thread *t);
static int release_exec_peers(pid_t owner);
static int workspace_identity(const char *path, dev_t device, ino_t inode,
                              unsigned depth, size_t *remaining);

static int inventory(const char *path, unsigned depth, size_t *remaining) {
    if (depth>SOURCE_TREE_DEPTH) { errno=E2BIG; return -1; }
    DIR *dir = opendir(path);
    if (!dir) return -1;
    struct dirent *item;
    int result = 0;
    for (;;) {
        errno=0; item=readdir(dir);
        if (!item) { if (errno) result=-1; break; }
        if (!strcmp(item->d_name,".") || !strcmp(item->d_name,"..")) continue;
        if (!*remaining) { errno=E2BIG; result=-1; break; }
        --*remaining;
        char next[4096]; struct stat st;
        int n = snprintf(next,sizeof next,"%s/%s",path,item->d_name);
        if (n < 0 || (size_t)n >= sizeof next || lstat(next,&st)) { result=-1; break; }
        if (S_ISDIR(st.st_mode)) { if (inventory(next,depth+1,remaining)) { result=-1; break; } }
        else if (S_ISREG(st.st_mode) && file_count < SOURCE_TREE_LIMIT)
            files[file_count++] = (struct identity){st.st_dev,st.st_ino};
        else { result=-1; break; }
    }
    if (closedir(dir)) result=-1;
    return result;
}

static struct thread *find(pid_t tid, int create) {
    for (size_t i=0;i<128;i++) if (threads[i].tid==tid) return &threads[i];
    if (create) for (size_t i=0;i<128;i++) if (!threads[i].tid) {
        for (int group=0;group<128;group++) {
            int used=0;
            for (size_t j=0;j<128;j++) if (threads[j].tid && threads[j].group==group) used=1;
            if (!used) {
                epochs[group]=0;
                if (next_vm_id==UINT64_MAX) return NULL;
                threads[i]=(struct thread){.tid=tid,.group=group,.vm_id=next_vm_id++}; return &threads[i];
            }
        }
        return NULL;
    }
    return NULL;
}

/* Initial source inodes stay identifiable after rename/unlink. No data-taint
 * claim: a copied file outside /workspace is not the original source inode. */
static int source_fd(pid_t tid, uint64_t fd, uint64_t *size) {
    /* ARM64 registers are 64-bit, but kernel descriptor arguments use their
     * low 32 bits. Preserve the kernel's identity even for raw syscall callers. */
    fd=(uint32_t)fd;
    char link[96], path[4096]; struct stat st;
    snprintf(link,sizeof link,"/proc/%d/fd/%llu",tid,(unsigned long long)fd);
    ssize_t n=readlink(link,path,sizeof(path)-1);
    if (n<0) return errno==ENOENT ? 0 : -1;
    if ((size_t)n==sizeof(path)-1 || stat(link,&st)) return -1;
    path[n]=0;
    if (!S_ISREG(st.st_mode)) return 0;
    struct statfs filesystem;
    if (statfs(link,&filesystem)) return -1;
    const char *base=strrchr(path,'/');
    /* /proc/PID/mem can admit mapped source bytes or mutate another tracee's
     * pathname without a source-file read. This includes task/TID aliases. */
    if (filesystem.f_type==PROC_SUPER_MAGIC && base && !strcmp(base+1,"mem")) return -1;
    if (st.st_size<0) return -1;
    *size=(uint64_t)st.st_size;
#ifdef SOURCE_SCOPE_V2
    /* Scope v2: only initial source inodes are charged. Every transfer out of
     * them (read, mmap, sendfile, splice, copy_file_range, clone) is charged at
     * the source descriptor, so files generated later need no charge. */
    for (size_t i=0;i<file_count;i++)
        if (st.st_dev==files[i].dev && st.st_ino==files[i].ino) return 1;
    return 0;
#endif
    if (!strncmp(path,"/workspace/",11)) return 1;
    for (size_t i=0;i<file_count;i++)
        if (st.st_dev==files[i].dev && st.st_ino==files[i].ino) return 1;
    /* A readonly bind spelling can name a file created after inventory. Its
     * current workspace membership must agree with the direct-path rule.
     * This bounded walk is metadata-only; ambiguity invalidates observation.
     * Existing path-epoch checks remain necessary, not a general race proof. */
    char workspace[96];
    snprintf(workspace,sizeof workspace,"/proc/%d/root/workspace",tid);
    size_t remaining=SOURCE_TREE_LIMIT;
    return workspace_identity(workspace,st.st_dev,st.st_ino,0,&remaining);
}

static int mutates_fds(uint64_t nr) {
    return nr==SYS_openat || nr==SYS_close || nr==SYS_dup || nr==SYS_dup3
        || nr==SYS_fcntl || nr==SYS_close_range || nr==SYS_recvmsg
        || nr==SYS_recvmmsg || nr==SYS_execve || nr==SYS_execveat
        || nr==SYS_openat2 || nr==SYS_pidfd_getfd;
}

static int mutates_paths(uint64_t nr) {
    return nr==SYS_renameat || nr==SYS_renameat2 || nr==SYS_unlinkat || nr==SYS_linkat || nr==SYS_symlinkat;
}

static int pending_path_mutation(void) {
    for (size_t i=0;i<128;i++)
        if (threads[i].tid && threads[i].pending && mutates_paths(threads[i].nr)) return 1;
    return 0;
}

/* Exec pathname inspection requires no runnable actor sharing this VM.
 * A known vfork parent is kernel-suspended until the child execs/exits. Do not
 * extend that exception to its other threads, unresolved children, or clone
 * flags that arrange asynchronous kernel writes into user memory. */
static int suspended_vfork_parent(const struct thread *peer, const struct thread *child) {
    uint64_t writes=CLONE_PARENT_SETTID|CLONE_CHILD_SETTID|CLONE_CHILD_CLEARTID|CLONE_PIDFD;
    return peer->vfork_child==child->tid && peer->pending && peer->nr==SYS_clone
        && (peer->clone_flags&(CLONE_VM|CLONE_VFORK))==(CLONE_VM|CLONE_VFORK)
        && !(peer->clone_flags&writes);
}

static int exclusive_exec_vm(const struct thread *t) {
    for (size_t i=0;i<128;i++) {
        const struct thread *other=&threads[i];
        if (!other->tid || other==t) continue;
        if (other->awaiting_parent) return 0;
        if (other->vm_id!=t->vm_id) continue;
        if (suspended_vfork_parent(other,t)) continue;
        fprintf(stderr,"exec VM shared: tid=%d peer=%d pending=%d nr=%llu flags=%llx child=%d\n",
            t->tid,other->tid,other->pending,(unsigned long long)other->nr,
            (unsigned long long)other->clone_flags,other->vfork_child);
        return 0;
    }
    return 1;
}

/* Resolve absolute symlinks against the tracee's root, not the observer's
 * namespace. O_PATH identity checks read no contents; bounded executable
 * metadata inspection opens a separate descriptor after classification. */
static int tracee_path_open(pid_t tid, const char *path, uint64_t flags) {
    char root[96];
    snprintf(root,sizeof root,"/proc/%d/root",tid);
    int directory=open(root,O_PATH|O_DIRECTORY|O_CLOEXEC);
    if (directory<0) return -1;
    struct open_how how={.flags=flags,
        .resolve=RESOLVE_IN_ROOT|RESOLVE_NO_MAGICLINKS};
    int descriptor=syscall(SYS_openat2,directory,path,&how,sizeof how);
    int error=errno;
    close(directory);
    errno=error; return descriptor;
}

static int tracee_path_stat(pid_t tid, const char *path, struct stat *st) {
    int descriptor=tracee_path_open(tid,path,O_PATH|O_CLOEXEC);
    if (descriptor<0) return -1;
    int error;
    int result=fstat(descriptor,st); error=errno;
    close(descriptor); errno=error;
    return result;
}

/* File-backed private pages need an immutable backing mount as well as VM
 * exclusion. Read-only aliases of writable workspace files are not immutable.
 * Admit only the frozen image root and explicit operator-supplied binaries. */
static int immutable_path_backing(pid_t tid, const char *path, unsigned long long inode,
    unsigned device_major, unsigned device_minor) {
    if (path[0]!='/' || strchr(path,'\\') || strchr(path,'\n')) return 0;
    char name[96],line[8192],best[4096]=""; int readonly=0;
    snprintf(name,sizeof name,"/proc/%d/mountinfo",tid);
    FILE *mounts=fopen(name,"r");
    if (!mounts) return 0;
    size_t count=0;
    while (fgets(line,sizeof line,mounts)) {
        char mount[4096],options[512];
        if (++count>4096 || !strchr(line,'\n')
            || sscanf(line,"%*s %*s %*s %*s %4095s %511s",mount,options)!=2
            || strchr(mount,'\\')) { fclose(mounts); return 0; }
        size_t n=strlen(mount);
        if (n>=strlen(best) && !strncmp(path,mount,n)
            && (n==1 || path[n]=='/' || path[n]==0)) {
            strcpy(best,mount);
            readonly=!strncmp(options,"ro,",3) || !strcmp(options,"ro");
        }
    }
    int complete=!ferror(mounts); fclose(mounts);
    if (!complete || !readonly || (strcmp(best,"/") && strcmp(best,"/probe")
        && strcmp(best,"/observer") && strcmp(best,"/hrns") && strcmp(best,"/audit-gate"))) return 0;
    struct stat st;
    return !tracee_path_stat(tid,path,&st) && S_ISREG(st.st_mode)
        && (unsigned long long)st.st_ino==inode && major(st.st_dev)==device_major
        && minor(st.st_dev)==device_minor;
}

/* Shared mappings are rejected before peeking. Private file mappings also need
 * frozen backing; peer exclusion alone cannot stabilize a writable file. */
static int private_path_mapping(pid_t tid, uint64_t address, uint64_t *end) {
    char name[96], line[8192];
    snprintf(name,sizeof name,"/proc/%d/maps",tid);
    FILE *maps=fopen(name,"r");
    if (!maps) return -1;
    int result=-1;
    while (fgets(line,sizeof line,maps)) {
        unsigned long long first,last,offset,inode; unsigned device_major,device_minor;
        char permissions[5]={0}; int consumed=0;
        if (!strchr(line,'\n')) break; /* bounded complete map records only */
        if (sscanf(line,"%llx-%llx %4s %llx %x:%x %llu %n",&first,&last,permissions,
            &offset,&device_major,&device_minor,&inode,&consumed)!=7 || !consumed) break;
        if (address>=first && address<last) {
            if (permissions[0]=='r' && permissions[3]=='p') {
                char *path=line+consumed;
                path[strcspn(path,"\n")]=0;
                if (inode && !immutable_path_backing(tid,path,inode,device_major,device_minor)) break;
                *end=last; result=0;
            }
            break;
        }
    }
    fclose(maps); return result;
}

/* mremap is supported only for wholly anonymous ranges, checked at entry for the
 * old range and at exit for the result. File-backed growth stays refused.
 * Residual: a same-VM peer swapping file and anonymous mappings within the
 * syscall window is not excluded by these two snapshots. */
static int anonymous_range(pid_t tid, uint64_t start, uint64_t length) {
    if (!length || UINT64_MAX-start<length) return 0;
    char name[96], line[8192];
    snprintf(name,sizeof name,"/proc/%d/maps",tid);
    FILE *maps=fopen(name,"r");
    if (!maps) return 0;
    uint64_t cursor=start,end=start+length; int ok=1;
    while (cursor<end && fgets(line,sizeof line,maps)) {
        unsigned long long first,last,offset,inode; unsigned device_major,device_minor;
        char permissions[5]={0};
        if (!strchr(line,'\n') || sscanf(line,"%llx-%llx %4s %llx %x:%x %llu",&first,&last,permissions,
            &offset,&device_major,&device_minor,&inode)!=7) { ok=0; break; }
        if (last<=cursor) continue;
        if (first>cursor || inode!=0 || permissions[3]=='s') { ok=0; break; }
        cursor=last;
    }
    fclose(maps);
    return ok && cursor>=end;
}

/* Refuse source identities before reading any executable metadata. Generated
 * executables remain supported; their kernel-selected interpreters must also
 * be classified, including on exec failure. Inspection is bounded and separate
 * from candidate source admission; it never supplies bytes to the candidate. */
static int workspace_identity(const char *path, dev_t device, ino_t inode,
                              unsigned depth, size_t *remaining) {
    if (depth>SOURCE_TREE_DEPTH) return -1;
    DIR *dir=opendir(path);
    if (!dir) return -1;
    int result=0;
    struct dirent *item;
    for (;;) {
        errno=0; item=readdir(dir);
        if (!item) { if (errno) result=-1; break; }
        if (!strcmp(item->d_name,".") || !strcmp(item->d_name,"..")) continue;
        if (!*remaining) { result=-1; break; }
        --*remaining;
        char next[4096]; struct stat st;
        int n=snprintf(next,sizeof next,"%s/%s",path,item->d_name);
        if (n<0 || (size_t)n>=sizeof next || lstat(next,&st)) { result=-1; break; }
        if (S_ISREG(st.st_mode)) {
            if (st.st_dev==device && st.st_ino==inode) { result=1; break; }
        } else if (S_ISDIR(st.st_mode)) {
            result=workspace_identity(next,device,inode,depth+1,remaining);
            if (result) break;
        } else { result=-1; break; }
    }
    if (closedir(dir)) result=-1;
    return result;
}

static int executable_identity(pid_t tid, const char *path, struct stat *st, int require_immutable) {
    if (path[0]!='/' || !strncmp(path,"/proc/",6) || !strncmp(path,"/dev/fd/",8)) return -1;
#ifndef SOURCE_SCOPE_V2
    if (!strncmp(path,"/workspace/",11)) return -1;
#endif
    if (tracee_path_stat(tid,path,st)) return errno==ENOENT ? 0 : -1;
    if (!S_ISREG(st->st_mode) || st->st_size<0) return -1;
    /* Kernel admission of an initial source inode is not a counted transfer. */
    for (size_t i=0;i<file_count;i++)
        if (st->st_dev==files[i].dev && st->st_ino==files[i].ino) return -1;
#ifdef SOURCE_SCOPE_V2
    /* Generated objects are outside the v2 charge; still freeze/verify below. */
    if (require_immutable && !immutable_path_backing(tid,path,(unsigned long long)st->st_ino,
        major(st->st_dev),minor(st->st_dev))) return -1;
    return 1;
#endif
    /* Initial inventory misses generated files. Check current object identity,
     * including symlink and bind-mount spellings outside /workspace. Refuse
     * these execs until kernel admission can be conservatively accounted for.
     * This does not qualify other current-file alias or mutation paths. */
    size_t remaining=SOURCE_TREE_LIMIT;
    char workspace[96];
    snprintf(workspace,sizeof workspace,"/proc/%d/root/workspace",tid);
    if (workspace_identity(workspace,st->st_dev,st->st_ino,0,&remaining)!=0) return -1;
    /* TRACEME cannot interrupt private-VM peers while executable metadata is
     * inspected. Such peers can mutate files without changing this VM. Only
     * frozen backing is admissible then; SEIZE holds peers instead. */
    if (require_immutable && !immutable_path_backing(tid,path,(unsigned long long)st->st_ino,
        major(st->st_dev),minor(st->st_dev))) return -1;
    return 1;
}

static int executable_metadata(pid_t tid, const char *path, unsigned depth, int require_immutable) {
    if (depth>4) return -1;
    struct stat before,after;
    int identity=executable_identity(tid,path,&before,require_immutable);
    if (identity<=0) return identity;
    int fd=tracee_path_open(tid,path,O_RDONLY|O_NONBLOCK|O_NOCTTY|O_CLOEXEC);
    if (fd<0) return -1;
    int result=-1;
    unsigned char header[256];
    if (fstat(fd,&after) || before.st_dev!=after.st_dev || before.st_ino!=after.st_ino
        || before.st_size!=after.st_size) goto done;
    ssize_t length=pread(fd,header,sizeof header,0);
    if (length<2) goto done;
    if (header[0]=='#' && header[1]=='!') {
        size_t start=2,end;
        while (start<(size_t)length && (header[start]==' ' || header[start]=='\t')) start++;
        for (end=start;end<(size_t)length;end++)
            if (!header[end] || header[end]==' ' || header[end]=='\t' || header[end]=='\n') break;
        if (end==start || end==(size_t)length) goto done;
        char interpreter[256];
        memcpy(interpreter,header+start,end-start); interpreter[end-start]=0;
        result=executable_metadata(tid,interpreter,depth+1,require_immutable);
        /* Missing interpreters cause no header admission; other errors refuse. */
        goto done;
    }
    if ((size_t)length<sizeof(Elf64_Ehdr)) goto done;
    Elf64_Ehdr elf; memcpy(&elf,header,sizeof elf);
    if (memcmp(elf.e_ident,ELFMAG,SELFMAG) || elf.e_ident[EI_CLASS]!=ELFCLASS64
        || elf.e_ident[EI_DATA]!=ELFDATA2LSB || elf.e_ident[EI_VERSION]!=EV_CURRENT
        || elf.e_machine!=EM_AARCH64 || (elf.e_type!=ET_EXEC && elf.e_type!=ET_DYN)
        || elf.e_phentsize!=sizeof(Elf64_Phdr) || !elf.e_phnum || elf.e_phnum>128
        || elf.e_phoff>(uint64_t)after.st_size
        || (uint64_t)elf.e_phnum*sizeof(Elf64_Phdr)>(uint64_t)after.st_size-elf.e_phoff) goto done;
    int interpreters=0;
    for (unsigned i=0;i<elf.e_phnum;i++) {
        Elf64_Phdr program;
        if (pread(fd,&program,sizeof program,(off_t)(elf.e_phoff+i*sizeof program))!=sizeof program) goto done;
        if (program.p_type!=PT_INTERP) continue;
        char interpreter[4096]; struct stat target;
        if (++interpreters>1 || program.p_filesz<2 || program.p_filesz>sizeof interpreter
            || program.p_offset>(uint64_t)after.st_size
            || program.p_filesz>(uint64_t)after.st_size-program.p_offset
            || pread(fd,interpreter,(size_t)program.p_filesz,(off_t)program.p_offset)!=(ssize_t)program.p_filesz
            || interpreter[program.p_filesz-1] || memchr(interpreter,0,(size_t)program.p_filesz-1)) goto done;
        /* ELF loading does not recursively execute the interpreter's PT_INTERP.
         * It can still read its header before rejecting an invalid interpreter. */
        if (executable_identity(tid,interpreter,&target,require_immutable)<0) goto done;
    }
    result=0;
done:
    close(fd); return result;
}

static int executable_source(pid_t tid, uint64_t address, int require_immutable) {
    uint64_t mapping_end;
    if (private_path_mapping(tid,address,&mapping_end)) return -1;
    char path[4096];
    for (size_t i=0;i<sizeof path;i+=sizeof(long)) {
        if (address>UINT64_MAX-i || address+i>mapping_end
            || mapping_end-(address+i)<sizeof(long)) return -1;
        errno=0;
        long word=ptrace(PTRACE_PEEKDATA,tid,(void *)(uintptr_t)(address+i),0);
        if (word==-1 && errno) return -1;
        memcpy(path+i,&word,sizeof word);
        if (memchr(path+i,0,sizeof word)) {
            return executable_metadata(tid,path,0,require_immutable);
        }
    }
    return -1;
}

static int pending_fd_mutation(int group) {
    for (size_t i=0;i<128;i++)
        if (threads[i].tid && threads[i].pending &&
            ((threads[i].group==group && mutates_fds(threads[i].nr)) || mutates_paths(threads[i].nr))) return 1;
    return 0;
}

#ifdef VOCABULARY_V3
#ifndef SOURCE_SCOPE_V2
#error "VOCABULARY_V3 relies on scope v2 inode identity"
#endif
/* v3 per-descriptor race rule for plain reads and file mappings. Opening,
 * duplicating and receiving descriptors only fill free slots, so they cannot
 * rebind a descriptor that was bound when the read was classified. Only these
 * calls can: close, dup3 onto it and close_range covering it. Exec first
 * unshares the table and kills sibling threads, so it cannot rebind another
 * actor's descriptor. Each is logged at entry; a read is invalid if one that may
 * cover its descriptor was pending at entry, entered meanwhile, or is pending
 * at exit. Log overflow fails closed. */
#define REBIND_LOG 1024
static struct { uint64_t seq; int group; uint64_t lo, hi; } rebinds[REBIND_LOG];
static uint64_t rebind_seq;

static int rebind_range(const struct thread *t, uint64_t *lo, uint64_t *hi) {
    switch (t->nr) {
    case SYS_close: *lo=*hi=(uint32_t)t->args[0]; return 1;
    case SYS_dup3: *lo=*hi=(uint32_t)t->args[1]; return 1;
    case SYS_close_range: *lo=(uint32_t)t->args[0]; *hi=(uint32_t)t->args[1]; return 1;
    default: return 0;
    }
}

static int log_rebind(const struct thread *t) {
    uint64_t lo,hi;
    if (!rebind_range(t,&lo,&hi)) return 0;
    if (rebind_seq==UINT64_MAX) return -1;
    rebind_seq++;
    rebinds[rebind_seq%REBIND_LOG].seq=rebind_seq;
    rebinds[rebind_seq%REBIND_LOG].group=t->group;
    rebinds[rebind_seq%REBIND_LOG].lo=lo; rebinds[rebind_seq%REBIND_LOG].hi=hi;
    return 0;
}

static int pending_rebind(const struct thread *t, uint64_t fd) {
    uint64_t lo,hi;
    for (size_t i=0;i<128;i++) {
        const struct thread *o=&threads[i];
        if (!o->tid || o==t || !o->pending || o->group!=t->group) continue;
        if (rebind_range(o,&lo,&hi) && lo<=fd && fd<=hi) return 1;
    }
    return 0;
}

static int rebound_since(const struct thread *t, uint64_t fd) {
    if (rebind_seq-t->rebind_seq>=REBIND_LOG) return 1;
    for (uint64_t s=t->rebind_seq+1;s<=rebind_seq;s++) {
        const typeof(rebinds[0]) *e=&rebinds[s%REBIND_LOG];
        if (e->seq!=s) return 1;
        if (e->group==t->group && e->lo<=fd && fd<=e->hi) return 1;
    }
    return pending_rebind(t,fd);
}

static int plain_read_fd(const struct thread *t, uint64_t *fd) {
    switch (t->nr) {
    case SYS_read: case SYS_pread64: case SYS_readv: case SYS_preadv: case SYS_preadv2:
        *fd=t->args[0]; return 1;
    case SYS_mmap:
        if (t->args[3]&MAP_ANONYMOUS) return 0;
        *fd=t->args[4]; return 1;
    default: return 0;
    }
}
#endif

/* Closed Linux ARM64 vocabulary. Unreviewed calls are refused at entry even
 * when the kernel would return an error. Reviewed calls may still require
 * operation-specific admission checks. This does not replace seccomp policy. */
static int reviewed_syscall(uint64_t nr) {
    switch (nr) {
    case SYS_read: case SYS_readv: case SYS_pread64: case SYS_preadv: case SYS_preadv2:
    case SYS_splice: case SYS_sendfile: case SYS_copy_file_range: case SYS_mmap:
    case SYS_write: case SYS_writev: case SYS_pwrite64: case SYS_pwritev: case SYS_pwritev2:
    case SYS_openat: case SYS_openat2: case SYS_close: case SYS_close_range:
    case SYS_dup: case SYS_dup3: case SYS_fcntl: case SYS_ioctl: case SYS_pipe2: case SYS_lseek:
    case SYS_fstat: case SYS_newfstatat: case SYS_statx: case SYS_statfs: case SYS_fstatfs:
    case SYS_readlinkat: case SYS_getdents64: case SYS_faccessat: case SYS_faccessat2:
    case SYS_getcwd: case SYS_chdir: case SYS_fchdir: case SYS_umask:
    case SYS_mkdirat: case SYS_unlinkat: case SYS_renameat: case SYS_renameat2:
    case SYS_linkat: case SYS_symlinkat: case SYS_fchmod: case SYS_fchmodat:
    case SYS_fchown: case SYS_fchownat: case SYS_utimensat: case SYS_flock:
    case SYS_ftruncate: case SYS_truncate: case SYS_fsync: case SYS_fdatasync:
    case SYS_sync_file_range: case SYS_fallocate: case SYS_fadvise64: case SYS_readahead:
    case SYS_brk: case SYS_mprotect: case SYS_munmap: case SYS_madvise:
    case SYS_mremap: case SYS_remap_file_pages: case SYS_membarrier:
    case SYS_clone: case SYS_clone3: case SYS_execve: case SYS_execveat:
    case SYS_exit: case SYS_exit_group: case SYS_wait4: case SYS_waitid:
    case SYS_getsid: case SYS_setsid: case SYS_getpgid: case SYS_setpgid:
    case SYS_getitimer: case SYS_setitimer:
    case SYS_getpid: case SYS_getppid: case SYS_gettid: case SYS_getuid: case SYS_geteuid:
    case SYS_getgid: case SYS_getegid: case SYS_getresuid: case SYS_getresgid: case SYS_getgroups:
    case SYS_setuid: case SYS_setgid: case SYS_setresuid: case SYS_setresgid: case SYS_setgroups:
    case SYS_set_tid_address: case SYS_set_robust_list: case SYS_get_robust_list: case SYS_rseq:
    case SYS_prctl: case SYS_capget: case SYS_capset:
    case SYS_futex: case SYS_futex_waitv: case SYS_sched_yield:
    case SYS_sched_getaffinity: case SYS_sched_setaffinity: case SYS_sched_getparam:
    case SYS_sched_getscheduler: case SYS_sched_get_priority_max: case SYS_sched_get_priority_min:
    case SYS_restart_syscall: /* kernel restart block: poll/sleep/futex waits */
    case SYS_nanosleep: case SYS_clock_nanosleep: case SYS_clock_gettime: case SYS_clock_getres:
    case SYS_gettimeofday: case SYS_times: case SYS_uname: case SYS_sysinfo: case SYS_getcpu:
    case SYS_getrlimit: case SYS_prlimit64: case SYS_getrusage:
    case SYS_rt_sigaction: case SYS_rt_sigprocmask: case SYS_rt_sigreturn:
    case SYS_rt_sigsuspend: case SYS_rt_sigtimedwait: case SYS_rt_sigpending:
    case SYS_rt_sigqueueinfo: case SYS_rt_tgsigqueueinfo: case SYS_sigaltstack:
    case SYS_kill: case SYS_tkill: case SYS_tgkill:
    case SYS_ppoll: case SYS_pselect6: case SYS_epoll_create1: case SYS_epoll_ctl:
    case SYS_epoll_pwait: case SYS_epoll_pwait2: case SYS_eventfd2: case SYS_signalfd4:
    case SYS_timerfd_create: case SYS_timerfd_settime: case SYS_timerfd_gettime:
    case SYS_socket: case SYS_socketpair: case SYS_connect: case SYS_bind: case SYS_listen:
    case SYS_accept: case SYS_accept4: case SYS_getsockname: case SYS_getpeername:
    case SYS_getsockopt: case SYS_setsockopt: case SYS_shutdown:
    case SYS_sendmsg: case SYS_sendmmsg: case SYS_sendto: case SYS_recvmsg: case SYS_recvmmsg: case SYS_recvfrom:
    case SYS_getrandom:
    case SYS_io_setup: case SYS_io_uring_setup: case SYS_ptrace:
    case SYS_process_vm_readv: case SYS_process_vm_writev:
        return 1;
#ifdef VOCABULARY_V3
    /* Versioned v3 vocabulary for runtimes that supervise children/config:
     * a process descriptor and a change-notification descriptor transfer no
     * file contents (inotify records carry names only, as getdents64 does);
     * adding a watch reads a pathname, never the watched file. Reads from
     * these anonymous descriptors never match a source inode. */
    case SYS_pidfd_open: case SYS_inotify_init1: case SYS_inotify_add_watch: case SYS_inotify_rm_watch:
        return 1;
#endif
    default: return 0;
    }
}

/* These waits cannot admit file contents. Thread-group exit may terminate a
 * runtime helper while it waits; that is not an unobserved source transfer. */
static int metadata_wait(uint64_t nr) {
    switch (nr) {
    case SYS_futex: case SYS_futex_waitv: case SYS_epoll_pwait: case SYS_epoll_pwait2:
    case SYS_ppoll: case SYS_pselect6: case SYS_wait4: case SYS_waitid:
    case SYS_nanosleep: case SYS_clock_nanosleep: case SYS_rt_sigsuspend:
    case SYS_rt_sigtimedwait: case SYS_restart_syscall: return 1;
    default: return 0;
    }
}

/* Known metadata/flag operations, including ordinary isatty probes. Unknown
 * ioctl commands may have partial effects even when they return an error. */
static int reviewed_ioctl(uint64_t request) {
    switch ((uint32_t)request) {
    case FIONREAD: case FIONBIO: case TCGETS: case TIOCGWINSZ: return 1;
#ifdef VOCABULARY_V3
    case TIOCGPTN: return 1; /* pty-number query; terminal probe, no file data */
#endif
    default: return 0;
    }
}

/* Copy utilities probe reflink before falling back to read/write. On the fixed
 * Linux tmpfs profile there is no remap_file_range implementation: same-FS
 * clones are unsupported, cross-FS clones fail before copying. Verify the
 * target descriptor and its table stability, and never admit a successful clone. */
static int tmpfs_clone_target(pid_t tid, uint64_t fd) {
    char link[96]; struct stat st; struct statfs fs;
    snprintf(link,sizeof link,"/proc/%d/fd/%u",tid,(uint32_t)fd);
    return !stat(link,&st) && S_ISREG(st.st_mode) && !statfs(link,&fs) && fs.f_type==TMPFS_MAGIC;
}

static int enter(struct thread *t, struct info *info) {
    t->entered=1;
    t->nr=info->entry.nr; memcpy(t->args,info->entry.args,sizeof t->args);
    t->pending=1; t->source=0; t->source_exec=0; t->extent=0; t->exec_committed=0; t->clone_probe=0;
    /* Error returns do not prove that an unknown operation had no admission
     * or effects. Do not let unreviewed calls reach the kernel implementation. */
    if (!reviewed_syscall(t->nr)) return -1;
    if (mutates_fds(t->nr)) epochs[t->group]++;
    if (mutates_paths(t->nr)) path_epoch++;
    t->epoch=epochs[t->group]; t->path_epoch=path_epoch;
    t->fd_uncertain=pending_fd_mutation(t->group);
#ifdef VOCABULARY_V3
    if (log_rebind(t)) return -1;
    t->rebind_seq=rebind_seq;
    { uint64_t fd; if (plain_read_fd(t,&fd)) t->fd_uncertain=pending_rebind(t,fd); }
#endif
    if (t->nr==SYS_ioctl && !reviewed_ioctl(t->args[1])) {
        uint32_t request=(uint32_t)t->args[1];
        if ((request==FICLONE || request==FICLONERANGE) && tmpfs_clone_target(t->tid,t->args[0]))
            t->clone_probe=1;
        else return -1;
    }
    t->clone_flags=t->nr==SYS_clone ? t->args[0] : 0;
    if (t->clone_flags&CLONE_UNTRACED) return -1;
    if (t->nr==SYS_process_vm_readv || t->nr==SYS_process_vm_writev || t->nr==SYS_ptrace) return -1;
    /* clone3 arguments live in writable user memory. Do not trust a pre-call
     * snapshot to prove the kernel's eventual descriptor-sharing flags. The
     * production profile denies it; a successful call is unsupported below. */
    if (t->nr==SYS_clone && (t->clone_flags&CLONE_VM)) {
        /* Close the inverse ordering: a new VM sharer must not be born while
         * another actor's exec pathname has already been inspected. */
        for (size_t i=0;i<128;i++)
            if (threads[i].tid && threads[i].vm_id==t->vm_id && &threads[i]!=t
                && threads[i].pending && threads[i].nr==SYS_execve) return -1;
    }
    if (t->nr==SYS_execve) {
        if (pending_path_mutation()) return -1;
        if (can_interrupt) {
            if (hold_exec_peers(t)) return -1;
        } else if (!exclusive_exec_vm(t)) return -1;
        int require_immutable=0;
        if (!can_interrupt) {
            for (size_t i=0;i<128;i++)
                if (threads[i].tid && &threads[i]!=t && !suspended_vfork_parent(&threads[i],t))
                    require_immutable=1;
        }
        t->source_exec=executable_source(t->tid,t->args[0],require_immutable);
        /* Even a failed exec may have read the candidate's executable header. */
        return t->source_exec!=0 ? -1 : 0;
    }
    if (t->nr==SYS_execveat) return -1;
    /* Decide at exit: a failed mremap changes no mapping. */
    if (t->nr==SYS_mremap) { t->source=anonymous_range(t->tid,t->args[0],t->args[1]); return 0; }
    uint64_t fd;
    if (t->nr==SYS_read || t->nr==SYS_pread64 || t->nr==SYS_readv
        || t->nr==SYS_preadv || t->nr==SYS_preadv2 || t->nr==SYS_splice
        || t->nr==SYS_copy_file_range) fd=t->args[0];
    else if (t->nr==SYS_sendfile) fd=t->args[1];
    else if (t->nr==SYS_mmap && !(t->args[3]&MAP_ANONYMOUS)) fd=t->args[4];
    else if (t->nr==SYS_write || t->nr==SYS_writev || t->nr==SYS_pwrite64
        || t->nr==SYS_pwritev || t->nr==SYS_pwritev2) fd=t->args[0];
    else return 0;
    uint64_t size=0;
    if (t->nr==SYS_sendfile || t->nr==SYS_splice || t->nr==SYS_copy_file_range) {
        uint64_t output=t->nr==SYS_sendfile ? t->args[0] : t->args[2];
        if (source_fd(t->tid,output,&size)<0) return -1;
    }
    t->source=source_fd(t->tid,fd,&size);
    if (t->source<0) return -1;
    if (t->nr==SYS_mmap && t->source) {
        /* Count the requested extent, even beyond current EOF: a shared file
         * could grow after mapping. This is deliberately an upper bound. */
        t->extent=t->args[1];
    }
    return 0;
}

static int leave(struct thread *t, struct info *info) {
    /* Initial attach / new fork children may expose an exit without an entry;
     * no candidate code ran before attachment. Only tolerate it before the
     * first entry, never after a previously observed syscall. */
    if (!t->pending) return t->entered ? -1 : 0;
    t->pending=0;
    int64_t result=info->exit.rval;
    if (t->clone_probe) {
        if (t->epoch!=epochs[t->group] || t->path_epoch!=path_epoch
            || t->fd_uncertain || pending_fd_mutation(t->group)) return -1;
        return info->exit.is_error && (result==-EOPNOTSUPP || result==-EXDEV
            || result==-EINVAL || result==-EBADF) ? 0 : -1;
    }
    int read_call=t->nr==SYS_read || t->nr==SYS_pread64 || t->nr==SYS_readv
        || t->nr==SYS_preadv || t->nr==SYS_preadv2 || t->nr==SYS_splice
        || t->nr==SYS_copy_file_range || t->nr==SYS_sendfile;
    int write_call=t->nr==SYS_write || t->nr==SYS_writev || t->nr==SYS_pwrite64
        || t->nr==SYS_pwritev || t->nr==SYS_pwritev2;
    /* A failed transfer may have delivered bytes before a later offset-copy
     * failure. Descriptor/path uncertainty also matters on error and EOF. */
#ifdef VOCABULARY_V3
    /* v3: a write transfers candidate bytes out and cannot admit source
     * contents, so concurrent descriptor changes elsewhere do not invalidate
     * it. Reads, kernel copies, mappings and exec keep the strict check. */
    int racing_write=0, racing_map=0;
    uint64_t read_fd;
    if (plain_read_fd(t,&read_fd)) {
        /* Scope v2 classifies by inode identity, so path changes do not matter. */
        if (t->fd_uncertain || rebound_since(t,read_fd)) return -1;
        read_call=0; /* checked per descriptor above */
    }
    int strict_read=read_call;
    read_call=t->nr==SYS_read || t->nr==SYS_pread64 || t->nr==SYS_readv
        || t->nr==SYS_preadv || t->nr==SYS_preadv2 || t->nr==SYS_splice
        || t->nr==SYS_copy_file_range || t->nr==SYS_sendfile;
#else
    int racing_write=write_call;
    int racing_map=t->nr==SYS_mmap;
    int strict_read=read_call;
#endif
    if ((strict_read || racing_write || racing_map)
        && (t->epoch!=epochs[t->group] || t->path_epoch!=path_epoch
            || t->fd_uncertain || pending_fd_mutation(t->group))) return -1;
    /* Failed exec can read a header too; do not skip race checks on error. */
    if (t->source_exec || ((!t->exec_committed && (t->nr==SYS_execve || t->nr==SYS_execveat))
        && (t->epoch!=epochs[t->group] || t->path_epoch!=path_epoch
            || pending_path_mutation()))) return -1;
    /* Setup itself submits no file operation. Preserve known feature-probe
     * denials, but do not treat every setup error as a qualified trace. In
     * particular, EFAULT can follow internal setup work. Successful context
     * creation is unsupported; submission interfaces are refused at entry. */
    if (t->nr==SYS_io_setup || t->nr==SYS_io_uring_setup) {
        return info->exit.is_error && (result==-EPERM || result==-ENOSYS
            || (result==-EINVAL && (uint32_t)t->args[0]==0)) ? 0 : -1;
    }
    if (info->exit.is_error)
        return (read_call || t->nr==SYS_mmap) && t->source ? -1 : 0;
    if (!reviewed_syscall(t->nr)) return -1;
    /* Defense in depth for unsupported results. Async setup is handled above;
     * cross-process memory access has already been refused at entry. */
    if (t->nr==SYS_io_uring_setup || t->nr==SYS_io_setup
        || t->nr==SYS_process_vm_readv || t->nr==SYS_process_vm_writev || t->nr==SYS_ptrace
        || t->nr==SYS_clone3 || t->nr==SYS_remap_file_pages
        || (t->nr==SYS_mremap && (!t->source || !anonymous_range(t->tid,(uint64_t)result,t->args[2])))
        || (t->nr==SYS_ioctl && !reviewed_ioctl(t->args[1]))
        || t->nr==SYS_readahead || t->nr==SYS_fadvise64) return -1;
    if (((read_call || write_call) && result>0) || t->nr==SYS_mmap) {
        if (t->source && !write_call) {
            uint64_t amount=t->nr==SYS_mmap ? t->extent : (uint64_t)result;
            if (UINT64_MAX-bytes<amount) return -1;
            bytes+=amount;
            if (t->nr==SYS_mmap) mappings++; else reads++;
        }
    }
    return 0;
}

static int wait_trace_stop(pid_t tid, int *status) {
    struct timespec start,now,pause={0,1000000};
    if (clock_gettime(CLOCK_MONOTONIC,&start)) return -1;
    for (;;) {
        pid_t result=waitpid(tid,status,__WALL|WNOHANG);
        if (result==tid) return 0;
        if (result<0 && errno!=EINTR) return -1;
        if (clock_gettime(CLOCK_MONOTONIC,&now) || now.tv_sec-start.tv_sec>=2) return -1;
        nanosleep(&pause,0);
    }
}

static int killed_pending_admissible(const struct thread *t) {
#ifdef VOCABULARY_V3
    /* v3: an actor killed inside a call that cannot admit source contents
     * leaves no unobserved transfer: a non-source read whose descriptor was
     * not rebound, or any other non-source, non-process-creating call. */
    if (t->source || t->source_exec || t->nr==SYS_clone || t->nr==SYS_clone3
        || t->nr==SYS_execve || t->nr==SYS_execveat || !reviewed_syscall(t->nr)) return 0;
    uint64_t fd;
    if (plain_read_fd(t,&fd)) return !t->fd_uncertain && !rebound_since(t,fd);
    return t->nr!=SYS_splice && t->nr!=SYS_sendfile && t->nr!=SYS_copy_file_range;
#else
    (void)t; return 0;
#endif
}

static int record_exit(struct thread *t, int status) {
    if (t->pending && t->nr!=SYS_exit && t->nr!=SYS_exit_group && !metadata_wait(t->nr)
        && !killed_pending_admissible(t)) return -1;
    if (t->tid==root_tid) root_exit=WIFEXITED(status) ? WEXITSTATUS(status) : 128+WTERMSIG(status);
    if (release_exec_peers(t->tid)) return -1;
    t->tid=0; return 0;
}

static int commit_exec(struct thread *t) {
    if (!t->pending || t->nr!=SYS_execve || t->exec_committed || t->source_exec
        || t->epoch!=epochs[t->group] || t->path_epoch!=path_epoch || next_vm_id==UINT64_MAX) return -1;
    t->vm_id=next_vm_id++;
    t->exec_committed=1;
    return release_exec_peers(t->tid);
}

/* The attached profile uses SEIZE, so INTERRUPT can stop a blocked peer
 * without injecting a candidate-visible signal. Freeze all candidate peers:
 * private VMs can still rename files or share descriptor/FS state. Unexpected
 * lifecycle events fail closed; trusted external actors must keep inputs frozen. */
static int hold_exec_peers(struct thread *t) {
    for (size_t i=0;i<128;i++) {
        struct thread *peer=&threads[i];
        if (!peer->tid || peer==t) continue;
#ifdef VOCABULARY_V3
        if (peer->held_by==t->tid) continue; /* created and held during this hold */
#endif
        if (peer->awaiting_parent || peer->held_by) return -1;
        /* A kernel-suspended vfork parent cannot acknowledge INTERRUPT until
         * this child execs/exits; retain the checked exception above. */
        if (suspended_vfork_parent(peer,t)) continue;
        if (peer->vfork_child==t->tid) return -1;
        if (ptrace(PTRACE_INTERRUPT,peer->tid,0,0)) return -1;
        int status;
        if (wait_trace_stop(peer->tid,&status)) return -1;
        if (WIFEXITED(status) || WIFSIGNALED(status)) {
            if (record_exit(peer,status)) return -1;
            continue;
        }
        if (!WIFSTOPPED(status)) return -1;
        unsigned event=(unsigned)status>>16;
        int signal=WSTOPSIG(status);
        if (signal==(SIGTRAP|0x80)) {
            struct info info={0};
            long n=ptrace(PTRACE_GET_SYSCALL_INFO,peer->tid,sizeof info,&info);
            if (n<0 || info.arch!=0xc00000b7U || (peer->nr==SYS_execve && !peer->exec_committed)
                || (info.op==PTRACE_SYSCALL_INFO_ENTRY && info.entry.nr==SYS_execve)
                || (info.op==PTRACE_SYSCALL_INFO_ENTRY && enter(peer,&info))
                || (info.op==PTRACE_SYSCALL_INFO_EXIT && leave(peer,&info))
                || (info.op!=PTRACE_SYSCALL_INFO_ENTRY && info.op!=PTRACE_SYSCALL_INFO_EXIT)) return -1;
            signal=0;
        } else if (event==PTRACE_EVENT_STOP) signal=0;
#ifdef VOCABULARY_V3
        /* v3: a peer interrupted inside clone reports the creation event.
         * Register the child exactly as the main loop does, but keep it held:
         * it may share this VM and must not run before the exec commits. */
        else if ((event==PTRACE_EVENT_FORK || event==PTRACE_EVENT_VFORK || event==PTRACE_EVENT_CLONE)
                 && peer->pending && peer->nr==SYS_clone) {
            unsigned long next=0;
            if (ptrace(PTRACE_GETEVENTMSG,peer->tid,0,&next)) return -1;
            struct thread *created=find((pid_t)next,1);
            if (!created || created==t || created->held_by) return -1;
            if (peer->clone_flags&CLONE_FILES) created->group=peer->group;
            if (peer->clone_flags&CLONE_VM) created->vm_id=peer->vm_id;
            if (peer->clone_flags&CLONE_VFORK) peer->vfork_child=created->tid;
            created->awaiting_parent=0;
            created->held_by=t->tid; created->held_signal=0;
            signal=0;
        }
#endif
        else if (event || signal==SIGSTOP) return -1;
        peer->held_by=t->tid; peer->held_signal=signal;
        if (exec_peer_stops==UINT64_MAX || exec_private_vm_peer_stops==UINT64_MAX) return -1;
        exec_peer_stops++;
        if (peer->vm_id!=t->vm_id) exec_private_vm_peer_stops++;
    }
    return 0;
}

static int release_exec_peers(pid_t owner) {
    for (size_t i=0;i<128;i++) {
        struct thread *peer=&threads[i];
        if (!peer->tid || peer->held_by!=owner) continue;
        if (ptrace(PTRACE_SYSCALL,peer->tid,0,peer->held_signal) && errno!=ESRCH) return -1;
        peer->held_by=0; peer->held_signal=0;
    }
    return 0;
}

/* Fresh trusted gate lineage only. Before its release, the child must be
 * single-threaded and inherit exactly the three runtime pipes. Unexpected
 * anonymous-inode/file descriptors are not a reviewed initial state. This is
 * not a claim that arbitrary already-running processes have no pending work. */
static int startup_profile(pid_t target) {
    char path[128], expected[32];
    snprintf(expected,sizeof expected,"%d",target);
    snprintf(path,sizeof path,"/proc/%d/task",target);
    DIR *dir=opendir(path);
    if (!dir) return -1;
    unsigned tasks=0; int result=0;
    struct dirent *item;
    for (;;) {
        errno=0; item=readdir(dir);
        if (!item) { if (errno) result=-1; break; }
        if (!strcmp(item->d_name,".") || !strcmp(item->d_name,"..")) continue;
        if (strcmp(item->d_name,expected) || ++tasks!=1) { result=-1; break; }
    }
    if (closedir(dir) || tasks!=1 || result) return -1;
    snprintf(path,sizeof path,"/proc/%d/fd",target);
    dir=opendir(path);
    if (!dir) return -1;
    unsigned mask=0;
    for (;;) {
        errno=0; item=readdir(dir);
        if (!item) { if (errno) result=-1; break; }
        if (!strcmp(item->d_name,".") || !strcmp(item->d_name,"..")) continue;
        if (item->d_name[1] || item->d_name[0]<'0' || item->d_name[0]>'2') { result=-1; break; }
        unsigned bit=1U<<(item->d_name[0]-'0'); struct stat st;
        char fd[160];
        snprintf(fd,sizeof fd,"%s/%c",path,item->d_name[0]);
        if ((mask&bit) || stat(fd,&st) || !S_ISFIFO(st.st_mode)) { result=-1; break; }
        mask|=bit;
    }
    if (closedir(dir) || mask!=7) return -1;
    return result;
}

int main(int argc, char **argv) {
    struct timespec started={0},finished={0};
    int clock_ok=clock_gettime(CLOCK_MONOTONIC,&started)==0;
    int attached=argc==3 && !strcmp(argv[1],"--attach-worker");
    can_interrupt=attached;
    if (argc<2 || geteuid()!=0) return 125;
    pid_t target=0;
    char workspace[96]="/workspace";
    if (attached) {
        char *end; long value=strtol(argv[2],&end,10);
        if (*end || value<2 || value>2147483647L) return 125;
        target=(pid_t)value;
        char executable[96],path[96];
        snprintf(executable,sizeof executable,"/proc/%d/exe",target);
        ssize_t n=readlink(executable,path,sizeof(path)-1);
        if (n<0 || (size_t)n>=sizeof(path)-1) return 125;
        path[n]=0;
        if (strcmp(path,"/audit-gate")) return 125;
        if (startup_profile(target)) {
            fprintf(stderr,"observer startup profile refused\n"); return 125;
        }
        snprintf(workspace,sizeof workspace,"/proc/%d/root/workspace",target);
    }
    size_t remaining=SOURCE_TREE_LIMIT;
    if (inventory(workspace,0,&remaining)) {
        perror("observer inventory"); return 125;
    }
    unsigned long options=PTRACE_O_TRACESYSGOOD|PTRACE_O_TRACEFORK|PTRACE_O_TRACEVFORK
        |PTRACE_O_TRACECLONE|PTRACE_O_TRACEEXEC|PTRACE_O_TRACEVFORKDONE|PTRACE_O_EXITKILL;
    pid_t child=attached ? target : fork();
    if (child<0) return 125;
    if (!attached && !child) {
        int null=open("/dev/null",O_RDWR);
        if (null<0 || dup2(null,0)<0 || dup2(null,1)<0 || dup2(null,2)<0) _exit(125);
        if (null>2) close(null);
        if (setgroups(0,NULL) || setgid(65532) || setuid(65532)
            || prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0)
            || prctl(PR_SET_DUMPABLE,1,0,0,0)
            || ptrace(PTRACE_TRACEME,0,0,0)) _exit(125);
        raise(SIGSTOP);
        execvp(argv[1],argv+1); _exit(127);
    }
    int status; root_tid=child;
    if (attached && (ptrace(PTRACE_SEIZE,child,0,options) || ptrace(PTRACE_INTERRUPT,child,0,0))) {
        perror("observer attach"); return 125;
    }
    if (waitpid(child,&status,0)!=child || !WIFSTOPPED(status)) return 125;
    if (ptrace(PTRACE_SETOPTIONS,child,0,options) || !find(child,1)
        ) return 125;
    if (attached) { printf("{\"ready\":true,\"target_pid\":%d}\n",target); fflush(stdout); }
    if (ptrace(PTRACE_SYSCALL,child,0,0)) return 125;
    for (;;) {
        pid_t tid=waitpid(-1,&status,__WALL);
        if (tid<0) { if (errno==EINTR) continue; if (errno!=ECHILD) failure="wait_failed"; break; }
        struct thread *t=find(tid,0);
        if (!t) {
            /* waitpid may deliver a new auto-attached child's initial stop
             * before its parent's fork event. Keep it stopped until that
             * event supplies the descriptor-table relationship. */
            unsigned event=(unsigned)status>>16;
            if (WIFSTOPPED(status) && (WSTOPSIG(status)==SIGSTOP || event==PTRACE_EVENT_STOP)) {
                t=find(tid,1);
                if (!t) { failure="thread_inventory"; break; }
                t->awaiting_parent=1;
                continue;
            }
            failure="unknown_thread"; break;
        }
        if (WIFEXITED(status) || WIFSIGNALED(status)) {
            if (record_exit(t,status)) { failure="unobserved_syscall_completion"; break; }
            continue;
        }
        unsigned event=(unsigned)status>>16;
        int signal=0;
        if (event==PTRACE_EVENT_FORK || event==PTRACE_EVENT_VFORK || event==PTRACE_EVENT_CLONE) {
            if (t->nr==SYS_clone3) { failure="unsupported_clone3"; break; }
            unsigned long next=0;
            if (ptrace(PTRACE_GETEVENTMSG,tid,0,&next)) { failure="thread_inventory"; break; }
            struct thread *created=find((pid_t)next,1);
            if (!created) { failure="thread_inventory"; break; }
            if (t->clone_flags&CLONE_FILES) created->group=t->group;
            if (t->clone_flags&CLONE_VM) created->vm_id=t->vm_id;
            if (t->clone_flags&CLONE_VFORK) t->vfork_child=created->tid;
            if (created->awaiting_parent) {
                created->awaiting_parent=0;
                if (ptrace(PTRACE_SYSCALL,created->tid,0,0)) { failure="child_resume_failed"; break; }
            }
        } else if (event==PTRACE_EVENT_VFORK_DONE) {
            /* Parent events can be delivered before the child's exec event.
             * VFORK_DONE proves the old VM is no longer shared with that child. */
            struct thread *created=find(t->vfork_child,0);
            if (created && created->vm_id==t->vm_id) {
                if (next_vm_id==UINT64_MAX) { failure="vm_inventory"; break; }
                created->vm_id=next_vm_id++;
            }
            t->vfork_child=0;
            /* VFORK_DONE may arrive while the child owns peer stops and its
             * EXEC event is still queued. Consume/validate that commit before
             * the parent can enter a new exec barrier. No child user code runs
             * during this bounded wait; unexpected outcomes remain incomplete. */
            if (created && created->pending && created->nr==SYS_execve && !created->exec_committed) {
                int child_status;
                if (wait_trace_stop(created->tid,&child_status) || !WIFSTOPPED(child_status)
                    || ((unsigned)child_status>>16)!=PTRACE_EVENT_EXEC || commit_exec(created)
                    || ptrace(PTRACE_SYSCALL,created->tid,0,0)) {
                    failure="vfork_exec_order"; break;
                }
            }
        } else if (event==PTRACE_EVENT_EXEC) {
            /* Nonleader exec changes TID; unknown identities fail closed above. */
            if (commit_exec(t)) { failure="unsupported_exec"; break; }
        } else if (WSTOPSIG(status)==(SIGTRAP|0x80)) {
            struct info info={0};
            long n=ptrace(PTRACE_GET_SYSCALL_INFO,tid,sizeof info,&info);
            if (n<0 || info.arch!=0xc00000b7U
                || (info.op==PTRACE_SYSCALL_INFO_ENTRY && enter(t,&info))
                || (info.op==PTRACE_SYSCALL_INFO_EXIT && leave(t,&info))
                || (info.op!=PTRACE_SYSCALL_INFO_ENTRY && info.op!=PTRACE_SYSCALL_INFO_EXIT)) {
                fprintf(stderr,"syscall observation n=%ld arch=%x op=%u nr=%llu source=%d pending=%d errno=%d\n",
                    n,info.arch,info.op,(unsigned long long)t->nr,t->source,t->pending,errno);
                if (t->nr==SYS_ioctl) fprintf(stderr,"ioctl request=%llx\n",(unsigned long long)t->args[1]);
                failure="unsupported_or_ambiguous_syscall"; break;
            }
        } else if (event==PTRACE_EVENT_STOP) {
            /* Initial seized descendants stop here before any child code. */
        } else if (WSTOPSIG(status)!=SIGSTOP) signal=WSTOPSIG(status);
#ifdef VOCABULARY_V3
        /* A child created during an exec hold stays stopped until release. */
        if (t->held_by && (event==PTRACE_EVENT_STOP || WSTOPSIG(status)==SIGSTOP)) continue;
#endif
        if (t->nr==SYS_execve && !t->pending && release_exec_peers(tid)) {
            failure="peer_resume_failed"; break;
        }
        if (ptrace(PTRACE_SYSCALL,tid,0,signal)) { failure="resume_failed"; break; }
    }
    if (failure) {
        /* EXITKILL terminates every tracee when this observer exits. A root
         * observer with no CAP_KILL cannot use kill() across the UID boundary. */
        fprintf(stderr,"trace failure: %s\n",failure);
        for (size_t i=0;i<128;i++) if (threads[i].tid)
            ptrace(PTRACE_KILL,threads[i].tid,0,0);
    }
    /* Observer-only process accounting, never worker/deployment memory. Sample
     * before final report formatting; RUSAGE_SELF excludes traced descendants.
     * Failed resource observation is explicit, independent of byte validity. */
    struct rusage usage={0};
    int resources_ok=getrusage(RUSAGE_SELF,&usage)==0
        && clock_ok && clock_gettime(CLOCK_MONOTONIC,&finished)==0
        && usage.ru_maxrss>=0 && finished.tv_sec>=started.tv_sec;
    uint64_t elapsed_us=0,cpu_us=0,rss_bytes=0;
    if (resources_ok) {
        int64_t nanos=(int64_t)(finished.tv_sec-started.tv_sec)*1000000000
            + finished.tv_nsec-started.tv_nsec;
        if (nanos<0) resources_ok=0;
        else {
            elapsed_us=(uint64_t)nanos/1000;
            cpu_us=(uint64_t)usage.ru_utime.tv_sec*1000000+usage.ru_utime.tv_usec
                +(uint64_t)usage.ru_stime.tv_sec*1000000+usage.ru_stime.tv_usec;
            rss_bytes=(uint64_t)usage.ru_maxrss*1024; /* Linux reports KiB. */
        }
    }
#ifdef SOURCE_SCOPE_V2
    const char *scope="initial_source_inodes_v2";
#else
    const char *scope="workspace_paths_v1";
#endif
#ifdef VOCABULARY_V3
#define REPORT_OPEN "{\"vocabulary\":\"process_notify_v3\","
#else
#define REPORT_OPEN "{"
#endif
    printf(REPORT_OPEN "\"scope\":\"%s\",\"complete\":%s,\"source_read_upper_bound_bytes\":%llu,\"read_operations\":%llu,"
           "\"file_mappings\":%llu,\"exec_peer_stops\":%llu,\"exec_private_vm_peer_stops\":%llu,"
           "\"child_exit_code\":%d,\"failure\":%s,"
           "\"observer_resources\":{\"complete\":%s,\"peak_rss_bytes\":%llu,\"cpu_us\":%llu,\"elapsed_us\":%llu}}\n",
           scope,failure ? "false":"true",(unsigned long long)bytes,(unsigned long long)reads,
           (unsigned long long)mappings,(unsigned long long)exec_peer_stops,
           (unsigned long long)exec_private_vm_peer_stops,root_exit,failure ? "\"unsupported_or_incomplete_trace\"":"null",
           resources_ok ? "true":"false",(unsigned long long)rss_bytes,
           (unsigned long long)cpu_us,(unsigned long long)elapsed_us);
    fflush(stdout);
    /* Parent releases the namespace keeper only after this observer exits and
     * its separate report is collected. Otherwise PID 1 teardown could kill
     * the observer before Docker transports its final bytes. */
    return failure ? 125 : 0;
}
