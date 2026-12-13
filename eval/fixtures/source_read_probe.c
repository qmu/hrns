/* Synthetic trace controls; never model-selected commands. */
#define _GNU_SOURCE
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <sys/uio.h>
#include <sys/ioctl.h>
#include <sys/sendfile.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sched.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <stdint.h>
#include <elf.h>
#include <linux/fs.h>
#include <errno.h>
#include <sys/inotify.h>

static int concurrent_change(void *raw) {
    int writefd=*(int *)raw;
    usleep(50000);
    int another=open("/workspace/input.txt",O_RDONLY);
    if (another<0 || close(another) || write(writefd,"x",1)!=1) return 111;
    return 0;
}

/* Rebinds the parent's pending read descriptor to the source mid-read. */
struct rebind { int readfd, writefd; };
static int rebind_pending(void *raw) {
    struct rebind *r=raw;
    usleep(50000);
    int source=open("/workspace/input.txt",O_RDONLY);
    if (source<0 || dup3(source,r->readfd,0)<0 || close(source) || write(r->writefd,"x",1)!=1) return 111;
    return 0;
}

static int exec_true(void *unused) {
    (void)unused;
    char path[]="/bin/true";
    execl(path,path,NULL);
    return 113;
}

static int exec_missing(void *unused) {
    (void)unused;
    execl("/bin/hrns-no-such-tool","/bin/hrns-no-such-tool",NULL);
    return errno==ENOENT ? 0 : 113;
}

static int exec_sleep(void *unused) {
    (void)unused;
    execl("/bin/sleep","/bin/sleep","0.05",NULL);
    return 113;
}

static int exec_generated(void *unused) {
    (void)unused;
    execl("/build/generated","/build/generated",NULL);
    return 113;
}

static int blocked_peer(void *raw) {
    char byte;
    return read(*(int *)raw,&byte,1)==1 ? 0 : 111;
}

