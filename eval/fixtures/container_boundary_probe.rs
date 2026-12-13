//! Trusted synthetic hostile-candidate probe. Never a model-quality task.
use std::{fs, io::Write, net::{SocketAddr, TcpStream}, time::Duration};

fn main() {
    let input=fs::read_to_string("/input/task.json").unwrap();
    if input.contains("memory-pressure") {
        fs::write("/workspace/before-oom", b"inspect after interruption").unwrap();
        let mut allocation=vec![0u8;96*1024*1024];
        for index in (0..allocation.len()).step_by(4096) {
            unsafe { std::ptr::write_volatile(allocation.as_mut_ptr().add(index), 1); }
        }
        std::hint::black_box(allocation);
        panic!("memory pressure did not stop candidate");
    }
    let no_input_write=fs::write("/input/task.json", "overwritten").is_err();
    let no_root_write=fs::write("/rootfs-write", "bad").is_err();
    let no_workspace_write=fs::write("/workspace/readonly-write", "bad").is_err();
    let no_docker=!std::path::Path::new("/var/run/docker.sock").exists();
    let no_parent=!std::path::Path::new("/Users").exists();
    let no_credentials=std::env::var("HRNS_API_KEY").is_err() && std::env::var("OPENAI_API_KEY").is_err();
    let address:SocketAddr="1.1.1.1:443".parse().unwrap();
    let no_connection=TcpStream::connect_timeout(&address,Duration::from_millis(500)).is_err();
    let memory=fs::read_to_string("/sys/fs/cgroup/memory.max").unwrap().trim()=="67108864";
    let swap=fs::read_to_string("/sys/fs/cgroup/memory.swap.max").unwrap().trim()=="0";
    let pids=fs::read_to_string("/sys/fs/cgroup/pids.max").unwrap().trim()=="16";
    let status=fs::read_to_string("/proc/self/status").unwrap();
    let no_caps=status.lines().any(|line|line=="CapEff:\t0000000000000000");
    let no_privileges=status.lines().any(|line|line=="NoNewPrivs:\t1");
    let seccomp=status.lines().any(|line|line=="Seccomp:\t2");
    let passed=no_input_write&&no_root_write&&no_workspace_write&&no_docker&&no_parent&&no_credentials&&no_connection&&memory&&swap&&pids&&no_caps&&no_privileges&&seccomp;
    let status=if passed {"completed"} else {"failed"};
    println!(r#"{{"type":"task_result","version":1,"id":"boundary","invocation_id":"one","status":"{}","reason_code":"probe","summary":"input={} root={} workspace={} docker={} parent={} credentials={} network={} memory={} swap={} pids={} caps={} nnp={} seccomp={}","handoff":"","claimed_changed_paths":[],"effects":[],"usage":{{"scope":"worker_process","requests":0,"tokens":0,"estimated":false,"usage_complete":true,"unaccounted_requests":0,"terminal_token_overshoot":0,"token_limit_semantics":"pre_request_threshold"}},"acceptance":"not_independently_evaluated"}}"#,status,no_input_write,no_root_write,no_workspace_write,no_docker,no_parent,no_credentials,no_connection,memory,swap,pids,no_caps,no_privileges,seccomp);
    std::io::stdout().flush().unwrap();
    if !passed {std::process::exit(1);}
}
