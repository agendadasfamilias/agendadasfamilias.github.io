import sys, glob, json, os, re
from bs4 import BeautifulSoup

# run.py starts this file with -I, which leaves its folder out of the search path.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import horarios


def blk(s, name):
    return s.find(attrs={'data-bl-name': name})


def txt(e):
    return e.get_text(' ', strip=True) if e else ''


try:
    TAGGED = set(json.load(open(sys.argv[1] + '/family_tagged.json', encoding='utf-8')))
except (OSError, ValueError):
    TAGGED = set()

out = []
for f in sorted(glob.glob(sys.argv[1] + '/evento_*.html')):
    h = open(f, encoding='utf-8').read()
    if len(h) < 1000:
        continue
    s = BeautifulSoup(h, 'html.parser')

    def og(k):
        m = s.find('meta', property='og:' + k)
        return (m.get('content') or '').strip() if m else ''

    # evento_<name>_.html → evento/<name>/ (a name can have «_» itself)
    path = re.sub(r'^evento_(.*?)(_?)\.html$', lambda m: f"evento/{m.group(1)}{'/' if m.group(2) else ''}", os.path.basename(f))
    ev = {'url': 'https://www.agenda-porto.pt/' + path}
    ev['title'] = og('title') or (s.title.string if s.title else '')
    d = og('description')
    ev['subtitle'] = d if len(d) < 120 else ''
    ds = re.findall(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ', txt(blk(s, 'Scrapper')))
    ev['start'] = ds[0] if ds else ''
    ev['end'] = ds[1] if len(ds) > 1 else ''
    lr = blk(s, 'Local Ref')
    ev['venue'] = txt(lr)
    ev['address'] = txt(blk(s, 'Morada Organizacao'))
    ev['time'] = txt(blk(s, 'Hora de inicio')).replace('+Cal', '').strip()
    # Most events with several sessions have no start time, only a text with days and times.
    dt = blk(s, 'Datas em texto')
    ev['hours'] = ' · '.join(x for x in (txt(p) for p in dt.find_all('p')) if x)[:600] if dt else ''
    h, days = horarios.read(ev['hours'], ev['start'], ev['end']) if ev['hours'] else ('', [])
    ev['time'] = ev['time'] or h
    if days:
        ev['days'] = days
    ev['price'] = txt(blk(s, 'Preco e classificacao'))
    ev['tags'] = [txt(x) for x in s.find_all(attrs={'data-bl-name': 'Tag2'}) if txt(x)]
    ev['desc'] = txt(blk(s, 'Sinopse desk'))
    mi = blk(s, 'Mais info')
    ev['more'] = mi.get('href', '') if mi else ''
    te = [txt(x) for x in s.find_all(attrs={'data-bl-name': 'Title E1'})]
    ev['section'] = next((t.replace('Da secção', '').strip() for t in te if t.startswith('Da secção')), '')
    # Events of other sections tagged «Famílias» by the Agenda Porto (list written by fetch.py).
    ev['family'] = path in TAGGED
    ev['img'] = og('image')
    out.append(ev)

json.dump(out, open(sys.argv[2], 'w'), ensure_ascii=False, indent=1)
print(len(out))