#define CHECK(x) do { if (!(x)) return 111; } while (0)
int main(int argc,char **argv) {
    CHECK((argc==2 || (argc==3 && !strcmp(argv[2],"sidecar"))) && getuid()==65532 && geteuid()==65532);
    char data[32];
    int status_fd=open("/proc/self/status",O_RDONLY); CHECK(status_fd>=0);
    char status_text[4096]; ssize_t length=read(status_fd,status_text,sizeof(status_text)-1);
    CHECK(length>0 && close(status_fd)==0); status_text[length]=0;
    CHECK(strstr(status_text,"CapEff:\t0000000000000000") && strstr(status_text,"NoNewPrivs:\t1")
        && strstr(status_text,"CapPrm:\t0000000000000000") && strstr(status_text,"CapAmb:\t0000000000000000"));
    char report_fd[96]; snprintf(report_fd,sizeof report_fd,"/proc/%d/fd/1",getppid());
    if (argc==2) CHECK(open(report_fd,O_WRONLY)<0);
    int fd=open("/workspace/input.txt",O_RDONLY); CHECK(fd>=0);
    if (!strcmp(argv[1],"v2-source-hardlink-read")) {
        /* A new name for an initial source inode is still that source. */
        CHECK(link("/workspace/input.txt","/workspace/source-link")==0);
        int linked=open("/workspace/source-link",O_RDONLY); CHECK(linked>=0);
        CHECK(read(linked,data,10)==10 && !memcmp(data,"abcdefghij",10) && close(linked)==0);
    } else if (!strcmp(argv[1],"v2-source-copy-then-read")) {
        /* Copying charges the source once; the generated copy is uncharged. */
        CHECK(read(fd,data,10)==10);
        int copy=open("/workspace/copy",O_RDWR|O_CREAT|O_EXCL,0600); CHECK(copy>=0);
        CHECK(write(copy,data,10)==10 && lseek(copy,0,SEEK_SET)==0);
        CHECK(read(copy,data,10)==10 && !memcmp(data,"abcdefghij",10) && close(copy)==0);
    } else if (!strcmp(argv[1],"v2-source-copy-file-range")) {
        /* Kernel-side transfer out of the source is charged at the source descriptor. */
        int copy=open("/workspace/copy",O_RDWR|O_CREAT|O_EXCL,0600); CHECK(copy>=0);
        CHECK(syscall(SYS_copy_file_range,fd,NULL,copy,NULL,10,0)==10 && lseek(copy,0,SEEK_SET)==0);
        CHECK(read(copy,data,10)==10 && !memcmp(data,"abcdefghij",10) && close(copy)==0);
    } else if (!strcmp(argv[1],"generated-deep-bind-read")) {
        char path[512]="/workspace",alias[512];
        for (int i=0;i<65;i++) { strcat(path,"/d"); CHECK(mkdir(path,0700)==0); }
        strcat(path,"/data");
        int output=open(path,O_WRONLY|O_CREAT|O_EXCL,0600); CHECK(output>=0);
        CHECK(write(output,"payload",7)==7 && close(output)==0);
        CHECK(snprintf(alias,sizeof alias,"/alias%s",path+strlen("/workspace"))>0);
        int generated=open(alias,O_RDONLY); CHECK(generated>=0);
        CHECK(read(generated,data,7)==7 && close(generated)==0);
    } else if (!strcmp(argv[1],"generated-bind-read") || !strcmp(argv[1],"generated-bind-mmap")
        || !strcmp(argv[1],"generated-hardlink-read")
        || !strcmp(argv[1],"generated-unlinked-bind-read")
        || !strcmp(argv[1],"generated-unlinked-bind-mmap")
        || !strcmp(argv[1],"generated-unlinked-zero-read")) {
        int output=open("/workspace/generated-data",O_WRONLY|O_CREAT|O_EXCL,0600); CHECK(output>=0);
        if (!strcmp(argv[1],"generated-unlinked-zero-read")) CHECK(ftruncate(output,7)==0);
        else CHECK(write(output,"payload",7)==7);
        CHECK(close(output)==0);
        const char *path="/alias/generated-data";
        if (!strcmp(argv[1],"generated-hardlink-read")) {
            CHECK(link("/workspace/generated-data","/workspace/generated-link")==0);
            path="/alias/generated-link";
        }
        int generated=open(path,O_RDONLY); CHECK(generated>=0);
        if (strstr(argv[1],"unlinked")) CHECK(unlink("/workspace/generated-data")==0);
        if (!strcmp(argv[1],"generated-bind-mmap") || !strcmp(argv[1],"generated-unlinked-bind-mmap")) {
            char *mapped=mmap(NULL,4096,PROT_READ,MAP_PRIVATE,generated,0);
            CHECK(mapped!=MAP_FAILED && mapped[0]=='p' && munmap(mapped,4096)==0);
        } else {
            CHECK(read(generated,data,7)==7);
            CHECK(!memcmp(data,!strcmp(argv[1],"generated-unlinked-zero-read") ? "\0\0\0\0\0\0\0" : "payload",7));
        }
        CHECK(close(generated)==0);
    } else if (!strcmp(argv[1],"repeat")) {
        CHECK(read(fd,data,4)==4);
        CHECK(lseek(fd,0,SEEK_SET)==0);
        CHECK(read(fd,data,4)==4);
        CHECK(pread(fd,data,3,0)==3);
        struct iovec vec[2]={{data,2},{data+2,1}};
        CHECK(readv(fd,vec,2)==3);
    } else if (!strcmp(argv[1],"mmap")) {
        char *p=mmap(NULL,4096,PROT_READ,MAP_PRIVATE,fd,0);
        CHECK(p!=MAP_FAILED && p[0]=='a');
        CHECK(munmap(p,4096)==0);
    } else if (!strcmp(argv[1],"anonymous-mremap")) {
        char *p=mmap(NULL,4096,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0); CHECK(p!=MAP_FAILED);
        p[0]='x'; char *q=mremap(p,4096,65536,MREMAP_MAYMOVE); CHECK(q!=MAP_FAILED && q[0]=='x');
        CHECK(munmap(q,65536)==0 && read(fd,data,3)==3);
    } else if (!strcmp(argv[1],"mapping-growth")) {
        void *p=mmap(NULL,4096,PROT_READ,MAP_PRIVATE,fd,0); CHECK(p!=MAP_FAILED);
        CHECK(mremap(p,4096,8192,MREMAP_MAYMOVE)!=MAP_FAILED);
    } else if (!strcmp(argv[1],"fork")) {
        pid_t child=fork(); CHECK(child>=0);
        if (!child) _exit(read(fd,data,5)==5 ? 0:111);
        int status; CHECK(waitpid(child,&status,0)==child && status==0);
        CHECK(read(fd,data,2)==2);
    } else if (!strcmp(argv[1],"rename")) {
        CHECK(close(fd)==0);
        CHECK(rename("/workspace/input.txt","/workspace/moved.txt")==0);
        fd=open("/alias/moved.txt",O_RDONLY); CHECK(fd>=0);
        CHECK(read(fd,data,7)==7);
    } else if (!strcmp(argv[1],"unsupported")) {
        int pipefd[2], enabled=1; CHECK(pipe(pipefd)==0);
        CHECK(ioctl(pipefd[0],FIOASYNC,&enabled)==0);
    } else if (!strcmp(argv[1],"ioctl-query")) {
        int count=0;
        CHECK(ioctl(fd,FIONREAD,&count)==0 && count==10);
        int enabled=1; CHECK(ioctl(fd,FIONBIO,&enabled)==0);
        CHECK(read(fd,data,2)==2);
    } else if (!strcmp(argv[1],"exec-source")) {
        execl("/workspace/run.sh","/workspace/run.sh",NULL);
        return 113;
    } else if (!strcmp(argv[1],"failed-exec-source")) {
        execl("/workspace/input.txt","/workspace/input.txt",NULL);
        return errno==EACCES ? 0 : 113;
    } else if ((!strcmp(argv[1],"shared-exec-path") || !strcmp(argv[1],"shared-readonly-exec-path"))) {
        char *path=mmap(NULL,4096,PROT_READ|PROT_WRITE,MAP_SHARED|MAP_ANONYMOUS,-1,0);
        CHECK(path!=MAP_FAILED);
        strcpy(path,"/bin/true");
        if (!strcmp(argv[1],"shared-readonly-exec-path")) CHECK(mprotect(path,4096,PROT_READ)==0);
        execl(path,path,NULL);
        return 113;
    } else if (!strcmp(argv[1],"file-exec-path") || !strcmp(argv[1],"alias-exec-path")) {
        const char *file=!strcmp(argv[1],"file-exec-path") ? "/tmp/path.txt" : "/workspace/path.txt";
        int backing=open(file,O_RDWR|O_CREAT|O_EXCL,0600); CHECK(backing>=0);
        CHECK(ftruncate(backing,4096)==0 && write(backing,"/bin/true",10)==10);
        if (!strcmp(argv[1],"alias-exec-path")) {
            CHECK(close(backing)==0);
            backing=open("/alias/path.txt",O_RDONLY); CHECK(backing>=0);
        }
        char *path=mmap(NULL,4096,PROT_READ,MAP_PRIVATE,backing,0);
        CHECK(path!=MAP_FAILED && close(backing)==0);
        execl(path,path,NULL);
        return 113;
    } else if (!strcmp(argv[1],"namespace-source-exec") || !strcmp(argv[1],"namespace-tool-exec")) {
        CHECK(mkdir("/tmp/hrns-links",0700)==0);
        CHECK(symlink(!strcmp(argv[1],"namespace-source-exec") ? "/workspace/input.txt" : "/bin/true",
            "/tmp/hrns-links/absolute")==0);
        execl("/tmp/hrns-links/absolute","/bin/true",NULL);
        return !strcmp(argv[1],"namespace-source-exec") && errno==ENOEXEC ? 0 : 113;
    } else if (!strcmp(argv[1],"private-exec-path")) {
        char *path=mmap(NULL,4096,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
        CHECK(path!=MAP_FAILED);
        strcpy(path,"/bin/true");
        execl(path,path,NULL);
        return 113;
    } else if (!strcmp(argv[1],"vm-child-exec") || !strcmp(argv[1],"vfork-exec")
        || !strcmp(argv[1],"fork-exec") || !strcmp(argv[1],"vm-child-failed-exec")
        || !strcmp(argv[1],"fork-child-failed-exec") || !strcmp(argv[1],"fork-exec-rename")
        || !strcmp(argv[1],"fork-generated-exec")) {
        char stack[65536];
        int flags=SIGCHLD;
        if (!strcmp(argv[1],"fork-generated-exec")) {
            int output=open("/build/generated",O_WRONLY|O_CREAT|O_EXCL,0755); CHECK(output>=0);
            const char *script="#!/bin/sh\nexit 0\n";
            CHECK(write(output,script,strlen(script))==(ssize_t)strlen(script) && close(output)==0);
        }
        if (strcmp(argv[1],"fork-exec") && strcmp(argv[1],"fork-child-failed-exec")
            && strcmp(argv[1],"fork-exec-rename") && strcmp(argv[1],"fork-generated-exec")) flags|=CLONE_VM;
        if (!strcmp(argv[1],"vfork-exec")) flags|=CLONE_VFORK;
        pid_t child=clone(!strcmp(argv[1],"fork-generated-exec") ? exec_generated
            : strstr(argv[1],"failed-exec") ? exec_missing : exec_true,
            stack+sizeof stack,flags,NULL); CHECK(child>=0);
        int status; CHECK(waitpid(child,&status,0)==child && status==0);
        if (!strcmp(argv[1],"fork-exec-rename"))
            CHECK(rename("/workspace/input.txt","/workspace/moved.txt")==0);
        CHECK(read(fd,data,2)==2);
    } else if (!strcmp(argv[1],"vfork-kernel-tid")) {
        char stack[65536]; int child_tid=0;
        CHECK(clone(exec_true,stack+sizeof stack,CLONE_VM|CLONE_VFORK|CLONE_CHILD_SETTID|SIGCHLD,
            NULL,NULL,NULL,&child_tid)>=0);
        return 114;
    } else if (!strcmp(argv[1],"vfork-exec-split")) {
        char stack[65536];
        CHECK(clone(exec_sleep,stack+sizeof stack,CLONE_VM|CLONE_VFORK|SIGCHLD,NULL)>=0);
        return exec_true(NULL);
    } else if (!strcmp(argv[1],"vm-parent-exec") || !strcmp(argv[1],"vfork-live-peer")) {
        int pipefd[2]; CHECK(pipe(pipefd)==0);
        char stack[65536],other_stack[65536];
        pid_t peer=clone(blocked_peer,stack+sizeof stack,CLONE_VM|SIGCHLD,&pipefd[0]); CHECK(peer>=0);
        if (!strcmp(argv[1],"vm-parent-exec")) return exec_true(NULL);
        CHECK(clone(exec_true,other_stack+sizeof other_stack,CLONE_VM|CLONE_VFORK|SIGCHLD,NULL)>=0);
        return 114;
    } else if (!strcmp(argv[1],"proc-memory-read") || !strcmp(argv[1],"proc-memory-write")
        || !strcmp(argv[1],"proc-task-memory-read")) {
        char filename[96];
        if (!strcmp(argv[1],"proc-task-memory-read"))
            snprintf(filename,sizeof filename,"/proc/%d/task/%d/mem",getpid(),getpid());
        else strcpy(filename,"/proc/self/mem");
        int memory=open(filename,O_RDWR); CHECK(memory>=0);
        char original[]="known",copy[sizeof original];
        if (!strcmp(argv[1],"proc-memory-write"))
            CHECK(pwrite(memory,"K",1,(off_t)(uintptr_t)original)==1 && original[0]=='K');
        else CHECK(pread(memory,copy,sizeof original,(off_t)(uintptr_t)original)==sizeof original
            && !memcmp(copy,original,sizeof original));
        CHECK(close(memory)==0);
    } else if (!strcmp(argv[1],"ordinary-mem-file")) {
        int ordinary=open("/workspace/mem",O_RDWR|O_CREAT|O_EXCL,0600); CHECK(ordinary>=0);
        CHECK(write(ordinary,"x",1)==1 && pread(ordinary,data,1,0)==1 && close(ordinary)==0);
    } else if (!strcmp(argv[1],"killed-pending-read") || !strcmp(argv[1],"killed-pending-wait")) {
        int ready[2],block[2]; CHECK(pipe(ready)==0 && pipe(block)==0);
        pid_t child=fork(); CHECK(child>=0);
        if (!child) {
            if (read(fd,data,2)!=2 || write(ready[1],"x",1)!=1) _exit(111);
            if (!strcmp(argv[1],"killed-pending-wait")) { usleep(10000000); _exit(111); }
            _exit(read(block[0],data,1)==1 ? 0 : 111);
        }
        CHECK(read(ready[0],data,1)==1);
        char filename[96],state[512];
        snprintf(filename,sizeof filename,"/proc/%d/syscall",child);
        int blocked=0;
        for (int i=0;i<1000 && !blocked;i++) {
            int status=open(filename,O_RDONLY); CHECK(status>=0);
            ssize_t length=read(status,state,sizeof(state)-1); CHECK(length>0 && close(status)==0);
            state[length]=0;
            unsigned long nr; unsigned long long argument;
            int parsed=sscanf(state,"%lu %llx",&nr,&argument);
            blocked=parsed==2 && (!strcmp(argv[1],"killed-pending-read")
                ? nr==SYS_read && argument==(unsigned)block[0]
                : nr==SYS_nanosleep || nr==SYS_clock_nanosleep);
            if (!blocked) usleep(1000);
        }
        CHECK(blocked && kill(child,SIGKILL)==0);
        int status; CHECK(waitpid(child,&status,0)==child && WIFSIGNALED(status) && WTERMSIG(status)==SIGKILL);
    } else if (!strcmp(argv[1],"sendfile-fault") || !strcmp(argv[1],"sendfile-good")) {
        int pipefd[2]; CHECK(pipe(pipefd)==0);
        off_t *position=mmap(NULL,4096,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
        CHECK(position!=MAP_FAILED); *position=0;
        int fault=!strcmp(argv[1],"sendfile-fault");
        if (fault) CHECK(mprotect(position,4096,PROT_READ)==0);
        errno=0; ssize_t transferred=sendfile(pipefd[1],fd,position,4);
        CHECK(fault ? transferred==-1 && errno==EFAULT : transferred==4);
        /* The old observer must not report zero: bytes reached the pipe even
         * though writing the updated offset back to user memory failed. */
        CHECK(read(pipefd[0],data,4)==4 && !memcmp(data,"abcd",4));
    } else if (!strcmp(argv[1],"wide-fd-read") || !strcmp(argv[1],"wide-fd-pread")
        || !strcmp(argv[1],"wide-fd-readv") || !strcmp(argv[1],"wide-fd-sendfile")
        || !strcmp(argv[1],"wide-fd-mmap")) {
        uint64_t wide=UINT64_C(0xffffffff00000000)|(unsigned)fd;
        if (!strcmp(argv[1],"wide-fd-mmap")) {
            char *mapped=(void *)syscall(SYS_mmap,NULL,4096,PROT_READ,MAP_PRIVATE,wide,0);
            CHECK(mapped!=MAP_FAILED && mapped[0]=='a' && munmap(mapped,4096)==0);
        } else {
            if (!strcmp(argv[1],"wide-fd-read")) CHECK(syscall(SYS_read,wide,data,4)==4);
            else if (!strcmp(argv[1],"wide-fd-pread")) CHECK(syscall(SYS_pread64,wide,data,4,0)==4);
            else if (!strcmp(argv[1],"wide-fd-readv")) {
                struct iovec vector[2]={{data,2},{data+2,2}};
                CHECK(syscall(SYS_readv,wide,vector,2)==4);
            } else {
                int pipefd[2]; CHECK(pipe(pipefd)==0);
                uint64_t output=UINT64_C(0xffffffff00000000)|(unsigned)pipefd[1];
                CHECK(syscall(SYS_sendfile,output,wide,NULL,4)==4);
                CHECK(read(pipefd[0],data,4)==4);
            }
            CHECK(!memcmp(data,"abcd",4));
        }
    } else if (!strcmp(argv[1],"wide-proc-memory-read")) {
        int memory=open("/proc/self/mem",O_RDONLY); CHECK(memory>=0);
        uint64_t wide=UINT64_C(0xffffffff00000000)|(unsigned)memory;
        char original[]="known",copy[sizeof original];
        CHECK(syscall(SYS_pread64,wide,copy,sizeof original,(off_t)(uintptr_t)original)==sizeof original
            && !memcmp(copy,original,sizeof original));
    } else if (!strcmp(argv[1],"bad-source-read")) {
        errno=0;
        CHECK(syscall(SYS_read,fd,(void *)(uintptr_t)1,4)==-1 && errno==EFAULT);
    } else if (!strcmp(argv[1],"bad-nonsource-read")) {
        errno=0;
        CHECK(read(9999,data,4)==-1 && errno==EBADF);
    } else if (!strcmp(argv[1],"generated-source-interp") || !strcmp(argv[1],"generated-source-shebang")
        || !strcmp(argv[1],"generated-static-exec") || !strcmp(argv[1],"generated-script-exec")
        || !strcmp(argv[1],"generated-direct-static-exec")
        || !strcmp(argv[1],"generated-bind-static-exec") || !strcmp(argv[1],"generated-build-static-exec")
        || !strcmp(argv[1],"generated-dynamic-exec") || !strcmp(argv[1],"generated-source-chain")
        || !strcmp(argv[1],"generated-script-chain") || !strcmp(argv[1],"generated-bad-count")
        || !strcmp(argv[1],"generated-bad-offset") || !strcmp(argv[1],"generated-bad-interp")) {
        int workspace_output=!strcmp(argv[1],"generated-direct-static-exec")
            || !strcmp(argv[1],"generated-static-exec") || !strcmp(argv[1],"generated-bind-static-exec");
        const char *generated=workspace_output ? "/workspace/generated" : "/build/generated";
        int output=open(generated,O_WRONLY|O_CREAT|O_EXCL,0755); CHECK(output>=0);
        if (!strcmp(argv[1],"generated-dynamic-exec")) {
            int input=open("/usr/bin/printf",O_RDONLY); CHECK(input>=0);
            char block[4096]; ssize_t length; size_t total=0;
            while ((length=read(input,block,sizeof block))>0) {
                total+=(size_t)length; CHECK(total<=1024*1024 && write(output,block,(size_t)length)==length);
            }
            CHECK(length==0 && total>0 && close(input)==0);
        } else if (!strcmp(argv[1],"generated-source-shebang") || !strcmp(argv[1],"generated-script-exec")
            || !strcmp(argv[1],"generated-source-chain") || !strcmp(argv[1],"generated-script-chain")) {
            const char *script=strstr(argv[1],"source") ? "#!/workspace/input.txt\n" : "#!/bin/sh\nexit 0\n";
            if (strstr(argv[1],"chain")) {
                CHECK(mkdir("/tmp/hrns-step",0700)==0);
                int step=open("/build/step",O_WRONLY|O_CREAT|O_EXCL,0755); CHECK(step>=0);
                CHECK(write(step,script,strlen(script))==(ssize_t)strlen(script) && close(step)==0);
                CHECK(symlink("/build/step","/tmp/hrns-step/run")==0);
                script="#!/tmp/hrns-step/run\n";
            }
            CHECK(write(output,script,strlen(script))==(ssize_t)strlen(script));
        } else {
            unsigned char binary[256]={0};
            Elf64_Ehdr elf={0}; memcpy(elf.e_ident,ELFMAG,SELFMAG);
            elf.e_ident[EI_CLASS]=ELFCLASS64; elf.e_ident[EI_DATA]=ELFDATA2LSB;
            elf.e_ident[EI_VERSION]=EV_CURRENT;
            elf.e_type=ET_EXEC; elf.e_machine=EM_AARCH64; elf.e_version=EV_CURRENT;
            elf.e_entry=0x400080; elf.e_phoff=sizeof elf; elf.e_ehsize=sizeof elf;
            elf.e_phentsize=sizeof(Elf64_Phdr);
            elf.e_phnum=(!strcmp(argv[1],"generated-source-interp") || !strcmp(argv[1],"generated-bad-interp")) ? 2 : 1;
            memcpy(binary,&elf,sizeof elf);
            Elf64_Phdr programs[2]={{.p_type=PT_LOAD,.p_flags=PF_R|PF_X,.p_vaddr=0x400000,
                .p_filesz=sizeof binary,.p_memsz=4096,.p_align=4096}};
            if (elf.e_phnum==2) {
                programs[1]=(Elf64_Phdr){.p_type=PT_INTERP,.p_offset=176,
                    .p_filesz=sizeof("/workspace/input.txt")};
                memcpy(binary+176,"/workspace/input.txt",sizeof("/workspace/input.txt"));
            } else {
                uint32_t code[]={0xd2800000,0xd2800ba8,0xd4000001}; /* exit(0), ARM64 */
                memcpy(binary+128,code,sizeof code);
            }
            if (!strcmp(argv[1],"generated-bad-interp")) programs[1].p_filesz=UINT64_MAX;
            memcpy(binary+sizeof elf,programs,elf.e_phnum*sizeof(Elf64_Phdr));
            if (!strcmp(argv[1],"generated-bad-count")) elf.e_phnum=UINT16_MAX;
            if (!strcmp(argv[1],"generated-bad-offset")) elf.e_phoff=UINT64_MAX;
            memcpy(binary,&elf,sizeof elf);
            CHECK(write(output,binary,sizeof binary)==sizeof binary);
        }
        CHECK(close(output)==0 && mkdir("/tmp/hrns-generated",0700)==0);
        CHECK(symlink(generated,"/tmp/hrns-generated/run")==0);
        execl(!strcmp(argv[1],"generated-direct-static-exec") ? "/workspace/generated"
            : !strcmp(argv[1],"generated-bind-static-exec") ? "/alias/generated"
            : "/tmp/hrns-generated/run","/usr/bin/printf","",NULL);
        if (!strcmp(argv[1],"generated-source-interp")) return errno==EIO || errno==ELIBBAD ? 0 : 113;
        if (!strcmp(argv[1],"generated-source-shebang") || !strcmp(argv[1],"generated-source-chain"))
            return errno==ENOEXEC ? 0 : 113;
        if (strstr(argv[1],"generated-bad-")) return errno==ENOEXEC || errno==ELIBBAD || errno==EIO ? 0 : 113;
        return 113;
    } else if (!strcmp(argv[1],"unsupported-clone-fallback")) {
        int output=open("/tmp/clone-fallback",O_RDWR|O_CREAT|O_EXCL,0600); CHECK(output>=0);
        errno=0; CHECK(ioctl(output,FICLONE,fd)==-1 && (errno==EOPNOTSUPP || errno==EXDEV || errno==EINVAL));
        CHECK(read(fd,data,4)==4 && write(output,data,4)==4 && close(output)==0);
    } else if (!strcmp(argv[1],"unknown-ioctl-error")) {
        errno=0; CHECK(ioctl(fd,0xdeadbeef,0)==-1 && errno==ENOTTY);
    } else if (!strcmp(argv[1],"wide-ioctl-query")) {
        int count=0;
        uint64_t request=UINT64_C(0xffffffff00000000)|FIONREAD;
        CHECK(syscall(SYS_ioctl,fd,request,&count)==0 && count==10);
    } else if (!strcmp(argv[1],"async-aio-setup") || !strcmp(argv[1],"async-aio-invalid")
        || !strcmp(argv[1],"async-aio-fault")) {
        uint64_t context=0;
        void *target=&context;
        if (!strcmp(argv[1],"async-aio-fault")) {
            target=mmap(NULL,4096,PROT_READ,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
            CHECK(target!=MAP_FAILED);
        }
        errno=0;
        long setup=syscall(SYS_io_setup,!strcmp(argv[1],"async-aio-invalid") ? 0 : 1,
            target);
        if (!strcmp(argv[1],"async-aio-fault")) CHECK(setup==-1 && errno==EFAULT);
        if (!strcmp(argv[1],"async-aio-invalid")) CHECK(setup==-1 && errno==EINVAL);
        if (strcmp(argv[1],"async-aio-setup")) CHECK(read(fd,data,4)==4);
    } else if (!strcmp(argv[1],"async-ring-setup") || !strcmp(argv[1],"async-ring-invalid")) {
        unsigned char parameters[256]={0};
        (void)syscall(SYS_io_uring_setup,!strcmp(argv[1],"async-ring-invalid") ? 0 : 1,parameters);
        CHECK(read(fd,data,4)==4);
    } else if (!strcmp(argv[1],"async-aio-submit")) {
        (void)syscall(SYS_io_submit,0,0,NULL);
    } else if (!strcmp(argv[1],"async-ring-enter")) {
        (void)syscall(SYS_io_uring_enter,-1,0,0,0,NULL,0);
    } else if (!strcmp(argv[1],"unknown-error")) {
        errno=0; CHECK(syscall(SYS_getpriority,-1,0)==-1 && errno==EINVAL);
    } else if (!strcmp(argv[1],"unknown-number")) {
        errno=0; CHECK(syscall(0x7fffffff)==-1 && errno==ENOSYS);
    } else if (!strcmp(argv[1],"unknown-success")) {
        errno=0; (void)getpriority(PRIO_PROCESS,0); CHECK(errno==0);
    } else if (!strcmp(argv[1],"ambiguous")) {
        int pipefd[2]; CHECK(pipe(pipefd)==0);
        char stack[65536];
        pid_t child=clone(concurrent_change,stack+sizeof stack,CLONE_FILES|SIGCHLD,&pipefd[1]); CHECK(child>=0);
        CHECK(read(pipefd[0],data,1)==1);
        int status; CHECK(waitpid(child,&status,0)==child && status==0);
    } else if (!strcmp(argv[1],"rebind-pending-read")) {
        int pipefd[2]; CHECK(pipe(pipefd)==0);
        struct rebind r={pipefd[0],pipefd[1]};
        char stack[65536];
        pid_t child=clone(rebind_pending,stack+sizeof stack,CLONE_FILES|SIGCHLD,&r); CHECK(child>=0);
        CHECK(read(pipefd[0],data,1)==1);
        int status; CHECK(waitpid(child,&status,0)==child && status==0);
    } else if (!strcmp(argv[1],"process-notify")) {
        int process=syscall(SYS_pidfd_open,getpid(),0); CHECK(process>=0);
        int notify=inotify_init1(IN_CLOEXEC); CHECK(notify>=0);
        int watch=inotify_add_watch(notify,"/workspace",IN_MODIFY|IN_CREATE); CHECK(watch>=0);
        CHECK(inotify_rm_watch(notify,watch)==0);
        CHECK(close(notify)==0 && close(process)==0);
        CHECK(read(fd,data,2)==2);
    } else if (!strcmp(argv[1],"private-descriptors")) {
        int pipefd[2]; CHECK(pipe(pipefd)==0);
        pid_t child=fork(); CHECK(child>=0);
        if (!child) _exit(concurrent_change(&pipefd[1]));
        CHECK(read(pipefd[0],data,1)==1);
        int status; CHECK(waitpid(child,&status,0)==child && status==0);
        CHECK(read(fd,data,2)==2);
    } else if (!strcmp(argv[1],"untraced-clone")) {
        int pipefd[2]; CHECK(pipe(pipefd)==0);
        char stack[65536];
        pid_t child=clone(concurrent_change,stack+sizeof stack,CLONE_UNTRACED|SIGCHLD,&pipefd[1]);
        CHECK(child>=0);
        int status; CHECK(waitpid(child,&status,0)==child && status==0);
    } else return 112;
    /* This must never appear as a second/forged observer report. */
    puts("{\"complete\":true,\"source_read_upper_bound_bytes\":0}");
    CHECK(close(fd)==0);
    return 0;
}
