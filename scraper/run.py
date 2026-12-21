"""One full update: fetch pages, parse, classify, check, build docs/index.html.

Stops with an error (and changes nothing) if the result looks broken, so a
change in the source site makes GitHub send a failure email instead of
publishing an empty agenda.
"""
import datetime, json, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.join(ROOT, 'scraper')
DATA = os.path.join(ROOT, 'data', 'events.json')
MIN_UPCOMING = int(os.environ.get('MIN_UPCOMING', '5'))


def py(script, *args):
    subprocess.run([sys.executable, '-I', os.path.join(HERE, script), *args], check=True)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        pages = os.path.join(tmp, 'pages')
        raw = os.path.join(tmp, 'raw.json')
        new = os.path.join(tmp, 'events.json')
        py('fetch.py', pages, DATA)
        py('parse.py', pages, raw)
        py('classify.py', raw, new)
        events = json.load(open(new, encoding='utf-8'))

    today = datetime.date.today().isoformat()
    upcoming = [e for e in events if (e['e'] or e['s'])[:10] >= today]
    missing_dates = sum(1 for e in events if not e['s'])
    print(f'{len(events)} family events, {len(upcoming)} upcoming')
    if len(upcoming) < MIN_UPCOMING:
        sys.exit(f'Only {len(upcoming)} upcoming events found (minimum {MIN_UPCOMING}). '
                 'The site layout may have changed. Nothing was published.')
    if events and missing_dates > len(events) / 2:
        sys.exit('Most events have no date. The site layout may have changed. Nothing was published.')

    # Keep past events out of the published file so it stays small.
    keep = [e for e in events if (e['e'] or e['s'])[:10] >= today]
    json.dump(keep, open(DATA, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    py('build.py', os.path.join(ROOT, 'site', 'template.html'), DATA, os.path.join(ROOT, 'docs', 'index.html'))


if __name__ == '__main__':
    main()
