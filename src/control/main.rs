#[macro_use]
#[path = "../error.rs"]
mod error;
#[cfg(feature = "full")]
#[path = "../decision.rs"]
mod decision;
#[cfg(feature = "full")]
#[path = "../token_usage.rs"]
mod token_usage;
#[path = "../json_bounds.rs"]
mod json_bounds;
#[path = "../prompt_cache.rs"]
mod prompt_cache;
#[path = "../effort.rs"]
mod effort;
#[path = "mod.rs"]
mod controller;

fn main() {
    if controller::entry(std::env::args().skip(1)).is_err() {
        eprintln!(
            "hrns-control: operation failed; check command, private state and concurrent use"
        );
        std::process::exit(1);
    }
}
