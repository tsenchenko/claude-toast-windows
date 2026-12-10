# Reads new claude-toast-journal.jsonl lines on stdin. For each toast prints:
#   TOAST ...    immediately (project, running background tasks, Claude's last message, what started the turn)
#   AFTER ...    90 s later: did the session resume on its own (and why) or wait for a human
import json, sys, threading, time
from collections import Counter
from datetime import datetime, timedelta
sys.stdout.reconfigure(encoding='utf-8')
lock = threading.Lock()
DELAY = 0

def out(s):
    with lock:
        print(s, flush=True)

def load(path):
    rows = []
    try:
        for line in open(path, encoding='utf-8'):
            try: e = json.loads(line)
            except Exception: continue
            ts = e.get('timestamp')
            if ts:
                e['_t'] = datetime.fromisoformat(ts.replace('Z', '+00:00')).astimezone().replace(tzinfo=None)
                rows.append(e)
    except Exception:
        pass
    return rows

def user_text(e):
    if e.get('type') != 'user': return None
    c = (e.get('message') or {}).get('content')
    if isinstance(c, str): return c
    if isinstance(c, list):
        txt = [b.get('text', '') for b in c if b.get('type') == 'text']
        if txt and not any(b.get('type') == 'tool_result' for b in c): return ' '.join(txt)
    return None

def classify(text):
    t = text.lstrip()
    if t.startswith('<task-notification>'): return 'task-notification'
    if t.startswith('<command-') or t.startswith('<local-command'): return 'command'
    if t.startswith('<scheduled') or 'scheduled task' in t[:200].lower(): return 'scheduled'
    return 'human'

def is_stop_hook(e):
    a = e.get('attachment') or {}
    return e.get('type') == 'attachment' and a.get('type') == 'hook_success' and a.get('hookEvent') == 'Stop'

def turn_end(rows, toast_t):
    ends = [e['_t'] for e in rows if is_stop_hook(e) and e['_t'] <= toast_t + timedelta(seconds=3)]
    return ends[-1] if ends else toast_t

def trigger(rows, end):
    for e in reversed([e for e in rows if e['_t'] <= end]):
        t = user_text(e)
        if t is not None:
            return classify(t), e['_t']
    return 'unknown', None

def follow(rec, toast_t):
    pass
    rows = load(rec.get('transcript_path', ''))
    end = turn_end(rows, toast_t)
    after = [e for e in rows if e['_t'] > end]
    proj, ts = rec.get('project', ''), rec.get('ts', '')[11:]
    if not after:
        out(f"AFTER {ts} [{proj}] no activity yet ({int((datetime.now()-end).total_seconds())}s since the Stop) -> waiting for a human or still pending")
        return
    first_user = next(((e, user_text(e)) for e in after if user_text(e) is not None), None)
    first_asst = next((e for e in after if e.get('type') == 'assistant'), None)
    if first_user:
        e, t = first_user
        kind = classify(t)
        gap = int((e['_t'] - end).total_seconds())
        verdict = 'INTERMEDIATE (resumed by itself)' if kind != 'human' else 'real stop (human answered)'
        out(f"AFTER {ts} [{proj}] next input after {gap}s = {kind} -> {verdict}")
    elif first_asst:
        gap = int((first_asst['_t'] - end).total_seconds())
        out(f"AFTER {ts} [{proj}] assistant resumed after {gap}s with no new input -> INTERMEDIATE (stop hook / continuation?)")
    else:
        out(f"AFTER {ts} [{proj}] no new input yet ({int((datetime.now()-end).total_seconds())}s since the Stop) -> waiting for a human or still pending")

for raw in sys.stdin:
    raw = raw.strip().lstrip('\ufeff')
    if not raw: continue
    try: rec = json.loads(raw)
    except Exception as ex:
        out(f"TOAST (unparsed: {ex}): {raw[:200]}"); continue
    toast_t = datetime.strptime(rec['ts'], '%Y-%m-%d %H:%M:%S')
    running = Counter(t.get('type', '?') for t in rec.get('background_tasks', []) if t.get('status') == 'running')
    bg = ','.join(f"{k}x{v}" for k, v in sorted(running.items())) or 'none'
    msg = ' '.join((rec.get('last_message') or rec.get('body') or '').split())[:150]
    trig = '-'
    if rec.get('event') == 'Stop':
        rows = load(rec.get('transcript_path', ''))
        trig = trigger(rows, turn_end(rows, toast_t))[0]
    out(f"TOAST {rec['ts'][11:]} [{rec.get('project','')}] {rec.get('event','')} turn_started_by={trig} bg_running={bg} | {msg}")
    if rec.get('event') == 'Stop':
        follow(rec, toast_t)
