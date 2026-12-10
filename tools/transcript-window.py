# Compact listing of transcript entries in a local-time window: tx.py <transcript> <HH:MM:SS from> <HH:MM:SS to>
import json, sys
from datetime import datetime, timezone
sys.stdout.reconfigure(encoding='utf-8')
path, t0, t1 = sys.argv[1], sys.argv[2], sys.argv[3]
def kind(e):
    t = e.get('type'); m = e.get('message') or {}
    c = m.get('content')
    if t == 'assistant' and isinstance(c, list):
        parts = []
        for b in c:
            if b.get('type') == 'tool_use': parts.append('tool_use:' + b.get('name', '') + ' ' + json.dumps(b.get('input', {}), ensure_ascii=False)[:80])
            elif b.get('type') == 'text': parts.append('text:' + ' '.join(b.get('text', '').split())[:100])
            elif b.get('type') == 'thinking': parts.append('thinking')
        return 'A ' + ' | '.join(parts)
    if t == 'user':
        if isinstance(c, str): return 'U-text ' + ' '.join(c.split())[:120]
        if isinstance(c, list):
            out = []
            for b in c:
                if b.get('type') == 'tool_result': out.append('tool_result')
                elif b.get('type') == 'text': out.append('text:' + ' '.join(b.get('text', '').split())[:120])
            return 'U ' + ' | '.join(out)
    if t == 'system': return 'S ' + str(e.get('subtype', '')) + ' ' + ' '.join(str(e.get('content', '')).split())[:120]
    if t == 'attachment': a = e.get('attachment') or {}; return 'ATT ' + str(a.get('type', '')) + ' ' + ' '.join(json.dumps(a, ensure_ascii=False).split())[:120]
    return str(t) + ' ' + str(e.get('subtype', ''))
for line in open(path, encoding='utf-8'):
    try: e = json.loads(line)
    except Exception: continue
    ts = e.get('timestamp')
    if not ts: continue
    lt = datetime.fromisoformat(ts.replace('Z', '+00:00')).astimezone().strftime('%H:%M:%S')
    if t0 <= lt <= t1: print(lt, kind(e))
