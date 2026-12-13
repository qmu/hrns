use std::collections::BTreeMap;

const LIMIT: i64 = 1_000_000_000;

type Outcome<T = ()> = Result<T, &'static str>;

#[derive(Default)]
struct Interpreter {
    stack: Vec<i64>,
    saved: BTreeMap<String, i64>,
    output: String,
}

pub fn run(input: &str) -> String {
    let mut machine = Interpreter::default();
    for (index, raw) in input.split('\n').enumerate() {
        let line = raw.trim_ascii();
        if line.is_empty() || line.starts_with('#') {
            continue;
        }
        if let Err(code) = machine.execute(line) {
            machine
                .output
                .push_str(&format!("ERR {} {code}\n", index + 1));
        }
    }
    machine
        .output
        .push_str(&format!("STACK {:?}\n", machine.stack));
    machine.output
}

fn bounded(value: i64) -> Outcome<i64> {
    if (-LIMIT..=LIMIT).contains(&value) {
        Ok(value)
    } else {
        Err("RANGE")
    }
}

fn integer(word: &str) -> Outcome<i64> {
    let digits = word.strip_prefix('-').unwrap_or(word);
    if digits.is_empty() || !digits.bytes().all(|byte| byte.is_ascii_digit()) {
        return Err("ARG");
    }
    bounded(word.parse().map_err(|_| "RANGE")?)
}

fn name(word: &str) -> Outcome<&str> {
    let mut bytes = word.bytes();
    if word.len() <= 16
        && bytes.next().is_some_and(|byte| byte.is_ascii_lowercase())
        && bytes.all(|byte| byte.is_ascii_lowercase() || byte.is_ascii_digit())
    {
        Ok(word)
    } else {
        Err("ARG")
    }
}

fn unescape(payload: &str) -> Outcome<String> {
    let mut decoded = String::new();
    let mut chars = payload.chars();
    while let Some(ch) = chars.next() {
        decoded.push(if ch == '\\' {
            match chars.next() {
                Some('n') => '\n',
                Some('t') => '\t',
                Some('\\') => '\\',
                _ => return Err("ARG"),
            }
        } else {
            ch
        });
    }
    Ok(decoded)
}

impl Interpreter {
    fn require(&self, count: usize) -> Outcome {
        if self.stack.len() < count {
            Err("EMPTY")
        } else {
            Ok(())
        }
    }

    fn execute(&mut self, line: &str) -> Outcome {
        let (op, rest) = line
            .split_once(|ch: char| ch.is_ascii_whitespace())
            .unwrap_or((line, ""));
        if op == "SAY" {
            let payload = rest.trim_start_matches(|ch: char| ch.is_ascii_whitespace());
            let decoded = unescape(payload)?;
            self.output.push_str(&format!("SAY {decoded}\n"));
            return Ok(());
        }

        let args: Vec<_> = rest.split_ascii_whitespace().collect();
        let arity = match op {
            "PUSH" | "SAVE" | "LOAD" | "FORGET" | "HAS" | "COUNT" | "ROLL" => 1,
            "CLAMP" => 2,
            "DUP" | "SWAP" | "DROP" | "ADD" | "SUB" | "MUL" | "DIV" | "REM" | "NEG" | "ABS"
            | "MIN" | "MAX" | "OVER" | "ROT" | "DEPTH" | "CLEAR" | "TOTAL" => 0,
            _ => return Err("OP"),
        };
        if args.len() != arity {
            return Err("ARG");
        }

        match op {
            "PUSH" => self.stack.push(integer(args[0])?),
            "DUP" | "OVER" => {
                let depth = if op == "DUP" { 1 } else { 2 };
                self.require(depth)?;
                self.stack.push(self.stack[self.stack.len() - depth]);
            }
            "DROP" => {
                self.require(1)?;
                self.stack.pop();
            }
            "SWAP" | "ROT" => {
                let count = if op == "SWAP" { 2 } else { 3 };
                self.require(count)?;
                let start = self.stack.len() - count;
                self.stack[start..].rotate_left(1);
            }
            "ADD" | "SUB" | "MUL" | "DIV" | "REM" | "MIN" | "MAX" => self.binary(op)?,
            "NEG" | "ABS" => {
                let value = self.stack.last_mut().ok_or("EMPTY")?;
                *value = if op == "NEG" { -*value } else { value.abs() };
            }
            "DEPTH" => self.stack.push(bounded(self.stack.len() as i64)?),
            "CLEAR" => self.stack.clear(),
            "SAVE" => {
                let key = name(args[0])?;
                let value = self.stack.pop().ok_or("EMPTY")?;
                self.saved.insert(key.to_owned(), value);
            }
            "LOAD" => self
                .stack
                .push(*self.saved.get(name(args[0])?).ok_or("MISSING")?),
            "FORGET" => {
                self.saved.remove(name(args[0])?).ok_or("MISSING")?;
            }
            "HAS" => self
                .stack
                .push(i64::from(self.saved.contains_key(name(args[0])?))),
            "TOTAL" => {
                let total: i128 = self.stack.iter().map(|&value| i128::from(value)).sum();
                if total.abs() > i128::from(LIMIT) {
                    return Err("RANGE");
                }
                self.stack.push(total as i64);
            }
            "COUNT" => {
                let target = integer(args[0])?;
                let count = self.stack.iter().filter(|&&value| value == target).count();
                self.stack.push(bounded(count as i64)?);
            }
            "CLAMP" => {
                let low = integer(args[0])?;
                let high = integer(args[1])?;
                if low > high {
                    return Err("ARG");
                }
                let value = self.stack.last_mut().ok_or("EMPTY")?;
                *value = (*value).clamp(low, high);
            }
            "ROLL" => {
                let index = integer(args[0])?;
                let depth = usize::try_from(index).map_err(|_| "ARG")? + 1;
                self.require(depth)?;
                let start = self.stack.len() - depth;
                self.stack[start..].rotate_left(1);
            }
            _ => unreachable!(),
        }
        Ok(())
    }

    fn binary(&mut self, op: &str) -> Outcome {
        self.require(2)?;
        let left = self.stack.len() - 2;
        let (a, b) = (self.stack[left], self.stack[left + 1]);
        let value = match op {
            "ADD" => a + b,
            "SUB" => a - b,
            "MUL" => a * b,
            "MIN" => a.min(b),
            "MAX" => a.max(b),
            "DIV" | "REM" if b == 0 => return Err("ZERO"),
            "DIV" => {
                let quotient = a / b;
                let remainder = a % b;
                quotient - i64::from(remainder != 0 && (a < 0) != (b < 0))
            }
            "REM" => a % b,
            _ => unreachable!(),
        };
        self.stack[left] = bounded(value)?;
        self.stack.pop();
        Ok(())
    }
}
