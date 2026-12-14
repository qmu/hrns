use super::{Binding, Origin, START_TIMEOUT, Scope, Server, start_for_model, verify_scope_origin};
use crate::error::Result;
use std::collections::BTreeMap;
use std::sync::{Condvar, Mutex};
use std::time::{Duration, Instant};

const MAX_LIVE: usize = 16;
pub(super) const MAX_STARTING: usize = 4;
// A runtime remembers resolved bindings even after eviction. Bound that history
// across configuration edits as well as the number of live connections.
const MAX_REMEMBERED_ORIGINS: usize = 64;

pub(crate) struct McpConnectionManager {
    state: Mutex<State>,
    changed: Condvar,
    max_live: usize,
    #[cfg(test)]
    waiting: Mutex<Option<std::sync::mpsc::Sender<()>>>,
}

#[derive(Default)]
struct State {
    slots: BTreeMap<String, Slot>,
    origins: BTreeMap<String, Origin>,
}

impl State {
    fn remember(&mut self, origins: &[Origin]) -> Result<()> {
        if origins.iter().any(|origin| {
            self.origins
                .get(&origin.server_id)
                .is_some_and(|previous| previous != origin)
        }) {
            bail!("MCP connection binding changed before sending");
        }
        let additional = origins
            .iter()
            .filter(|origin| !self.origins.contains_key(&origin.server_id))
            .count();
        if self.origins.len() + additional > MAX_REMEMBERED_ORIGINS {
            bail!("MCP runtime origin limit exhausted");
        }
        self.origins.extend(
            origins
                .iter()
                .map(|origin| (origin.server_id.clone(), origin.clone())),
        );
        Ok(())
    }
}

enum Slot {
    Starting,
    Active,
    Idle(Box<Server>, Instant),
    Closing,
}

impl Default for McpConnectionManager {
    fn default() -> Self {
        Self {
            state: Mutex::default(),
            changed: Condvar::new(),
            #[cfg(test)]
            waiting: Mutex::default(),
            max_live: if crate::config::machine_memory_bytes()
                .is_some_and(|bytes| bytes <= 1024 * 1024 * 1024)
            {
                4
            } else {
                MAX_LIVE
            },
        }
    }
}

impl McpConnectionManager {
    pub(super) fn remember(&self, origins: &[Origin]) -> Result<()> {
        self.state.lock().unwrap().remember(origins)
    }

    pub(super) fn with<T>(
        &self,
        scope: &Scope,
        name: &str,
        expected: Option<&Origin>,
        model: bool,
        operation: impl FnOnce(&mut Server) -> Result<T>,
    ) -> Result<T> {
        let binding = self.resolve_binding(scope, name, expected, model)?;
        self.with_binding(scope, binding, model, operation)
    }

    pub(super) fn resolve_binding(
        &self,
        scope: &Scope,
        name: &str,
        expected: Option<&Origin>,
        model: bool,
    ) -> Result<Binding> {
        let pinned = self.state.lock().unwrap().origins.get(name).cloned();
        // An already selected origin includes its credential snapshot.
        let binding = Binding::current_in(&scope.root, name, expected.is_none() && pinned.is_none(),
            scope.approval.as_ref(), scope.approval_prompt && expected.is_none() && pinned.is_none())
            .map_err(|error| {
            if model && !crate::approvals::is_unavailable(error.as_ref()) {
                err!("MCP connection unavailable")
            } else {
                error
            }
        })?;
        if [expected, pinned.as_ref()]
            .into_iter()
            .flatten()
            .any(|origin| *origin != binding.origin)
        {
            bail!("MCP connection binding changed before sending");
        }
        Ok(binding)
    }

    pub(super) fn with_binding<T>(
        &self,
        scope: &Scope,
        binding: Binding,
        model: bool,
        operation: impl FnOnce(&mut Server) -> Result<T>,
    ) -> Result<T> {
        let origin = binding.origin.clone();
        let mut checkout = self.checkout(&origin, START_TIMEOUT, || {
            if model {
                start_for_model(scope, binding)
            } else {
                Server::start(scope, binding)
            }
        })?;
        verify_scope_origin(scope, &origin)?;
        operation(checkout.server.as_deref_mut().unwrap())
    }

