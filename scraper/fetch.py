"""Download event pages from agenda-porto.pt.

The family section lists only the first 20 events in its HTML; the rest come
from the site's "load more" service (repeater.bondlayer.com), which we ask page
by page. We also start from the other listing pages and every event we already
knew, and follow each event's "Relacionados" links until no new events turn up.

Events in other sections (music, cinema...) can carry the tag «Famílias»; the
same service, asked for every section, tells us which ones (FAMILY_TAG).
"""
import json, os, random, re, sys, time, urllib.request, urllib.error

BASE = 'https://www.agenda-porto.pt/'
UA = 'Mozilla/5.0 (agenda-familias-porto; uso pessoal, sem fins comerciais)'
SEEDS = ['seccao/familias/', 'calendario/', 'seccao/ao-fresco/']
LIMIT = int(os.environ.get('CRAWL_LIMIT', '900'))
DELAY = float(os.environ.get('CRAWL_DELAY', '1.5'))
# Some days the site answers very slowly. After this many seconds we stop: events not read again keep the data we had (run.py).
BUDGET = float(os.environ.get('CRAWL_BUDGET', '840'))
EVENT_RE = re.compile(r'href="(?:https://www\.agenda-porto\.pt/)?(evento/[^"#?]+)"')
CICLO_RE = re.compile(r'href="(?:https://www\.agenda-porto\.pt/)?(ciclo/[^"#?]+)"')


def get(path):
    req = urllib.request.Request(BASE + path, headers={'User-Agent': UA})
    for attempt in range(3):
        try:
            return urllib.request.urlopen(req, timeout=30).read().decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return ''
            time.sleep(2 * (attempt + 1))
        except Exception:
            time.sleep(2 * (attempt + 1))
    return ''


# The request the site's own "load more" button sends for the family section.
# `hash` is the site version, read from the page each run.
MORE_URL = 'https://repeater.bondlayer.com/fetch'
# Id of the «Famílias» tag (checked on 2112-coros-pela-cidade and barbara-tinoco, Dec 2026).
FAMILY_TAG = 'sNwTeNdrN1sTarKO'
# Some events for children have no tag (OruKami, Dec 2026: «Espetáculo infantil … até aos 6 anos»): what their text says counts too.
FAMILY_TEXT = re.compile(r'(?:espet[aá]culo|teatro|concerto|sess[aã]o|cinema) infantil|(?:sess[aãoõ]\w*|oficinas?|ateli[eê]\w*|espet[aá]culos?|visitas?|teatro) (?:\w+ ){0,2}para (?:as )?(?:crian[cç]as|fam[ií]lias)|M/0\+?', re.I)


def says_family(item):
    parts = [((item.get(k) or {}).get('all') or '') if isinstance(item.get(k), dict) else '' for k in ('_title', 'text_subtitle', 'text_sinopse')]
    return bool(FAMILY_TEXT.search(re.sub(r'<[^>]+>', ' ', ' . '.join(parts))))


MORE_BODY = {
    'locale': 'pt', 'target': 'production', 'geoData': {}, 'searchQuery': '',
    'projectId': 'snmlouf5g8jmtqva', 'contentId': 'nG99KZNvGn', 'favorites': {},
    'repeater': {
        'liveFetch': False, 'detail': False, 'version': 1,
        'id': 'cHKd8QYyd2sTso4f', 'collection': 'c8ks2f3U0auUJh8T',
        'sorts': [{'attr': 'datetime_end_date', 'direction': 'asc'}],
        'pagination': {'enabled': True, 'marginPagesDisplayed': 0, 'pageRangeDisplayed': 6, 'perPage': '20'},
        'limit': {'enabled': False, 'start': 0, 'end': ''},
        'filters': [
            {'activeIndex': None, 'dateRange': '_day', 'value': '_current', 'attr': 'ref_seccao', 'dateDirection': '_future',
             'dateExcludeToday': False, 'action': 'create', 'isReferenceFilter': False, 'condition': 'equals', 'remoteFilter': False},
            {'activeIndex': None, 'dateRange': '_day', 'value': '', 'attr': 'datetime_end_date', 'dateDirection': '_future',
             'dateExcludeToday': False, 'action': 'create', 'isReferenceFilter': False, 'condition': 'datetime-isSameOrAfter', 'remoteFilter': False},
            {'activeIndex': None, 'dateRange': '_day', 'value': '', 'attr': 'boolean_draft', 'dateDirection': '_future',
             'dateExcludeToday': False, 'action': 'create', 'isReferenceFilter': False, 'condition': 'boolean-false', 'remoteFilter': False}],
        'userFilters': {}, 'userSorts': {'attr': 'datetime_end_date', 'direction': 'asc', 'origin': 'filters'},
    },
}


