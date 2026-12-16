//! Bound silence during streamed response bodies without a short whole-call deadline.
use std::time::Duration;
use ureq::{Agent, Error, config::Config, unversioned::{
    resolver::DefaultResolver,
    transport::{Buffers, ConnectionDetails, Connector, DefaultConnector, NextTimeout, Transport,
        time::Duration as WireDuration},
}};

// Each synchronous HTTP exchange stays on its broker worker thread. Stamp
// the first incoming HTTP bytes, independently of header or SSE parsing.
thread_local! {
    static FIRST: std::cell::Cell<Option<std::time::Instant>> = const { std::cell::Cell::new(None) };
}
pub(crate) fn first_byte(start: std::time::Instant) -> Option<u64> {
    FIRST.get()?.checked_duration_since(start).map(|d| d.as_millis() as u64)
}

#[derive(Debug)]
struct IdleConnector { inner: DefaultConnector, silence: WireDuration }

impl Connector for IdleConnector {
    type Out = Box<dyn Transport>;

    fn connect(&self, details: &ConnectionDetails, chained: Option<()>) -> Result<Option<Self::Out>, Error> {
        self.inner.connect(details, chained).map(|transport| transport.map(|inner|
            Box::new(IdleTransport { inner, silence: self.silence }) as Box<dyn Transport>))
    }
}

#[derive(Debug)]
struct IdleTransport { inner: Box<dyn Transport>, silence: WireDuration }

impl Transport for IdleTransport {
    fn buffers(&mut self) -> &mut dyn Buffers { self.inner.buffers() }
    fn transmit_output(&mut self, amount: usize, timeout: NextTimeout) -> Result<(), Error> {
        FIRST.set(None);
        self.inner.transmit_output(amount, timeout)
    }
    fn await_input(&mut self, mut timeout: NextTimeout) -> Result<bool, Error> {
        // The other receive phases already have their own limit. For the body,
        // ureq supplies the remaining whole-call time; clamp each socket read.
        timeout.after = timeout.after.min(self.silence);
        let received = self.inner.maybe_await_input(timeout)?;
        if received && FIRST.get().is_none() { FIRST.set(Some(std::time::Instant::now())); }
        Ok(received)
    }
    fn is_open(&mut self) -> bool { self.inner.is_open() }
    fn is_tls(&self) -> bool { self.inner.is_tls() }
}

pub(super) fn agent(timeout: u64) -> Agent {
    agent_with_total(timeout, 1800)
}

pub(super) fn agent_with_total(timeout: u64, total_timeout: u64) -> Agent {
    let phase = Duration::from_secs(timeout);
    let config = Config::builder()
        .proxy(None)
        .max_redirects(0)
        .http_status_as_error(false)
        .timeout_connect(Some(phase))
        .timeout_send_request(Some(phase))
        .timeout_send_body(Some(phase))
        .timeout_recv_response(Some(phase))
        // A continuously flowing response may last longer than the silence limit.
        .timeout_global(Some(Duration::from_secs(total_timeout)))
        .build();
    metered(config, timeout)
}

// Preserve the caller's HTTP policy, including proxy, redirect and total limits.
pub(crate) fn metered(config: Config, timeout: u64) -> Agent {
    Agent::with_parts(config, IdleConnector {inner: DefaultConnector::default(),
        silence: WireDuration::from_secs(timeout)}, DefaultResolver::default())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::{Read, Write};
    use std::net::{TcpListener, TcpStream};

    fn exchange(socket: &mut TcpStream) {
        socket.set_read_timeout(Some(Duration::from_secs(3))).unwrap();
        let mut header = Vec::new();
        while !header.ends_with(b"\r\n\r\n") {
            let mut byte = [0];
            socket.read_exact(&mut byte).unwrap();
            header.push(byte[0]);
            assert!(header.len() < 8192);
        }
        let length: usize = std::str::from_utf8(&header).unwrap().lines()
            .find_map(|line| line.to_ascii_lowercase().strip_prefix("content-length: ")
                .and_then(|value| value.trim().parse().ok()))
            .unwrap();
        let mut body = vec![0; length];
        socket.read_exact(&mut body).unwrap();
        assert_eq!(body, b"x");
        socket.write_all(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: keep-alive\r\n\r\nok").unwrap();
    }

    #[test]
    fn cloned_agents_reuse_live_connection_and_reconnect_after_idle_close() {
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let url = format!("http://{}/reuse", listener.local_addr().unwrap());
        let (closed_tx, closed_rx) = std::sync::mpsc::channel();
        let peer = std::thread::spawn(move || {
            let (mut first, _) = listener.accept().unwrap();
            exchange(&mut first);
            exchange(&mut first);
            drop(first);
            closed_tx.send(()).unwrap();
            let (mut second, _) = listener.accept().unwrap();
            exchange(&mut second);
        });
        let agent = agent(3);
        for round in 0..3 {
            // The third request is the one after the idle close. Send it only once the close
            // has happened and had time to arrive; otherwise a busy CI runner can race it.
            if round == 2 {
                closed_rx.recv().unwrap();
                std::thread::sleep(std::time::Duration::from_millis(100));
            }
            let mut response = agent.clone().post(&url).send("x").unwrap();
            let mut body = String::new();
            response.body_mut().as_reader().read_to_string(&mut body).unwrap();
            assert_eq!(body, "ok");
        }
        peer.join().unwrap();
    }

    #[test]
    fn total_limit_stops_a_continuously_flowing_body() {
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let url = format!("http://{}/flow", listener.local_addr().unwrap());
        let peer = std::thread::spawn(move || {
            let (mut socket, _) = listener.accept().unwrap();
            socket.set_read_timeout(Some(Duration::from_secs(3))).unwrap();
            let mut header = Vec::new();
            while !header.ends_with(b"\r\n\r\n") {
                let mut byte = [0];
                socket.read_exact(&mut byte).unwrap();
                header.push(byte[0]);
            }
            socket.write_all(b"HTTP/1.1 200 OK\r\nContent-Length: 6\r\n\r\na").unwrap();
            for _ in 0..5 {
                std::thread::sleep(Duration::from_millis(350));
                if socket.write_all(b"a").is_err() { break; }
            }
        });
        let transport = agent_with_total(2, 1);
        let mut response = transport.get(&url).call().unwrap();
        let mut body = Vec::new();
        assert!(response.body_mut().as_reader().read_to_end(&mut body).is_err());
        assert!(!body.is_empty(), "the body must flow before the total limit");
        peer.join().unwrap();
    }
}
