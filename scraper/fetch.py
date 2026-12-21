"""Download event pages from agenda-porto.pt.

The family section lists only ~20 events in its HTML (the rest load by script),
so we start from the listing pages plus every event we already knew, and follow
each event's "Relacionados" links until no new events turn up.
"""
import json, os, re, sys, time, urllib.request, urllib.error

BASE = 'https://www.agenda-porto.pt/'
UA = 'Mozilla/5.0 (agenda-familias-porto; uso pessoal, sem fins comerciais)'
SEEDS = ['seccao/familias/', 'calendario/', 'seccao/ao-fresco/']
LIMIT = int(os.environ.get('CRAWL_LIMIT', '900'))
DELAY = float(os.environ.get('CRAWL_DELAY', '0.5'))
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


def main(out_dir, previous_json):
    os.makedirs(out_dir, exist_ok=True)
    queue = []
    ciclos = set()
    for s in SEEDS:
        h = get(s)
        queue += EVENT_RE.findall(h)
        ciclos.update(CICLO_RE.findall(h))
        time.sleep(DELAY)
    for c in sorted(ciclos):
        queue += EVENT_RE.findall(get(c))
        time.sleep(DELAY)
    if os.path.exists(previous_json):
        for e in json.load(open(previous_json, encoding='utf-8')):
            if e['u'].startswith(BASE):
                queue.append(e['u'].replace(BASE, ''))

    seen, ok = set(), 0
    while queue and len(seen) < LIMIT:
        p = queue.pop(0)
        if p in seen:
            continue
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
