use std::collections::HashMap;

#[derive(Clone, PartialEq)]
enum T { N(i64), Id(String), Op(char) }

fn tokens(line: &str) -> Option<Vec<T>> {
    let b = line.as_bytes();
    let (mut i, mut out) = (0, Vec::new());
    while i < b.len() {
        let c = b[i];
        if c == b' ' { i += 1; }
        else if c.is_ascii_digit() {
            let s = i; while i < b.len() && b[i].is_ascii_digit() { i += 1; }
            let t = &line[s..i];
            if t.len() > 1 && t.starts_with('0') { return None; }
            out.push(T::N(t.parse().ok()?));
        } else if c.is_ascii_lowercase() {
            let s = i;
            while i < b.len() && (b[i].is_ascii_lowercase() || b[i].is_ascii_digit() || b[i] == b'_') { i += 1; }
            out.push(T::Id(line[s..i].to_owned()));
        } else if b"+-*/%^()=".contains(&c) { out.push(T::Op(c as char)); i += 1; }
        else { return None; }
    }
    Some(out)
}

struct P<'a> { t: &'a [T], i: usize, env: &'a HashMap<String, i64> }

impl P<'_> {
    fn op(&self) -> Option<char> { match self.t.get(self.i) { Some(T::Op(c)) => Some(*c), _ => None } }
    fn add(&mut self) -> Option<i64> {
        let mut v = self.mul()?;
        while let Some(c @ ('+' | '-')) = self.op() {
            self.i += 1; let r = self.mul()?;
            v = if c == '+' { v.checked_add(r)? } else { v.checked_sub(r)? };
        }
        Some(v)
    }
    fn mul(&mut self) -> Option<i64> {
        let mut v = self.unary()?;
        while let Some(c @ ('*' | '/' | '%')) = self.op() {
            self.i += 1; let r = self.unary()?;
            v = match c { '*' => v.checked_mul(r)?, '/' => v.checked_div(r)?, _ => v.checked_rem(r)? };
        }
        Some(v)
    }
    fn unary(&mut self) -> Option<i64> {
        if self.op() == Some('-') { self.i += 1; return self.unary()?.checked_neg(); }
        self.power()
    }
    fn power(&mut self) -> Option<i64> {
        let base = self.atom()?;
        if self.op() != Some('^') { return Some(base); }
        self.i += 1;
        let exp = self.unary()?;
        if exp < 0 { return None; }
        let mut acc: i64 = 1;
        for _ in 0..exp.min(64) { acc = acc.checked_mul(base)?; }
        if exp > 64 && base == -1 && exp % 2 == 1 { acc = -1; }
        if exp > 64 && base.unsigned_abs() >= 2 { return None; }
        Some(acc)
    }
    fn atom(&mut self) -> Option<i64> {
        let t = self.t.get(self.i)?.clone();
        self.i += 1;
        match t {
            T::N(n) => Some(n),
            T::Id(name) => self.env.get(&name).copied(),
            T::Op('(') => { let v = self.add()?; if self.op() != Some(')') { return None; } self.i += 1; Some(v) }
            _ => None,
        }
    }
}

fn line(text: &str, env: &mut HashMap<String, i64>) -> Option<i64> {
    let t = tokens(text)?;
    let (target, body) = match (t.first(), t.get(1)) {
        (Some(T::Id(n)), Some(T::Op('='))) => (Some(n.clone()), &t[2..]),
        _ => (None, &t[..]),
    };
    if body.contains(&T::Op('=')) { return None; }
    let mut p = P { t: body, i: 0, env };
    let v = p.add()?;
    if p.i != body.len() { return None; }
    if let Some(n) = target { env.insert(n, v); }
    Some(v)
}

pub fn run(input: &str) -> String {
    if input.is_empty() { return String::new(); }
    let mut env = HashMap::new();
    input.strip_suffix('\n').unwrap_or(input).split('\n')
        .map(|l| line(l, &mut env).map_or("ERR".to_owned(), |v| v.to_string()))
        .collect::<Vec<_>>().join("\n")
}
