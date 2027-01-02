"""One full update: fetch pages, parse, classify, check, build the site in docs/.

Stops with an error (and changes nothing) if the result looks broken, so a
change in the source site makes GitHub send a failure email instead of
publishing an empty agenda.

data/events.json keeps every event that ended less than KEEP_DAYS ago, so the
page of an event someone shared keeps working for a while after it ends.
"""
import concurrent.futures, datetime, json, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.join(ROOT, 'scraper')
DATA = os.path.join(ROOT, 'data', 'events.json')
MIN_UPCOMING = int(os.environ.get('MIN_UPCOMING', '5'))
KEEP_DAYS = int(os.environ.get('KEEP_DAYS', '60'))


def py(script, *args, timeout=None):
    # -u: print at once, so the log shows how far a stopped run got.
    subprocess.run([sys.executable, '-I', '-u', os.path.join(HERE, script), *args], check=True, timeout=timeout)


def end_day(e):
    return (e.get('e') or e.get('s') or '')[:10]


STOP = set('natal ferias familia familias criancas crianca oficina oficinas teatro musical concerto visita '
           'espetaculo cinema sessao porto lisboa para com sobre entre todos todas mais pequenos'.split())


def words(t):
    import unicodedata, re
    t = unicodedata.normalize('NFKD', t or '').encode('ascii', 'ignore').decode().lower()
    return {w for w in re.findall(r'[a-z]{5,}', t) if w not in STOP}


def drop_magazine_repeats(events):
    """A magazine suggestion is left out when another source has an event on overlapping days
    that shares a distinctive word in the title or the place (e.g. «Hmm… já cheira a chocolate!»
    at Serralves = «Chocolate Quente» in the Agenda Porto)."""
    mag = [e for e in events if e['id'].startswith('eo-')]
    rest = [e for e in events if not e['id'].startswith('eo-')]
    keep = []
    for m in mag:
        ms, me = m['s'][:10], end_day(m)
        if any(o['s'][:10] <= me and end_day(o) >= ms and o.get('cc') == m.get('cc')
               and (words(m['t']) & words(o['t'] + ' ' + o.get('st', '')) or
                    (words(m['v']) & words(o['v']) and words(m['t']) & words(o['d'][:400])))
               for o in rest):
            continue
        if any(words(m['t']) and words(m['t']) == words(o['t']) and o.get('cc') == m.get('cc')
               and o['s'][:10] <= me and end_day(o) >= ms for o in keep):      # the same show in two of its articles
            continue
        keep.append(m)
    print(f'Magazine suggestions: {len(mag)}, {len(mag) - len(keep)} already in other sources')
    return rest + keep


def join_venues(events):
    """Casa da Música, Batalha and the Bibliotecas do Porto announce earlier and give every date; the Agenda Porto has the description.
    When both have the event, the Agenda Porto's entry (and its address, already shared) stays, with the venue's dates."""
    import re, unicodedata

    def name(e):
        t = unicodedata.normalize('NFKD', e['t']).encode('ascii', 'ignore').decode().lower()
        return ' '.join(re.findall(r'[a-z0-9]+', t)) + ' '
    out, own = [], [e for e in events if e['id'].startswith(('csm-', 'bat-', 'bdp-'))]
    porto = [e for e in events if e.get('src') == 'Agenda Porto']
    for v in own:
        twin = next((e for e in porto if e.get('m') and e['m'].rstrip('/') == (v.get('u') or '').rstrip('/')), None) or next((e for e in porto if e['v'] == v['v'] and (name(e).startswith(name(v)) or name(v).startswith(name(e)))
                     and e['s'][:10] <= end_day(v) and end_day(e) >= v['s'][:10]), None)
        if not twin:
            out.append(v)
            continue
        for k in ('s', 'e', 'h', 'hx', 'o'):
            twin.pop(k, None)
            if k in v:
                twin[k] = v[k]
        if twin.get('p') is None and v.get('p') is not None:
            twin.update(p=v['p'], pl=v['pl'], ps=v['ps'])
        if v['id'].startswith('bdp-') and '–' in v['agl'] or v['ags'] == 'indicado' and twin.get('ags') != 'indicado' or twin.get('agl') == 'Bebés e crianças':
            twin.update(ag=v['ag'], agl=v['agl'], ags=v['ags'])
    print(f'Venues: {len(own)}, {len(own) - len(out)} joined with the Agenda Porto')
    mine = {id(e) for e in own}
    return [e for e in events if id(e) not in mine] + out


def drop_manual_repeats(events):
    """An event added by hand wins over the same page read from a source."""
    hand = {e['u'].rstrip('/') for e in events if e['id'].startswith('m-') and e.get('u')}
    return [e for e in events if e['id'].startswith('m-') or (e.get('u') or '').rstrip('/') not in hand]


def pictures():
    """Which organisers' pictures work in link previews; the others are replaced by our tiles."""
    try:
        py('images.py', '150', timeout=200)
    except Exception as err:
        print(f'images skipped: {err}')


def locate():
    """Coordinates of venues not seen before, for «Perto de mim». Without them, the centre of the town is used."""
    try:
        py('places.py', '240', timeout=300)
    except Exception as err:
        print(f'places skipped: {err}')


