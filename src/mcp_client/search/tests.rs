use super::*;
use crate::mcp_client::{Entry, Tool};
use crate::mcp_security::dispatcher::Origin;
use serde_json::json;

fn entry(server: &str, name: &str, description: &str, schema: Value) -> Entry {
    Entry {
        origin: Origin {
            server_id: server.into(),
            connection_digest: "0".repeat(64),
        },
        tool: Tool {
            server: 0,
            tool: name.into(),
            name: format!("mcp__{server}__{name}"),
            description: sanitize::label(server, description, 512),
            schema,
            ui: None,
            for_model: true,
            for_app: false,
        },
    }
}

#[test]
fn ranks_exact_names_and_japanese_fields_deterministically() {
    let exact = entry("alpha", "createIssue", "課題を記録", json!({}));
    let related = entry("beta", "update", "createIssue 課題を変更", json!({}));
    let index = SearchIndex::new([&related, &exact]);
    for (query, first) in [
        ("createIssue", &exact),
        ("課題", &exact),
        ("/^UPDATE$/i", &related),
    ] {
        let request = Query {
            text: query,
            server: None,
            cursor: None,
            limit: 5,
        };
        let hits = index.hits(&request, |_| true).unwrap();
        assert_eq!(index.entry(&hits[0].target).unwrap().tool.tool, first.tool.tool);
    }
    let filter = Query {
        text: "*",
        server: Some("alpha"),
        cursor: None,
        limit: 5,
    };
    assert_eq!(index.hits(&filter, |_| true).unwrap().len(), 1);
    assert!(index.hits(&filter, |_| false).unwrap().is_empty());
}

#[test]
fn pages_keep_whole_schemas_and_never_exceed_output_limit() {
    let large = entry(
        "alpha",
        &"<&\"'".repeat(128),
        "Large schema",
        json!({
            "type":"object", "properties":{"input":{"description":"x".repeat(5000),"type":"string"}},
            "required":["input"]
        }),
    );
    let small = entry("beta", "other", "Short", json!({"type":"object"}));
    let index = SearchIndex::new([&large, &small]);
    let query = Query {
        text: "*",
        server: None,
        cursor: None,
        limit: 1,
    };
    for cap in [256, 512, 1024, 8192] {
        let page = index.page(&query, cap, |_| true, |_| true).unwrap();
        assert!(page.text.len() <= cap);
        assert!(!page.text.contains(&large.tool.tool));
        if cap >= 512 {
            assert_eq!(page.targets.len(), 1);
            assert!(page.text.contains(&target_id(&large)));
            let value: Value = serde_json::from_str(page.text.lines().nth(2).unwrap()).unwrap();
            assert_eq!(value["schema_oversized"] == true, cap < 8192);
        } else if page.targets.is_empty() {
            assert!(!page.text.contains(&target_id(&large)));
        }
    }
    let first = index.page(&query, 8192, |_| true, |_| true).unwrap();
    let next = first
        .text
        .split("next_cursor=\"")
        .nth(1)
        .unwrap()
        .split('"')
        .next()
        .unwrap();
    let second = index
        .page(
            &Query {
                cursor: Some(next),
                ..query
            },
            8192,
            |_| true,
            |_| true,
        )
        .unwrap();
    assert_eq!(second.targets, [target_id(&small)]);
    assert!(
        index
            .page(
                &Query {
                    text: "other",
                    cursor: Some(next),
                    ..query
                },
                8192,
                |_| true,
                |_| true
            )
            .is_err()
    );
    let unavailable = index.page(&query, 8192, |_| true, |_| false).unwrap();
    assert!(unavailable.targets.is_empty());
    assert!(unavailable.text.contains("\"callable\":false"));
}

#[test]
fn directory_is_host_only_and_bounded() {
    let servers = (0..50)
        .map(|n| (format!("server_{n:02}_{}", "x".repeat(20)), 20, true))
        .collect::<Vec<_>>();
    let text = directory(&servers, 1023);
    assert!(text.starts_with("MCP tools deferred (50 servers, 1000 tools):"));
    assert!(text.len() <= 1023);
    assert!(text.ends_with("Use mcp_search then mcp_call."));
    assert!(text.contains(" more servers."));
}

#[test]
fn regex_rejects_invalid_syntax_and_bounds_repetition() {
    use super::pattern::Pattern;
    assert!(!Pattern::new("(a+)+b").unwrap().matches(&"a".repeat(8000)));
    assert!(
        Pattern::new(r"^(foo|bar)[^0-8]\d?\s\w+$")
            .unwrap()
            .matches("BAR90 Test")
    );
    assert!(Pattern::new("a.*b").unwrap().matches("xxabxx"));
    for invalid in ["(", "[a-", "a**", "\\q", "a|", "a{1,3}", &"a".repeat(128)] {
        assert!(Pattern::new(invalid).is_err(), "{invalid}");
    }
}
