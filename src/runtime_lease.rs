//! Trusted-parent authenticated runtime ownership. No retry, reacquisition or
//! destructor RPC. Expiry is conservative local monotonic time from before send.
use super::{enrollment::RuntimeGrant,fields};
use crate::error::{Context,Result};
use serde_json::{Value,json};
use std::time::Duration;

pub(crate) fn validate_policy(policy:&Value)->Result<()> {
    fields(policy,&["lease_ms","minimum_generation"])?;
    if !policy["lease_ms"].as_u64().is_some_and(|n|(1000..=60000).contains(&n))
        || !policy["minimum_generation"].is_u64() {bail!("invalid runtime lease policy");}
    Ok(())
}
// std::time::Instant has platform-dependent suspend behavior. Lease time must
// advance while the client sleeps; fail closed on unsupported platforms/errors.
fn now()->Result<Duration> {
    #[cfg(any(target_os="linux",target_os="macos"))]
    {
        #[cfg(target_os="linux")]
        let clock=libc::CLOCK_BOOTTIME;
        #[cfg(target_os="macos")]
        let clock=libc::CLOCK_MONOTONIC;
        let mut value=libc::timespec{tv_sec:0,tv_nsec:0};
        if unsafe{libc::clock_gettime(clock,&mut value)}!=0 {return Err(std::io::Error::last_os_error().into());}
        if value.tv_sec<0 || !(0..1_000_000_000).contains(&value.tv_nsec) {bail!("invalid runtime lease clock");}
        Ok(Duration::new(value.tv_sec as u64,value.tv_nsec as u32))
    }
    #[cfg(not(any(target_os="linux",target_os="macos")))]
    bail!("suspend-aware runtime lease clock unavailable")
}
fn interval(started:Duration,duration:Duration)->Result<()> {
    if now()?.checked_sub(started).context("runtime lease clock regressed")?>=duration {
        bail!("authenticated runtime lease expired; no reacquisition");
    }
    Ok(())
}
pub(super) struct Owner {generation:u64,token:String,duration:Duration,started:Duration}
impl Owner {
    pub(super) fn acquire(grant:&RuntimeGrant,policy:&Value,check:&dyn Fn()->Result<()>)->Result<Self> {
        validate_policy(policy)?;
        let duration=Duration::from_millis(policy["lease_ms"].as_u64().unwrap());
        let started=now()?;
        let result=grant.lease_request(&json!({"operation":"acquire","workspace_id":grant.workspace_id(),
            "lease_ms":policy["lease_ms"],"minimum_generation":policy["minimum_generation"],"profile_sha256":grant.profile_digest()?}),&||{check()?;interval(started,duration)})?;
        let owner=Self{generation:result["generation"].as_u64().context("runtime grant generation missing")?,
            token:result["token"].as_str().context("runtime grant token missing")?.to_owned(),duration,started};
        owner.live()?;Ok(owner)
    }
    pub(super) fn live(&self)->Result<()> {
        interval(self.started,self.duration)
    }
    pub(super) fn check(&mut self,grant:&RuntimeGrant,check:&dyn Fn()->Result<()>)->Result<()> {
        self.live()?;
        if now()?.checked_sub(self.started).context("runtime lease clock regressed")?<self.duration/2 {return Ok(());}
        let started=now()?;
        let result=grant.lease_request(&json!({"operation":"renew","workspace_id":grant.workspace_id(),
            "generation":self.generation,"token":self.token,"lease_ms":self.duration.as_millis() as u64,"profile_sha256":grant.profile_digest()?}),&||{check()?;self.live()})?;
        // Renewal cannot rescue an invocation whose old conservative bound ran out
        // while waiting. The returned grant may remain live remotely until expiry.
        self.live()?;
        if result["generation"]!=self.generation || result["token"]!=self.token {bail!("runtime renewal identity changed");}
        self.started=started;self.live()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn native_clock_is_available_and_expiry_or_regression_refuses() {
        let started=now().unwrap();
        interval(started,Duration::from_secs(60)).unwrap();
        assert!(interval(started,Duration::ZERO).is_err());
        assert!(interval(Duration::MAX,Duration::from_secs(60)).is_err());
    }
}
