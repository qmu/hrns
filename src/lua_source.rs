//! Bounded, conservative preflight for generated Lua plugins.
use mlua::{Lua, chunk::ChunkMode};
use std::collections::BTreeSet;

fn long_open(bytes: &[u8], at: usize) -> Option<(usize, usize)> {
    if bytes.get(at) != Some(&b'[') { return None; }
    let mut end=at+1;
    while bytes.get(end)==Some(&b'=') { end+=1; }
    (bytes.get(end)==Some(&b'[')).then_some((end-at-1,end+1))
}

fn skip_long(bytes: &[u8], mut at: usize, equals: usize) -> usize {
    while at<bytes.len() {
        if bytes[at]==b']' && bytes.get(at+1..at+1+equals).is_some_and(|v|v.iter().all(|b|*b==b'='))
            && bytes.get(at+1+equals)==Some(&b']') {return at+equals+2;}
        at+=1;
    }
    at
}

fn collect_placeholders(fragment: &str, names: &mut BTreeSet<String>) {
    let bytes=fragment.as_bytes();let mut at=0;
    while at+4<=bytes.len() {
        if bytes[at..].starts_with(b"{{") {
            let start=at+2;let mut end=start;
            if bytes.get(end).is_some_and(|b|b.is_ascii_alphabetic() || *b==b'_') {
                end+=1;
                while bytes.get(end).is_some_and(|b|b.is_ascii_alphanumeric() || *b==b'_') {end+=1;}
                if bytes.get(end..end+2)==Some(b"}}") {
                    names.insert(fragment[start..end].to_owned());at=end+2;continue;
                }
            }
        }
        at+=1;
    }
}

fn lex(source: &str) -> (Vec<&str>,BTreeSet<String>) {
    let bytes=source.as_bytes();let mut at=0;let mut result=Vec::new();let mut placeholders=BTreeSet::new();
    while at<bytes.len() {
        if bytes[at..].starts_with(b"--") {
            at+=2;
            if let Some((equals,start))=long_open(bytes,at) {at=skip_long(bytes,start,equals);}
            else {while at<bytes.len() && bytes[at]!=b'\n' {at+=1;}}
        } else if let Some((equals,start))=long_open(bytes,at) {
            let end=skip_long(bytes,start,equals);
            collect_placeholders(&source[start..end],&mut placeholders);at=end;
        } else if bytes[at]==b'\'' || bytes[at]==b'"' {
            let quote=bytes[at];at+=1;let start=at;
            while at<bytes.len() {
                if bytes[at]==b'\\' {at=(at+2).min(bytes.len());}
                else if bytes[at]==quote {collect_placeholders(&source[start..at],&mut placeholders);at+=1;break;}
                else {at+=1;}
            }
        } else if bytes[at].is_ascii_alphabetic() || bytes[at]==b'_' {
            let start=at;at+=1;
            while at<bytes.len() && (bytes[at].is_ascii_alphanumeric() || bytes[at]==b'_') {at+=1;}
            result.push(&source[start..at]);
        } else if matches!(bytes[at],b'('|b'.'|b':') {
            result.push(&source[at..at+1]);at+=1;
        } else {at+=1;}
    }
    (result,placeholders)
}

pub fn preflight(source: &str) -> Option<String> {
    if source.is_empty() || source.len()>16384 {return Some("plugin source must be 1-16384 bytes".into());}
    let lua=Lua::new();
    if let Err(error)=lua.load(source).set_mode(ChunkMode::Text).into_function() {
        return Some(format!("Lua syntax error: {error}"));
    }
    let (words,_)=lex(source);
    for index in 0..words.len().saturating_sub(1) {
        if matches!(words[index],"load"|"loadfile"|"dofile"|"require")
            && words[index+1]=="("
            && (index==0 || !matches!(words[index-1],"."|":")) {
            return Some(format!("unavailable dynamic Lua loader: {}",words[index]));
        }
    }
    None
}

pub fn preflight_revision(source: &str, retained: &str) -> Option<String> {
    if let Some(issue)=preflight(source) {return Some(issue);}
    let (_,old)=lex(retained);let (_,new)=lex(source);
    if let Some(name)=new.difference(&old).next() {
        return Some(format!("new secret placeholder {{{{{name}}}}} is not in retained source; preserve parent-granted bindings: {}",
            old.iter().map(|name|format!("{{{{{name}}}}}")).collect::<Vec<_>>().join(", ")));
    }
    if let Some(name)=old.difference(&new).next() {
        return Some(format!("retained secret placeholder {{{{{name}}}}} is missing from revision"));
    }
    None
}

pub fn placeholders(source: &str) -> Vec<String> {
    lex(source).1.into_iter().map(|name|format!("{{{{{name}}}}}")).collect()
}

#[cfg(test)]
mod tests {
    use super::{placeholders,preflight,preflight_revision};
    #[test]
    fn rejects_unavailable_loader_without_confusing_comments_or_literals() {
        assert!(preflight("local x = load('return 1')").unwrap().contains("unavailable dynamic Lua loader"));
        assert_eq!(preflight("-- load('no')\nlocal x = 'load(\"no\")'\nreturn x"),None);
        assert_eq!(preflight("--[=[ load('no') ]=]\nlocal x = [=[load('no')]=]\nreturn x"),None);
        assert!(preflight("local =").unwrap().contains("Lua syntax error"));
    }
    #[test]
    fn revision_preserves_parent_secret_names() {
        let old="-- {{ignored}}\nlocal a='{{user}}'; local b=\"{{pw}}\"";
        assert_eq!(preflight_revision("local a='{{user}}'; local b='{{pw}}'",old),None);
        assert!(preflight_revision("local a='{{username}}'; local b='{{password}}'",old).unwrap().contains("new secret placeholder"));
        assert!(preflight_revision("local a='{{user}}'",old).unwrap().contains("missing from revision"));
        assert_eq!(preflight_revision("local a='{{user}}'; local b='{{pw}}'; -- {{ignored}}",old),None);
        assert_eq!(placeholders(old),vec!["{{pw}}","{{user}}"]);
    }
}