    fn checkout(
        &self,
        origin: &Origin,
        timeout: Duration,
        start: impl FnOnce() -> Result<Server>,
    ) -> Result<Checkout<'_>> {
        let name = &origin.server_id;
        let deadline = Instant::now() + timeout;
        let mut state = self.state.lock().unwrap();
        loop {
            state.remember(std::slice::from_ref(origin))?;
            let slots = &mut state.slots;
            let idle = match slots.get(name) {
                Some(Slot::Idle(server, _)) if server.origin == *origin && server.usable() => {
                    let Some(Slot::Idle(server, _)) = slots.insert(name.clone(), Slot::Active)
                    else {
                        unreachable!()
                    };
                    return Ok(Checkout {
                        manager: self,
                        name: name.clone(),
                        server: Some(server),
                    });
                }
                Some(Slot::Idle(..)) => Some(name.clone()),
                Some(_) => None,
                None => {
                    let starting = slots
                        .values()
                        .filter(|slot| matches!(slot, Slot::Starting))
                        .count();
                    if starting < MAX_STARTING && slots.len() < self.max_live {
                        slots.insert(name.clone(), Slot::Starting);
                        drop(state);
                        let mut checkout = Checkout {
                            manager: self,
                            name: name.clone(),
                            server: None,
                        };
                        checkout.server = Some(Box::new(start()?));
                        self.state
                            .lock()
                            .unwrap()
                            .slots
                            .insert(name.clone(), Slot::Active);
                        self.changed.notify_all();
                        return Ok(checkout);
                    }
                    if starting < MAX_STARTING {
                        slots
                            .iter()
                            .filter_map(|(key, slot)| {
                                if let Slot::Idle(_, used) = slot {
                                    Some((used, key))
                                } else {
                                    None
                                }
                            })
                            .min()
                            .map(|(_, key)| key.clone())
                    } else {
                        None
                    }
                }
            };
            if let Some(idle) = idle {
                let Some(Slot::Idle(server, _)) = slots.insert(idle.clone(), Slot::Closing) else {
                    unreachable!()
                };
                drop(state);
                self.close(&idle, server);
                state = self.state.lock().unwrap();
                continue;
            }
            let left = deadline.saturating_duration_since(Instant::now());
            if left.is_zero() {
                bail!("MCP connection slots exhausted");
            }
            #[cfg(test)]
            if let Some(waiting) = self.waiting.lock().unwrap().as_ref() {
                let _ = waiting.send(());
            }
            state = self.changed.wait_timeout(state, left).unwrap().0;
        }
    }

    fn close(&self, name: &str, server: Box<Server>) {
        drop(server);
        self.state.lock().unwrap().slots.remove(name);
        self.changed.notify_all();
    }
}

struct Checkout<'a> {
    manager: &'a McpConnectionManager,
    name: String,
    server: Option<Box<Server>>,
}

