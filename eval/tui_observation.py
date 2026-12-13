"""Observe only newly appended TUI worker events, without inferring success."""
import json

def worker_terminal_event(path, offset):
    if not path.exists():
        return None
    with path.open('rb') as stream:
        stream.seek(offset)
        rows=stream.read().splitlines(keepends=True)
    for row in rows:
        if not row.endswith(b'\n'):
            continue  # A concurrent writer may still be appending this event.
        try:
            event=json.loads(row)
        except (ValueError,UnicodeDecodeError):
            continue
        if isinstance(event,dict) and event.get('type')=='tui_worker_exit':
            return event
    return None
