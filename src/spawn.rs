//! Every hrns-owned process launch carries its explicit, non-widening access.
use crate::{config::Access,error::Result};
use std::{ffi::OsStr,process::Command};

pub(crate) const LAUNCHED: &str = "HRNS_LAUNCHED_BY_HRNS";

pub(crate) fn agent(parent:Access,requested:Access)->Result<Command> {
    agent_executable(std::env::current_exe()?,parent,requested)
}

pub(crate) fn agent_executable(executable:impl AsRef<OsStr>,parent:Access,requested:Access)->Result<Command> {
    if requested>parent {bail!("child access cannot exceed its parent; choose a narrower --access");}
    let mut command=Command::new(executable);
    command.env_remove("GEMINI_API_KEY");
    command.env(LAUNCHED,"1");
    command.args(["--access",requested.as_str()]);
    Ok(command)
}

pub(crate) fn control()->Result<Command> {
    Ok(control_executable(std::env::current_exe()?))
}

pub(crate) fn control_executable(executable:impl AsRef<OsStr>)->Command {
    let mut command=Command::new(executable);
    command.env(LAUNCHED,"1");
    command
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn child_access_only_narrows() {
        assert!(agent(Access::Hermetic,Access::Full).is_err());
        assert!(agent(Access::Workspace,Access::Full).is_err());
        assert!(agent(Access::Full,Access::Hermetic).is_ok());
        assert!(agent(Access::Full,Access::Full).is_ok());
    }
    #[test]
    fn production_self_launches_use_the_checked_helper() {
        fn visit(path:&std::path::Path) {
            for entry in std::fs::read_dir(path).unwrap() {
                let path=entry.unwrap().path();
                if path.is_dir() {visit(&path);continue;}
                if path.extension().and_then(|v|v.to_str())!=Some("rs") || path.file_name().and_then(|v|v.to_str())==Some("spawn.rs") {continue;}
                let source=std::fs::read_to_string(&path).unwrap();
                let production=source.split("#[cfg(test)]").next().unwrap();
                assert!(!production.contains("Command::new(std::env::current_exe"),"{}",path.display());
                assert!(!production.contains("Command::new(executable)"),"{}",path.display());
            }
        }
        visit(&std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("src"));
    }
}
