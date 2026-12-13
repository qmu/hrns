"""Qualification-only supplied reference using the shared native four-turn workflow."""
from .oracle import BASE
from frame_task_v1.wire import blocks as shared_blocks
MARKER='JOURNAL_REPAIR_VERIFIED'
WRITES=['src/parser.rs','src/engine.rs','tests/regression.rs']
REGRESSION='''use journal_repair::run;
#[test] fn replay_after_later_delete_is_noop() {
    assert_eq!(run("BEGIN a\\nPUT x 1\\nCOMMIT a\\nBEGIN b\\nRENAME x y\\nCOMMIT b\\nBEGIN c\\nDEL y\\nCOMMIT c\\nBEGIN b\\nRENAME x y\\nCOMMIT b\\nDUMP"),"-");
}
'''
def blocks(index,body,client,commands):
    sources=[(BASE/'reference/parser.rs').read_text(),(BASE/'reference/engine.rs').read_text(),REGRESSION]
    contents=shared_blocks(index,body,client,commands,writes=WRITES,sources=sources,marker=MARKER)
    # Exercise the actual MCP path form that failed in the closed Codex trial.
    if client in ('codex','claude'):
        for block in contents:
            if block['type']=='tool_use' and block['name'] in ('read','write'):
                block['input']['path']='/workspace/'+block['input']['path']
    return contents
