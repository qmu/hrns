use serde_json::{Value, json};
use std::collections::VecDeque;

const ITEMS: usize = 512;
const BYTES: usize = 256 * 1024;
// Leave room for status and headers on a nonblocking HTTP response.
const PAGE_BYTES: usize = 48 * 1024;

#[derive(Default)]
pub(crate) struct Live {
    items: VecDeque<(u64, usize, Value)>,
    bytes: usize,
    next: u64,
}

impl Live {
    pub fn push(&mut self, session: &str, kind: &str, data: Value) -> u64 {
        self.next += 1;
        let item = json!({"seq":self.next,"session":session,"kind":kind,"data":data});
        let size = item.to_string().len() + 1;
        if size <= PAGE_BYTES {
            self.items.push_back((self.next, size, item));
            self.bytes += size;
            while self.bytes > BYTES || self.items.len() > ITEMS {
                if let Some((_, size, _)) = self.items.pop_front() {
                    self.bytes -= size;
                }
            }
        }
        self.next
    }

    pub fn page(&self, after: u64, status: &Value) -> Value {
        let mut bytes = 0;
        let mut items = Vec::new();
        let mut next = self.next;
        for (seq, size, item) in self.items.iter().filter(|(seq, _, _)| *seq > after) {
            bytes += size;
            if bytes > PAGE_BYTES {
                next = seq - 1;
                break;
            }
            items.push(item);
        }
        json!({"items":items,"next":next,"status":status})
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ring_evicts_oldest_under_both_limits() {
        let mut live = Live::default();
        for _ in 0..600 {
            live.push("s", "preview", json!("a"));
        }
        assert_eq!(live.items.len(), ITEMS);
        assert_eq!(live.items.front().unwrap().0, 89);
        let chunk = json!("日".repeat(2000));
        for _ in 0..100 {
            live.push("s", "preview", chunk.clone());
        }
        assert!(live.bytes <= BYTES);
        assert!(live.items.len() < ITEMS);
        assert_eq!(live.page(699, &Value::Null)["items"][0]["seq"], 700);
        let first = live.page(0, &Value::Null);
        let remaining = live.page(first["next"].as_u64().unwrap(), &Value::Null);
        assert!(first["next"].as_u64().unwrap() < 700);
        assert_eq!(
            remaining["items"][0]["seq"],
            first["next"].as_u64().unwrap() + 1
        );
    }
}
