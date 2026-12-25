"""Which organisers' pictures can be used in link previews → data/imagens.json: {url: [ok, width, height, day, why]}.

Messenger, LinkedIn, WhatsApp… read a single picture address and have no plan B. So each picture is tried here first;
those that fail, or were not tried yet, are replaced by our own tiles (site/partilha/, see share_image in build.py).
A picture is good when it answers quickly, is a JPEG, PNG or GIF under 5 MB (LinkedIn's limit), is big enough
and the site's robots.txt lets the preview robots in. This is tried from GitHub: it can't prove what Meta will get.
Good ones are tried again after 20 days, bad ones after 3.

Usage: images.py [seconds]
"""
import concurrent.futures, datetime, json, os, sys, time, urllib.parse, urllib.request, urllib.robotparser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVENTS, OUT = (os.path.join(ROOT, 'data', n) for n in ('events.json', 'imagens.json'))
UA = {'User-Agent': 'family-events-agenda/1.0'}
BOTS = ('facebookexternalhit', 'LinkedInBot', 'WhatsApp')
MAX, MIN_W, MIN_H, SLOW = 5_000_000, 600, 315, 5
TODAY = datetime.date.today()


def size(b):
    """(width, height) from the first bytes of a PNG, GIF or JPEG; None if it is something else."""
    if b[:8] == b'\x89PNG\r\n\x1a\n':
        return int.from_bytes(b[16:20], 'big'), int.from_bytes(b[20:24], 'big')
    if b[:4] == b'GIF8':
        return int.from_bytes(b[6:8], 'little'), int.from_bytes(b[8:10], 'little')
    if b[:2] != b'\xff\xd8':
        return None
    i = 2
    while i + 9 < len(b):
        if b[i] != 0xff:
            return None
        m = b[i + 1]
        if m == 0xff or m == 1 or 0xd0 <= m <= 0xd7:
            i += 1 if m == 0xff else 2
            continue
        if 0xc0 <= m <= 0xcf and m not in (0xc4, 0xc8, 0xcc):
            return int.from_bytes(b[i + 7:i + 9], 'big'), int.from_bytes(b[i + 5:i + 7], 'big')
        i += 2 + int.from_bytes(b[i + 2:i + 4], 'big')
    return None


def robots(host):
    """The rules of a site, or None when it has none."""
    rp = urllib.robotparser.RobotFileParser()
    try:
        with urllib.request.urlopen(urllib.request.Request(host + '/robots.txt', headers=UA), timeout=SLOW) as r:
            rp.parse(r.read(200_000).decode('utf-8', 'replace').splitlines())
        return rp
    except Exception:
        return None


def test(url, rules):
    def no(why, w=0, h=0):
        return [0, w, h, TODAY.isoformat(), why]
    if not url.startswith('https://'):
        return no('not https')
    if rules and not all(rules.can_fetch(b, url) for b in BOTS):
        return no('robots.txt')
    t = time.time()
    try:
        safe = urllib.parse.quote(url, safe="%/:=&?~#+!$,;'@()*[]")
        with urllib.request.urlopen(urllib.request.Request(safe, headers=UA), timeout=SLOW) as r:
            n = int(r.headers.get('Content-Length') or 0)
            if n > MAX:
                return no('over 5 MB')
            data = r.read(400_000)
            while not n and len(data) <= MAX:           # no length given: count
                more = r.read(400_000)
                if not more:
                    break
                data += more
    except Exception as err:
        return no(f'no answer: {str(err)[:60]}')
    if len(data) > MAX:
        return no('over 5 MB')
    if time.time() - t > SLOW:
        return no('slow')
    wh = size(data)
    if not wh:
        return no('not a JPEG, PNG or GIF')
    if wh[0] < MIN_W or wh[1] < MIN_H:
        return no('small', *wh)
    return [1, *wh, TODAY.isoformat(), '']


def main(budget):
    end = time.time() + budget
    try:
        known = json.load(open(OUT, encoding='utf-8'))
    except (OSError, ValueError):
        known = {}
    events = json.load(open(EVENTS, encoding='utf-8'))
    urls = list(dict.fromkeys(e['i'] for e in events if e.get('i') and (e.get('e') or e['s'])[:10] >= TODAY.isoformat()))
    known = {u: v for u, v in known.items() if u in set(e.get('i') for e in events)}
    old = lambda v: (TODAY - datetime.date.fromisoformat(v[3])).days >= (20 if v[0] else 3)
    todo = {}
    for u in urls:
        if u not in known or old(known[u]):
            todo.setdefault('/'.join(u.split('/', 3)[:3]), []).append(u)

    def site(host):                                     # one site at a time, one picture after the other
        rules, out = robots(host), {}
        for u in todo[host]:
            if time.time() > end:
                break
            out[u] = test(u, rules)
        return out
    with concurrent.futures.ThreadPoolExecutor(12) as pool:
        for got in pool.map(site, todo):
            known.update(got)
    with open(OUT, 'w', encoding='utf-8') as f:
        f.write('{' + ',\n'.join(json.dumps(k, ensure_ascii=False) + ': ' + json.dumps(v, ensure_ascii=False) for k, v in sorted(known.items())) + '}\n')
    good = sum(v[0] for v in known.values())
    print(f'images: {sum(map(len, todo.values()))} to try; {good} good, {len(known) - good} replaced by tiles')


if __name__ == '__main__':
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 150)
