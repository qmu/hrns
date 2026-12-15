//! A small Thompson NFA. Matching keeps at most one thread per instruction
//! and never explores the same instruction twice at one input position.
use crate::error::Result;

const MAX_STATES: usize = 128;

enum Atom {
    Any,
    Literal(char),
    Range(char, char),
    Digit,
    Word,
    Space,
}

impl Atom {
    fn matches(&self, ch: char) -> bool {
        match self {
            Self::Any => ch != '\n',
            Self::Literal(expected) => ch == *expected,
            Self::Range(start, end) => (*start..=*end).contains(&ch),
            Self::Digit => ch.is_ascii_digit(),
            Self::Word => ch.is_alphanumeric() || ch == '_',
            Self::Space => ch.is_whitespace(),
        }
    }
}

enum Expr {
    Character(Vec<Atom>, bool),
    Start,
    End,
    Sequence(Vec<Self>),
    Either(Vec<Self>),
    Repeat(Box<Self>, char),
}

impl<'a> ParserState<'a> {
    fn take(&mut self, ch: char) -> bool {
        self.0.next_if_eq(&ch).is_some()
    }

    fn alternatives(&mut self) -> Result<Expr> {
        let mut branches = vec![self.sequence()?];
        while self.take('|') {
            branches.push(self.sequence()?);
        }
        Ok(Expr::Either(branches))
    }

    fn sequence(&mut self) -> Result<Expr> {
        let mut parts = Vec::new();
        while self.0.peek().is_some_and(|ch| !matches!(ch, '|' | ')')) {
            let expr = self.atom()?;
            let expr = match self.0.peek().copied() {
                Some(ch @ ('?' | '*' | '+')) => {
                    self.0.next();
                    Expr::Repeat(Box::new(expr), ch)
                }
                _ => expr,
            };
            parts.push(expr);
        }
        if parts.is_empty() {
            bail!("empty regular expression branch");
        }
        Ok(Expr::Sequence(parts))
    }

    fn escaped(&mut self) -> Result<Atom> {
        Ok(match self.0.next() {
            Some('d') => Atom::Digit,
            Some('w') => Atom::Word,
            Some('s') => Atom::Space,
            Some(ch) if ch.is_ascii_punctuation() => Atom::Literal(ch.to_ascii_lowercase()),
            _ => bail!("unsupported regular expression escape"),
        })
    }

    fn class_atom(&mut self) -> Result<Atom> {
        match self.0.next() {
            Some('\\') => self.escaped(),
            Some(ch) => Ok(Atom::Literal(lower(ch))),
            None => bail!("unclosed regular expression class"),
        }
    }

    fn character_class(&mut self) -> Result<Expr> {
        let negate = self.take('^');
        let mut atoms = Vec::new();
        while !self.take(']') {
            let start = self.class_atom()?;
            if self.take('-') {
                if self.0.peek() == Some(&']') {
                    atoms.extend([start, Atom::Literal('-')]);
                    continue;
                }
                let end = self.class_atom()?;
                match (start, end) {
                    (Atom::Literal(a), Atom::Literal(b)) if a <= b => atoms.push(Atom::Range(a, b)),
                    _ => bail!("invalid regular expression range"),
                }
            } else {
                atoms.push(start);
            }
        }
        if atoms.is_empty() {
            bail!("empty regular expression class");
        }
        Ok(Expr::Character(atoms, negate))
    }

    fn atom(&mut self) -> Result<Expr> {
        let expr = match self.0.next() {
            Some('(') => {
                let inner = self.alternatives()?;
                if !self.take(')') {
                    bail!("unclosed regular expression group");
                }
                inner
            }
            Some('[') => self.character_class()?,
            Some('^') => Expr::Start,
            Some('$') => Expr::End,
            Some('.') => Expr::Character(vec![Atom::Any], false),
            Some('\\') => Expr::Character(vec![self.escaped()?], false),
            Some('*' | '+' | '?' | '{' | '}' | ']') | None => {
                bail!("invalid regular expression syntax")
            }
            Some(ch) => Expr::Character(vec![Atom::Literal(lower(ch))], false),
        };
        Ok(expr)
    }
}

struct ParserState<'a>(std::iter::Peekable<std::str::Chars<'a>>);

fn lower(ch: char) -> char {
    ch.to_lowercase().next().unwrap_or(ch)
}

enum State {
    Accept,
    Test(Vec<Atom>, bool, usize),
    Start(usize),
    End(usize),
    Split(usize, usize),
}

pub(super) struct Pattern {
    states: Vec<State>,
    entry: usize,
}

impl Pattern {
    pub(super) fn new(text: &str) -> Result<Self> {
        if text.len() > 200 {
            bail!("regular expression exceeds 200 bytes");
        }
        let mut parser = ParserState(text.chars().peekable());
        let expr = parser.alternatives()?;
        if parser.0.peek().is_some() {
            bail!("unexpected regular expression delimiter");
        }
        let mut pattern = Self {
            states: vec![State::Accept],
            entry: 0,
        };
        pattern.entry = pattern.compile(expr, 0)?;
        Ok(pattern)
    }

    fn push(&mut self, state: State) -> Result<usize> {
        let id = self.states.len();
        if id == MAX_STATES {
            bail!("regular expression exceeds 128 states");
        }
        self.states.push(state);
        Ok(id)
    }

    fn compile(&mut self, expr: Expr, next: usize) -> Result<usize> {
        match expr {
            Expr::Character(atoms, negated) => self.push(State::Test(atoms, negated, next)),
            Expr::Start => self.push(State::Start(next)),
            Expr::End => self.push(State::End(next)),
            Expr::Sequence(items) => items
                .into_iter()
                .rev()
                .try_fold(next, |following, item| self.compile(item, following)),
            Expr::Either(items) => {
                let mut items = items.into_iter();
                let first = self.compile(items.next().unwrap(), next)?;
                items.try_fold(first, |earlier, item| {
                    let other = self.compile(item, next)?;
                    self.push(State::Split(earlier, other))
                })
            }
            Expr::Repeat(item, '?') => {
                let first = self.compile(*item, next)?;
                self.push(State::Split(first, next))
            }
            Expr::Repeat(item, kind) => {
                let branch = self.push(State::Split(next, next))?;
                let first = self.compile(*item, branch)?;
                self.states[branch] = State::Split(first, next);
                Ok(if kind == '+' { first } else { branch })
            }
        }
    }

    pub(super) fn matches(&self, text: &str) -> bool {
        let mut pending = Vec::with_capacity(MAX_STATES);
        let mut next = Vec::with_capacity(MAX_STATES);
        for (offset, current) in text
            .char_indices()
            .map(|(i, ch)| (i, Some(lower(ch))))
            .chain(std::iter::once((text.len(), None)))
        {
            pending.push(self.entry);
            let mut seen = 0u128;
            while let Some(id) = pending.pop() {
                let bit = 1u128 << id;
                if seen & bit != 0 {
                    continue;
                }
                seen |= bit;
                match &self.states[id] {
                    State::Accept => return true,
                    State::Split(a, b) => pending.extend([*a, *b]),
                    State::Start(next) if offset == 0 => pending.push(*next),
                    State::End(next) if current.is_none() => pending.push(*next),
                    State::Test(atoms, negate, id)
                        if current.is_some_and(|ch| {
                            atoms.iter().any(|atom| atom.matches(ch)) != *negate
                        }) =>
                    {
                        next.push(*id)
                    }
                    _ => {}
                }
            }
            std::mem::swap(&mut pending, &mut next);
        }
        false
    }
}