impl Drop for Checkout<'_> {
    fn drop(&mut self) {
        let mut state = self.manager.state.lock().unwrap();
        let slots = &mut state.slots;
        match self.server.take() {
            Some(server) if !server.usable() => {
                slots.insert(self.name.clone(), Slot::Closing);
                drop(state);
                self.manager.close(&self.name, server);
            }
            Some(server) => {
                slots.insert(self.name.clone(), Slot::Idle(server, Instant::now()));
                self.manager.changed.notify_all();
            }
            None => {
                slots.remove(&self.name);
                self.manager.changed.notify_all();
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::mcp_client::Link;
    use serde_json::{Value, json};

    fn fake(scope: &Scope, origin: &Origin, link: Link) -> Server {
        Server {
            name: origin.server_id.clone(),
            origin: origin.clone(),
            scope: scope.clone(),
            link,
            next: 1,
            broken: false,
            timeout: START_TIMEOUT,
            offers: Value::Null,
        }
    }

    #[test]
    fn mcp_connection_lru_reopens_and_checks_digest() {
        let directory = super::super::tests::Scratch::new();
        let scope = Scope::catalogue(&directory.0).unwrap();
        let spec = json!({"type":"http","url":"http://127.0.0.1:1/mcp"});
        let file = scope.root.join(".test-user-mcp.json");
        std::fs::write(
            &file,
            json!({"mcpServers":{"a":spec,"b":spec,"c":spec}}).to_string(),
        )
        .unwrap();
        let manager = McpConnectionManager {
            max_live: 2,
            ..Default::default()
        };
        let mut opened = Vec::new();
        for name in ["a", "b", "a", "c", "a", "b"] {
            let binding = Binding::current(&scope.root, name, false).unwrap();
            let checkout = manager
                .checkout(&binding.origin, START_TIMEOUT, || {
                    opened.push(name);
                    Ok(fake(&scope, &binding.origin, Server::http(&spec)?))
                })
                .unwrap();
            assert_eq!(checkout.server.as_ref().unwrap().origin, binding.origin);
        }
        assert_eq!(opened, ["a", "b", "c", "b"]);
        for name in ["a", "c"] {
            let binding = Binding::current(&scope.root, name, false).unwrap();
            drop(
                manager
                    .checkout(&binding.origin, START_TIMEOUT, || {
                        Ok(fake(&scope, &binding.origin, Server::http(&spec)?))
                    })
                    .unwrap(),
            );
        }
        assert!(!manager.state.lock().unwrap().slots.contains_key("b"));
        std::fs::write(
            &file,
            json!({"mcpServers":{"b":{
                "type":"http","url":"http://127.0.0.1:2/mcp"
            }}})
            .to_string(),
        )
        .unwrap();
        let changed = Binding::current(&scope.root, "b", false).unwrap();
        let mut started = false;
        let result = manager.checkout(&changed.origin, START_TIMEOUT, || {
            started = true;
            Ok(fake(&scope, &changed.origin, Server::http(&changed.spec)?))
        });
        assert!(matches!(result, Err(error) if error.to_string().contains("binding changed")));
        assert!(!started);
    }

    #[test]
    fn mcp_connection_starting_limit_returns_failed_start_permit() {
        let manager = McpConnectionManager {
            max_live: MAX_LIVE,
            ..Default::default()
        };
        let directory = super::super::tests::Scratch::new();
        let scope = Scope::catalogue(&directory.0).unwrap();
        let spec = json!({"type":"http","url":"http://127.0.0.1:1/mcp"});
        let extra = Origin::bind("extra", &json!([])).unwrap();
        let (entered, starts) = std::sync::mpsc::channel();
        std::thread::scope(|threads| {
            let mut pending = Vec::new();
            for i in 0..MAX_STARTING {
                let (release, proceed) = std::sync::mpsc::channel();
                let (entered, manager) = (entered.clone(), &manager);
                let handle = threads.spawn(move || {
                    let origin = Origin::bind(&format!("s{i}"), &json!([])).unwrap();
                    manager
                        .checkout(&origin, START_TIMEOUT, || {
                            entered.send(()).unwrap();
                            proceed.recv_timeout(Duration::from_secs(3)).unwrap();
                            bail!("fixture startup failed");
                        })
                        .map(|_| ())
                        .unwrap_err()
                });
                pending.push((release, handle));
            }
            for _ in 0..MAX_STARTING {
                starts.recv_timeout(Duration::from_secs(2)).unwrap();
            }
            let blocked = manager.checkout(&extra, Duration::ZERO, || panic!("fifth start"));
            assert!(matches!(blocked, Err(error) if error.to_string().contains("slots exhausted")));
            let (release, handle) = pending.pop().unwrap();
            release.send(()).unwrap();
            assert!(
                handle
                    .join()
                    .unwrap()
                    .to_string()
                    .contains("fixture startup failed")
            );
            drop(
                manager
                    .checkout(&extra, START_TIMEOUT, || {
                        Ok(fake(&scope, &extra, Server::http(&spec)?))
                    })
                    .unwrap(),
            );
            for (release, handle) in pending {
                release.send(()).unwrap();
                assert!(
                    handle
                        .join()
                        .unwrap()
                        .to_string()
                        .contains("fixture startup failed")
                );
            }
        });
    }

    #[test]
    fn mcp_connection_active_limit_wakes_waiter_after_release() {
        let directory = super::super::tests::Scratch::new();
        let scope = Scope::catalogue(&directory.0).unwrap();
        let manager = McpConnectionManager {
            max_live: 1,
            ..Default::default()
        };
        let spec = json!({"type":"http","url":"http://127.0.0.1:1/mcp"});
        let a = Origin::bind("a", &json!([])).unwrap();
        let b = Origin::bind("b", &json!([])).unwrap();
        let active = manager
            .checkout(&a, START_TIMEOUT, || {
                Ok(fake(&scope, &a, Server::http(&spec)?))
            })
            .unwrap();
        let blocked = manager.checkout(&b, Duration::from_millis(10), || {
            panic!("active slot reused")
        });
        assert!(matches!(blocked, Err(error) if error.to_string().contains("slots exhausted")));
        let (waiting, waits) = std::sync::mpsc::channel();
        *manager.waiting.lock().unwrap() = Some(waiting);
        std::thread::scope(|threads| {
            let opened = threads.spawn(|| {
                manager
                    .checkout(&b, Duration::from_secs(2), || {
                        Ok(fake(&scope, &b, Server::http(&spec)?))
                    })
                    .map(|_| ())
            });
            waits.recv_timeout(Duration::from_secs(1)).unwrap();
            drop(active);
            opened.join().unwrap().unwrap();
        });
    }

    #[test]
    fn mcp_connection_http_closing_holds_slot_until_delete_response() {
        use super::super::tests::{FIXTURE_URL, http_fixture, http_wire};
        use std::io::Write;

        let directory = super::super::tests::Scratch::new();
        let scope = Scope::catalogue(&directory.0).unwrap();
        let manager = McpConnectionManager {
            max_live: 1,
            ..Default::default()
        };
        let spec = json!({"type":"http","url":FIXTURE_URL});
        std::fs::write(
            scope.root.join(".test-user-mcp.json"),
            json!({"mcpServers":{"a":spec}}).to_string(),
        )
        .unwrap();
        let a = Binding::current(&scope.root, "a", false).unwrap().origin;
        let b = Origin::bind("b", &json!([])).unwrap();
        let c = Origin::bind("c", &json!([])).unwrap();
        let mut link = Server::http(&spec).unwrap();
        let Link::Http { session, .. } = &mut link else {
            unreachable!()
        };
        *session = Some("fixture".into());
        drop(
            manager
                .checkout(&a, START_TIMEOUT, || Ok(fake(&scope, &a, link)))
                .unwrap(),
        );

        let (peer, request) = std::sync::mpsc::channel();
        std::thread::scope(|threads| {
            let eviction = threads.spawn(|| {
                peer.send(http_wire(None)).unwrap();
                manager
                    .checkout(&b, START_TIMEOUT, || {
                        Ok(fake(&scope, &b, Server::http(&spec)?))
                    })
                    .map(|_| ())
            });
            let (mut socket, request) =
                http_fixture(request.recv_timeout(Duration::from_secs(1)).unwrap());
            assert!(request.starts_with("DELETE "));
            assert!(matches!(
                manager.state.lock().unwrap().slots.get("a"),
                Some(Slot::Closing)
            ));
            let blocked = manager.checkout(&c, Duration::ZERO, || panic!("closing slot reused"));
            assert!(matches!(blocked, Err(error) if error.to_string().contains("slots exhausted")));
            socket
                .write_all(b"HTTP/1.1 204 No Content\r\nConnection: close\r\n\r\n")
                .unwrap();
            eviction.join().unwrap().unwrap();
        });
        drop(
            manager
                .checkout(&c, START_TIMEOUT, || {
                    Ok(fake(&scope, &c, Server::http(&spec)?))
                })
                .unwrap(),
        );
    }

    #[test]
    fn mcp_connection_closing_stdio_slot_stays_occupied_until_reaped() {
        let directory = super::super::tests::Scratch::new();
        let scope = Scope::catalogue(&directory.0).unwrap();
        let script = "import os,signal,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print(os.getpid(), flush=True); time.sleep(30)";
        let spec = json!({"command":"python3","args":["-c",script]});
        std::fs::write(
            scope.root.join(".test-user-mcp.json"),
            json!({"mcpServers":{"a":spec}}).to_string(),
        )
        .unwrap();
        let a = Binding::current(&scope.root, "a", false).unwrap();
        let b = Origin::bind("b", &json!([])).unwrap();
        let c = Origin::bind("c", &json!([])).unwrap();
        let manager = McpConnectionManager {
            max_live: 1,
            ..Default::default()
        };
        let first = manager
            .checkout(&a.origin, START_TIMEOUT, || {
                Ok(fake(&scope, &a.origin, Server::stdio(&a.spec, &a.env, None)?))
            })
            .unwrap();
        let Link::Stdio { lines, .. } = &first.server.as_ref().unwrap().link else {
            unreachable!()
        };
        let pid = loop {
            let next = lines.recv_timeout(Duration::from_secs(3)).unwrap().unwrap();
            if let crate::mcp_client::Incoming::Frame(next) = next
                && let Ok(pid) = std::str::from_utf8(&next.bytes)
                .unwrap()
                .trim()
                .parse::<i32>()
            {
                break pid;
            }
        };
        drop(first);
        let http = json!({"type":"http","url":"http://127.0.0.1:1/mcp"});
        std::thread::scope(|threads| {
            let opened = threads.spawn(|| {
                manager
                    .checkout(&b, START_TIMEOUT, || {
                        assert_eq!(
                            unsafe { libc::kill(pid, 0) },
                            -1,
                            "the stdio leader was still present"
                        );
                        Ok(fake(&scope, &b, Server::http(&http)?))
                    })
                    .is_ok()
            });
            let deadline = Instant::now() + Duration::from_secs(1);
            loop {
                if matches!(
                    manager.state.lock().unwrap().slots.get("a"),
                    Some(Slot::Closing)
                ) {
                    break;
                }
                assert!(
                    Instant::now() < deadline,
                    "stdio slot did not enter Closing"
                );
                std::thread::sleep(Duration::from_millis(1));
            }
            let blocked = manager.checkout(&c, Duration::from_millis(10), || {
                panic!("a closing slot must stay occupied")
            });
            assert!(matches!(blocked, Err(error) if error.to_string().contains("slots exhausted")));
            assert!(opened.join().unwrap());
        });
    }
}
