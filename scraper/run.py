"""One full update: fetch pages, parse, classify, check, build the site in docs/.

Stops with an error (and changes nothing) if the result looks broken, so a
change in the source site makes GitHub send a failure email instead of
publishing an empty agenda.

data/events.json keeps every event that ended less than KEEP_DAYS ago, so the
page of an event someone shared keeps working for a while after it ends.
"""
import datetime, json, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.join(ROOT, 'scraper')
DATA = os.path.join(ROOT, 'data', 'events.json')
MIN_UPCOMING = int(os.environ.get('MIN_UPCOMING', '5'))
KEEP_DAYS = int(os.environ.get('KEEP_DAYS', '60'))


def py(script, *args):
    subprocess.run([sys.executable, '-I', os.path.join(HERE, script), *args], check=True)


def end_day(e):
    return (e.get('e') or e.get('s') or '')[:10]


def main():
    with tempfile.TemporaryDirectory() as tmp:
        pages = os.path.join(tmp, 'pages')
        raw = os.path.join(tmp, 'raw.json')
        new = os.path.join(tmp, 'events.json')
        py('fetch.py', pages, DATA)
        py('parse.py', pages, raw)
        # Neighbouring municipalities: a failure there is reported but never blocks publishing.
        nearby = os.path.join(tmp, 'nearby.json')
        try:
            py('others.py', nearby)
            both = json.load(open(raw, encoding='utf-8')) + json.load(open(nearby, encoding='utf-8'))
            json.dump(both, open(raw, 'w', encoding='utf-8'), ensure_ascii=False)
        except Exception as err:
            print(f'Nearby municipalities skipped: {err}')
        # Events added by hand (data/manuais.json): a mistake there skips that entry only.
        manual = os.path.join(tmp, 'manual.json')
        try:
            py('manual.py', os.path.join(ROOT, 'data', 'manuais.json'), manual)
            both = json.load(open(raw, encoding='utf-8')) + json.load(open(manual, encoding='utf-8'))
            json.dump(both, open(raw, 'w', encoding='utf-8'), ensure_ascii=False)
        except Exception as err:
            print(f'Manual events skipped: {err}')
        py('classify.py', raw, new)
        events = json.load(open(new, encoding='utf-8'))

    today = datetime.date.today()
    upcoming = [e for e in events if end_day(e) >= today.isoformat() and e.get('cc', 'Porto') == 'Porto' and not e['id'].startswith('m-')]
    missing_dates = sum(1 for e in events if not e['s'])
    print(f'{len(events)} family events, {len(upcoming)} upcoming in Porto')
    if len(upcoming) < MIN_UPCOMING:
        sys.exit(f'Only {len(upcoming)} upcoming events found (minimum {MIN_UPCOMING}). '
                 'The site layout may have changed. Nothing was published.')
    if events and missing_dates > len(events) / 2:
        sys.exit('Most events have no date. The site layout may have changed. Nothing was published.')

    # Merge with what we had: fresh data wins, older events stay until KEEP_DAYS after they end.
    cutoff = (today - datetime.timedelta(days=KEEP_DAYS)).isoformat()
    merged = {}
    if os.path.exists(DATA):
        for e in json.load(open(DATA, encoding='utf-8')):
            if e.get('id'):
                merged[e['id']] = e
    for e in events:
        # 'f' = first day this event was seen, for «Novidades».
        e['f'] = (merged.get(e['id']) or {}).get('f') or today.isoformat()
        merged[e['id']] = e
    keep = sorted((e for e in merged.values() if end_day(e) >= cutoff), key=lambda e: e['s'])
    json.dump(keep, open(DATA, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    py('build.py', ROOT)


if __name__ == '__main__':
    main()