VENUES = ('ccb-', 'luca-', 'mar-', 'gul-')


def drop_agenda_repeats(events):
    """The Lisbon agenda also lists what some venues publish themselves. The venue's own entry stays:
    it has every date, the age and the whole description."""
    import difflib, re, unicodedata
    norm = lambda t: re.sub(r'[^a-z0-9]+', ' ', unicodedata.normalize('NFKD', t or '').encode('ascii', 'ignore').decode().lower()).strip()
    own = [(norm(e['t']), e) for e in events if e['id'].startswith(VENUES) or e['v'].startswith('Cinemateca') and not e['id'].startswith('lx-')]

    def repeated(e):
        t = norm(e['t'])
        return any((t == o or min(len(t), len(o)) >= 8 and (t.startswith(o) or o.startswith(t)) or difflib.SequenceMatcher(None, t, o).ratio() > .87)
                   and v['s'][:10] <= end_day(e) and end_day(v) >= e['s'][:10] for o, v in own)
    keep = [e for e in events if not (e['id'].startswith('lx-') and repeated(e))]
    print(f'Lisbon agenda: {len(events) - len(keep)} already published by the venues')
    return keep


def keep_magazine_ids(events, old):
    """A suggestion that only says «until 10 January» starts today in every update. Keep the id and
    the start it had the first time, so it is not repeated and shared links keep working."""
    first = {}
    for o in old.values():
        if o['id'].startswith('eo-'):
            first.setdefault((o['u'], o['t'], o['v'], end_day(o)), o)
    for e in events:
        o = first.get((e['u'], e['t'], e['v'], end_day(e))) if e['id'].startswith('eo-') else None
        if o and o['s'] < e['s']:
            e['id'], e['s'] = o['id'], o['s']


def manual_only():
    """Only data/manuais.json changed: swap the hand-added events in data/events.json and rebuild,
    without reading every source again (about a minute instead of ten)."""
    with tempfile.TemporaryDirectory() as tmp:
        raw, new = os.path.join(tmp, 'manual.json'), os.path.join(tmp, 'events.json')
        py('manual.py', os.path.join(ROOT, 'data', 'manuais.json'), raw)
        py('classify.py', raw, new)
        fresh = json.load(open(new, encoding='utf-8'))
    old = json.load(open(DATA, encoding='utf-8'))
    first = {e['id']: e.get('f') for e in old}
    today = datetime.date.today().isoformat()
    for e in fresh:
        e['f'] = first.get(e['id']) or today
    keep = drop_manual_repeats([e for e in old if not e['id'].startswith('m-')] + fresh)
    keep.sort(key=lambda e: e['s'])
    json.dump(keep, open(DATA, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    locate()
    pictures()
    py('build.py', ROOT)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        pages = os.path.join(tmp, 'pages')
        raw = os.path.join(tmp, 'raw.json')
        new = os.path.join(tmp, 'events.json')
        # The other councils are read at the same time as the Agenda Porto, which alone can take over ten minutes: GitHub stops the job after 30.
        nearby = os.path.join(tmp, 'nearby.json')
        others = concurrent.futures.ThreadPoolExecutor(1).submit(py, 'others.py', nearby, timeout=720)
        py('fetch.py', pages, DATA)
        py('parse.py', pages, raw)
        # Neighbouring municipalities: a failure there is reported but never blocks publishing.
        try:
            others.result()
            both = json.load(open(raw, encoding='utf-8')) + json.load(open(nearby, encoding='utf-8'))
            json.dump(both, open(raw, 'w', encoding='utf-8'), ensure_ascii=False)
        except Exception as err:
            print(f'Nearby municipalities skipped: {err}')
        # Events added by hand (data/manuais.json): a mistake there skips that entry only.
        manual = os.path.join(tmp, 'manual.json')
        try:
            py('manual.py', os.path.join(ROOT, 'data', 'manuais.json'), manual)
            # By hand first: classify.py keeps the first of two equal events.
            both = json.load(open(manual, encoding='utf-8')) + json.load(open(raw, encoding='utf-8'))
            json.dump(both, open(raw, 'w', encoding='utf-8'), ensure_ascii=False)
        except Exception as err:
            print(f'Manual events skipped: {err}')
        py('classify.py', raw, new)
        events = drop_magazine_repeats(drop_manual_repeats(json.load(open(new, encoding='utf-8'))))

    today = datetime.date.today()
    upcoming = [e for e in events if end_day(e) >= today.isoformat() and e.get('cc', 'Porto') == 'Porto' and not e['id'].startswith(('m-', 'eo-'))]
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
    keep_magazine_ids(events, merged)
    for e in events:
        # 'f' = first day this event was seen, for «Novidades».
        e['f'] = (merged.get(e['id']) or {}).get('f') or today.isoformat()
        merged[e['id']] = e
    keep = sorted((e for e in drop_magazine_repeats(join_venues(drop_agenda_repeats(drop_manual_repeats(list(merged.values()))))) if end_day(e) >= cutoff), key=lambda e: e['s'])
    json.dump(keep, open(DATA, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    locate()
    pictures()
    py('build.py', ROOT)


if __name__ == '__main__':
    manual_only() if '--manual-only' in sys.argv else main()
