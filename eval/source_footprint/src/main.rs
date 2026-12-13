//! Evaluation-only syntactic counter. No product dependency or target output.
use proc_macro2::{LineColumn, Span, TokenStream, TokenTree};
use std::{collections::BTreeSet, fs};
use syn::{punctuated::Punctuated, spanned::Spanned, visit::Visit, Attribute, Item, Meta, Token};

type Position = (usize, usize);
type Range = (Position, Position);
fn pos(p: LineColumn) -> Position { (p.line,p.column) }
fn range(s: Span) -> Range { (pos(s.start()),pos(s.end())) }
// Unknown cfg inputs remain included. Only certainly test-only parsed items go.
fn cfg_without_test(meta: &Meta) -> Option<bool> {
    match meta {
        Meta::Path(p) if p.is_ident("test") => Some(false),
        Meta::List(list) => {
            let args=list.parse_args_with(Punctuated::<Meta,Token![,]>::parse_terminated).ok()?;
            let values: Vec<_>=args.iter().map(cfg_without_test).collect();
            if list.path.is_ident("all") {
                if values.contains(&Some(false)) {Some(false)}
                else if values.iter().all(|x|*x==Some(true)) {Some(true)} else {None}
            } else if list.path.is_ident("any") {
                if values.contains(&Some(true)) {Some(true)}
                else if values.iter().all(|x|*x==Some(false)) {Some(false)} else {None}
            } else if list.path.is_ident("not") && values.len()==1 {values[0].map(|x|!x)}
            else {None}
        }
        _ => None,
    }
}
fn test_only(attrs: &[Attribute]) -> bool {
    attrs.iter().any(|a| a.path().is_ident("test") ||
        (a.path().is_ident("cfg") && a.parse_args::<Meta>().ok()
            .and_then(|m|cfg_without_test(&m))==Some(false)))
}
fn attrs(item: &Item) -> &[Attribute] {
    match item {
        Item::Const(x)=>&x.attrs, Item::Enum(x)=>&x.attrs, Item::ExternCrate(x)=>&x.attrs,
        Item::Fn(x)=>&x.attrs, Item::ForeignMod(x)=>&x.attrs, Item::Impl(x)=>&x.attrs,
        Item::Macro(x)=>&x.attrs, Item::Mod(x)=>&x.attrs, Item::Static(x)=>&x.attrs,
        Item::Struct(x)=>&x.attrs, Item::Trait(x)=>&x.attrs, Item::TraitAlias(x)=>&x.attrs,
        Item::Type(x)=>&x.attrs, Item::Union(x)=>&x.attrs, Item::Use(x)=>&x.attrs,
        _=>&[],
    }
}
struct Exclusions<'a> { text: &'a str, tests: Vec<Range>, docs: Vec<Range> }
impl<'ast> Visit<'ast> for Exclusions<'_> {
    fn visit_item(&mut self,item: &'ast Item) {
        if test_only(attrs(item)) {self.tests.push(range(item.span()));}
        syn::visit::visit_item(self,item);
    }
    fn visit_attribute(&mut self,a: &'ast Attribute) {
        if a.path().is_ident("doc") {
            let start=a.span().start();
            let line=self.text.lines().nth(start.line.saturating_sub(1)).unwrap_or("");
            let raw=line.get(start.column..).unwrap_or("");
            if ["///","//!","/**","/*!"].iter().any(|p|raw.starts_with(p)) {
                self.docs.push(range(a.span()));
            }
        }
        syn::visit::visit_attribute(self,a);
    }
}
fn covered(s: Span,ranges: &[Range]) -> bool {
    let (start,end)=range(s);
    ranges.iter().any(|(a,b)|*a<=start && end<=*b)
}
fn token_lines(tokens: TokenStream,excluded: &[Range],text: &[&str],lines: &mut BTreeSet<usize>) {
    fn insert(span: Span,excluded: &[Range],text: &[&str],lines: &mut BTreeSet<usize>) {
        if covered(span,excluded) {return}
        for n in span.start().line..=span.end().line {
            if text.get(n.saturating_sub(1)).is_some_and(|l|!l.trim().is_empty()) {lines.insert(n);}
        }
    }
    for token in tokens {
        match token {
            TokenTree::Group(g)=>{
                insert(g.span_open(),excluded,text,lines);
                token_lines(g.stream(),excluded,text,lines);
                insert(g.span_close(),excluded,text,lines);
            }
            other=>insert(other.span(),excluded,text,lines),
        }
    }
}
fn count(text: &str) -> Result<serde_json::Value,Box<dyn std::error::Error>> {
    let parsed=syn::parse_file(text)?;
    let mut exclusions=Exclusions{text,tests:Vec::new(),docs:Vec::new()};
    if test_only(&parsed.attrs) {exclusions.tests.push(((0,0),(usize::MAX,usize::MAX)));}
    exclusions.visit_file(&parsed);
    let tokens=text.parse::<TokenStream>()?;
    let source_lines: Vec<_>=text.lines().collect();
    let mut all=BTreeSet::new();token_lines(tokens.clone(),&exclusions.docs,&source_lines,&mut all);
    let excluded=[exclusions.tests.clone(),exclusions.docs].concat();
    let mut kept=BTreeSet::new();token_lines(tokens,&excluded,&source_lines,&mut kept);
    Ok(serde_json::json!({"physical_lines":text.lines().count(),"all_token_lines":all.len(),
        "non_test_token_lines":kept.len(),"test_only_item_ranges":exclusions.tests,
        "retained_line_numbers":kept}))
}
fn main() -> Result<(),Box<dyn std::error::Error>> {
    let mut records=Vec::new();
    for path in std::env::args().skip(1) {
        let mut record=count(&fs::read_to_string(&path)?)?;
        record["path"]=path.into();records.push(record);
    }
    println!("{}",serde_json::to_string(&records)?);Ok(())
}
#[cfg(test)] mod tests {
    use super::*;
    #[test] fn nested_comments_docs_cfg_and_literal_are_distinguished() {
        let source="/* outer /* nested */ end */\nfn live(){let _=r###\"#[cfg(test)] // literal\"###;}\n#[cfg(all(test,feature=\"x\"))]\nmod hidden {fn fake(){}}\n/// documentation\n#[cfg(any(test,feature=\"x\"))]\nfn conditional(){}\n";
        let result=count(source).unwrap();
        assert_eq!(result["retained_line_numbers"],serde_json::json!([2,6,7]));
    }
    #[test] fn same_line_production_and_test_do_not_erase_each_other() {
        let result=count("fn live(){} #[cfg(test)] mod tests {fn fake(){}}\n").unwrap();
        assert_eq!(result["retained_line_numbers"],serde_json::json!([1]));
        let result=count("#[test]\nfn test_only(){}\n").unwrap();
        assert_eq!(result["non_test_token_lines"],0);
    }
}
