//! Fan-out and fan-in: `hrns fan` on the parent, `hrns fan-node` on each machine. See docs/native-fan.md.
#[cfg(feature = "full")]
mod child_io;
mod net;
pub mod node;
#[cfg(feature = "full")]
pub mod parent;
#[cfg(feature = "full")]
pub mod tool;

#[cfg(feature = "full")]
pub(crate) mod scoped_broker;

#[cfg(feature = "full")]
mod broker_options;