def more_family(section_html, tagged=False):
    """Event paths from pages 2, 3, ... of the family list. [] if anything fails.

    tagged=True asks for every section instead (from page 1) and keeps only the
    events with the «Famílias» tag."""
    m = re.search(r'boot\.js\?v=(\d+)', section_html)
    if not m:
        print('load more: site version not found, skipped')
        return []
    paths, page, pages = [], 1 if tagged else 2, 2
    try:
        while page <= pages and page <= 40:
            body = json.loads(json.dumps(MORE_BODY))
            body['hash'] = m.group(1)
            body['repeater']['page'] = page
            if tagged:
                body['repeater']['filters'] = body['repeater']['filters'][1:]
            req = urllib.request.Request(MORE_URL, data=json.dumps(body).encode(),
                                         headers={'User-Agent': UA, 'Content-Type': 'application/json'})
            d = json.load(urllib.request.urlopen(req, timeout=30))
            pages = int(d.get('totalPages') or 0)
            items = d.get('items', [])
            if tagged:
                items = [i for i in items if i.get('ref_tags_1o_nivel') == FAMILY_TAG or FAMILY_TAG in (i.get('multiRef_tags_1o_nivel') or {}) or says_family(i)]
            paths += ['evento/' + i['_slug']['all'] + '/' for i in items if i.get('_slug', {}).get('all')]
            page += 1
            time.sleep(DELAY)
    except Exception as e:
        print(f'load more: failed on page {page} ({e}), kept {len(paths)}')
    print(f'load more: {len(paths)} more family events' + (' (tagged in other sections)' if tagged else ''))
    return paths


def main(out_dir, previous_json):
    os.makedirs(out_dir, exist_ok=True)
    began = time.monotonic()
    queue = []
    ciclos = set()
    for s in SEEDS:
        h = get(s)
        if not h:                                            # the lists bring the new events: worth a second try
            time.sleep(20)
            h = get(s)
        queue += EVENT_RE.findall(h)
        if s == 'seccao/familias/':
            queue += more_family(h)
            tagged = more_family(h, tagged=True)
            queue += tagged
            json.dump(tagged, open(os.path.join(out_dir, 'family_tagged.json'), 'w', encoding='utf-8'))
        ciclos.update(CICLO_RE.findall(h))
        time.sleep(DELAY)
    for c in sorted(ciclos):
        queue += EVENT_RE.findall(get(c))
        time.sleep(DELAY)
    if os.path.exists(previous_json):
        known = [e['u'].replace(BASE, '') for e in json.load(open(previous_json, encoding='utf-8')) if e['u'].startswith(BASE)]
        random.shuffle(known)                                # so that a run cut short does not always miss the same ones
        queue += known

    seen, ok = set(), 0
    while queue and len(seen) < LIMIT:
        p = queue.pop(0)
        if p in seen:
            continue
        if time.monotonic() - began > BUDGET:
            print(f'out of time: {len(set(queue) - seen) + 1} pages not read, their events stay as they were')
            break
        seen.add(p)
        h = get(p)
        time.sleep(DELAY)
        if not h:
            continue
        ok += 1
        open(os.path.join(out_dir, p.replace('/', '_') + '.html'), 'w', encoding='utf-8').write(h)
        queue += [l for l in EVENT_RE.findall(h) if l not in seen]
    print(f'visited {len(seen)} pages, saved {ok}')
    return ok


if __name__ == '__main__':
    n = main(sys.argv[1], sys.argv[2])
    sys.exit(0 if n else 1)
