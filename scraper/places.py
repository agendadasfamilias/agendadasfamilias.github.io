"""Coordinates of the venues, for «Perto de mim» → data/locais.json: {"town|venue": [lat, lon, how]}.

how: 'local' the venue or its street; 'zona' a parish or neighbourhood; 'concelho' only the town is known (shown with «≈»).
Names are looked up once in OpenStreetMap (Nominatim: one request per second, result kept, credit in the page).
Only venue names are sent. A line corrected by hand, with 'mao' as how, is never changed.
A venue that was not found is tried again after RETRY days.

Usage: places.py [seconds]
"""
import datetime, json, math, os, re, sys, time, unicodedata, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVENTS, OUT = (os.path.join(ROOT, 'data', n) for n in ('events.json', 'locais.json'))
API = 'https://nominatim.openstreetmap.org/search?'
RETRY = 60
# Outside these limits a result is wrong: south, north, west, east.
BOX = (36.9, 42.2, -9.6, -6.1)
MADEIRA, AZORES = (32.3, 33.2, -17.4, -16.2), (36.8, 39.8, -31.4, -25.0)
# Towns on the islands: several share their name with other places («Santa Cruz», «Calheta»).
ISLANDS = {**dict.fromkeys(['Funchal', 'Câmara de Lobos', 'Santa Cruz', 'Machico', 'Santana', 'São Vicente', 'Porto Moniz', 'Calheta', 'Ponta do Sol', 'Ribeira Brava', 'Porto Santo'], ('Madeira', MADEIRA)),
           **dict.fromkeys(['Ponta Delgada', 'Angra do Heroísmo', 'Ribeira Grande', 'Praia da Vitória', 'Horta'], ('Açores', AZORES))}
FULL = {'Gaia': 'Vila Nova de Gaia', 'Famalicão': 'Vila Nova de Famalicão'}
NOWHERE = r'^(?:varios|diversos) (?:locais|espacos)|^online'
last = [0.0]


def norm(t):
    t = unicodedata.normalize('NFKD', t or '').encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', ' ', t).strip()


def ask(q):
    time.sleep(max(0, 1.1 - (time.time() - last[0])))
    last[0] = time.time()
    url = API + urllib.parse.urlencode(dict(q=q, format='jsonv2', countrycodes='pt', addressdetails=1, limit=5))
    req = urllib.request.Request(url, headers={'User-Agent': 'family-events-agenda/1.0', 'Accept-Language': 'pt'})
    return json.load(urllib.request.urlopen(req, timeout=20))


def in_box(key, at):
    box = ISLANDS.get(key.split('|')[0], ('', BOX))[1]
    return box[0] < at[0] < box[1] and box[2] < at[1] < box[3]


def km(a, b):
    p = math.pi / 180
    h = math.sin((b[0] - a[0]) * p / 2) ** 2 + math.cos(a[0] * p) * math.cos(b[0] * p) * math.sin((b[1] - a[1]) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def inside(r, town, centre, others):
    """Is the result in this town? OpenStreetMap often gives the locality instead («Ermesinde», in Valongo):
    that is fine near the centre, unless it is another town of the agenda. «county» is the district: no use."""
    said = {norm(r.get('address', {}).get(k)) for k in ('municipality', 'city', 'town', 'village')} - {''}
    if norm(town) in said:
        return True
    at = (float(r['lat']), float(r['lon']))
    return bool(centre) and not said & others and km(at, centre) < 7


def names(venue, address):
    """What to look for, from the most to the least exact."""
    v = re.sub(r'\([^)]*\)', ' ', venue).replace('||', 'II')
    parts = [p.strip() for p in re.split(r' [-–—/] |, ', v) if len(norm(p)) > 3]
    out = [v, *sorted(parts, key=len, reverse=True)]
    if address:
        street = re.sub(r'\b\d{4}-\d{3}\b.*', '', address).strip(' ,')
        out[1:1] = [street, re.sub(r'(,? ?(?:n\.?º?)? ?\d+.*)$', '', street)]
    seen, clean = set(), []
    for x in out:
        x = re.sub(r'\s+', ' ', x).strip(' ,-–—')
        if len(norm(x)) > 3 and norm(x) not in seen:
            seen.add(norm(x))
            clean.append(x)
    return clean[:6]


def find(venue, town, address, centre, others):
    full = FULL.get(town, town)
    area = None
    for name in names(venue, address):
        if norm(name) in (norm(town), norm(full)):
            continue
        for r in ask(f'{name}, {full}'):
            at = [round(float(r['lat']), 4), round(float(r['lon']), 4)]
            if not inside(r, full, centre, others) or km(at, centre) > 30:
                continue
            if r.get('category') in ('boundary', 'place'):
                area = area or at + ['zona']
                continue
            return at + ['local']
    return area


def main(seconds=240):
    stop = time.time() + seconds
    today = datetime.date.today()
    try:
        done = json.load(open(OUT, encoding='utf-8'))
    except (OSError, ValueError):
        done = {}
    todo = {}
    for e in json.load(open(EVENTS, encoding='utf-8')):
        if (e.get('e') or e['s'])[:10] >= today.isoformat():
            town, venue = e.get('cc') or 'Porto', e.get('v') or ''
            todo.setdefault(f'{town}|', '')
            if venue:
                todo[f'{town}|{venue}'] = todo.get(f'{town}|{venue}') or e.get('a') or ''
    others = {norm(FULL.get(k[:-1], k[:-1])) for k in todo if k.endswith('|')}
    new = 0
    try:
        for key in sorted(todo, key=lambda k: (not k.endswith('|'), k)):
            town, venue = key.split('|', 1)
            old = done.get(key)
            if old and (len(old) < 4 or old[3] > (today - datetime.timedelta(days=RETRY)).isoformat()):
                continue
            if time.time() > stop:
                print('places: out of time, the rest next time')
                break
            if not venue:
                full = FULL.get(town, town)
                where = ISLANDS[town][0] + ', Portugal' if town in ISLANDS else 'Portugal'
                got = [r for r in ask(f'{full}, {where}') if inside(r, full, None, others) and in_box(town, (float(r['lat']), float(r['lon'])))]
                if got:
                    best = next((r for r in got if r.get('addresstype') in ('city', 'town')), got[0])
                    done[key] = [round(float(best['lat']), 4), round(float(best['lon']), 4), 'concelho']
                continue
            centre = done.get(f'{town}|')
            if not centre:
                continue
            got = None if re.search(NOWHERE, norm(venue)) else find(venue, town, todo[key], centre, others)
            done[key] = got or centre[:2] + ['concelho', today.isoformat()]
            new += 1
    except Exception as err:          # no network, or the service refuses: what is known stays
        print(f'places: stopped ({type(err).__name__}: {err})')
    done = {k: v for k, v in sorted(done.items()) if in_box(k, v)}
    open(OUT, 'w', encoding='utf-8').write(json.dumps(done, ensure_ascii=False).replace('], "', '],\n"') + '\n')
    n = [done.get(k, [0, 0, 'falta'])[2] for k in todo if not k.endswith('|')]
    print(f'places: {new} new; ' + ', '.join(f'{n.count(x)} {x}' for x in sorted(set(n))))


if __name__ == '__main__':
    main(*map(int, sys.argv[1:2]))
