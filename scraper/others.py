"""Family events from neighbouring municipalities: Gaia, Maia and Vila do Conde.

Each source returns raw events in the same shape as parse.py, plus:
  cc      municipality shown on the page
  src     source name shown on the event page
  id      unique id (prefixed per source)
  family  True when the event is for children or families

A source that fails is skipped with a message, so one broken site never stops
the agenda from being published; its events stay in data/events.json until
they end.

Usage: others.py OUT.json
"""
import hashlib, html as htmllib, json, re, sys, time, unicodedata, urllib.request, urllib.error
from bs4 import BeautifulSoup

UA = 'Mozilla/5.0 (agenda-familias-porto; uso pessoal, sem fins comerciais)'
DELAY = 0.5
MON = {'jan': 1, 'fev': 2, 'mar': 3, 'abr': 4, 'mai': 5, 'jun': 6, 'jul': 7, 'ago': 8, 'set': 9, 'out': 10, 'nov': 11, 'dez': 12}

# Words that mark an event as being for children or families, and words that rule it out.
FAMILY = (r'para (?:as |os |a )?(?:criancas|familias|toda a familia|os mais novos|os mais pequenos|miudos|pais e filhos)|'
          r'miudos e graudos|toda a familia|familias e amigos|\binfantil|\bbebes?\b|pais e filhos|hora do conto|pai natal|'
          r'colonias? de|\(vp\)|versao portuguesa|\bdos \d{1,2} aos \d{1,2} anos|\bas criancas\b|ferias (?:de natal|da pascoa|de verao|escolares)')
ADULT = r'maiores de 1[2-8]|\bm/1[2-8]\b|\bsenior|estrangeiros|empresari'


def norm(s):
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower()
    return re.sub(r'\s+', ' ', s)


def slug_id(prefix, key, title):
    """Stable, URL-safe id: prefix + words of the title + a short hash of the source's own key."""
    words = re.sub(r'[^a-z0-9]+', '-', norm(title)).strip('-')[:60].strip('-')
    return f'{prefix}-{words}-{hashlib.sha1(key.encode()).hexdigest()[:6]}'


def is_family(*texts):
    t = norm(' '.join(texts))
    return bool(re.search(FAMILY, t)) and not re.search(ADULT, t)


def get(url):
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    for attempt in range(3):
        try:
            h = urllib.request.urlopen(req, timeout=30).read().decode('utf-8', 'replace')
            time.sleep(DELAY)
            return h
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return ''
        except Exception:
            pass
        time.sleep(2 * (attempt + 1))
    return ''


def soup(h):
    return BeautifulSoup(h, 'html.parser')


def text(e):
    return re.sub(r'\s+', ' ', e.get_text(' ', strip=True)) if e else ''


def meta(s, prop=None, name=None):
    m = s.find('meta', property=prop) if prop else s.find('meta', attrs={'name': name})
    return htmllib.unescape((m.get('content') or '').strip()) if m else ''


def iso(y, m, d):
    return f'{y:04d}-{m:02d}-{d:02d}T12:00:00Z'


def hhmm(t):
    m = re.search(r'(\d{1,2})\s*[:h]\s*(\d{2})?', t or '')
    return f'{int(m.group(1)):02d}:{m.group(2) or "00"}' if m else ''


def raw(**kw):
    base = dict(url='', title='', subtitle='', start='', end='', venue='', address='', time='', price='',
                tags=[], desc='', more='', section='', img='', cc='', src='', id='', family=False)
    base.update(kw)
    return base


# ---------------------------------------------------------------- Gaia
GAIA = 'https://www.gaiacultura.pt'


def gaia_dates(t, year):
    """'22DEZ ’26', '21-30DEZ ’26', '05DEZ-03JAN ’26-’27', '28JUN-31DEZ ’26' → (start, end)."""
    t = t.upper().replace('’', "'")
    ys = [2000 + int(y) for y in re.findall(r"'(\d\d)", t)] or [year]
    m = re.search(r'(\d{1,2})([A-Z]{3})?\s*-\s*(\d{1,2})([A-Z]{3})', t) or re.search(r'(\d{1,2})([A-Z]{3})', t)
    if not m:
        return '', ''
    g = m.groups()
    if len(g) == 2:
        mo = MON.get(g[1].lower())
        return (iso(ys[0], mo, int(g[0])),) * 2 if mo else ('', '')
    d1, m1, d2, m2 = g
    mo2 = MON.get(m2.lower())
    mo1 = MON.get(m1.lower()) if m1 else mo2
    if not (mo1 and mo2):
        return '', ''
    y1, y2 = ys[0], ys[-1]
    if mo1 > mo2 and y1 == y2:
        y1 -= 1
    return iso(y1, mo1, int(d1)), iso(y2, mo2, int(d2))


def gaia():
    out, seen = [], set()
    year = time.localtime().tm_year
    for page in range(1, 8):
        h = get(f'{GAIA}/?pagina={page}' if page > 1 else GAIA + '/')
        cards = soup(h).find_all(class_='card') if h else []
        new = 0
        for c in cards:
            a = c.find('a', href=True)
            if not a or a['href'] in seen:
                continue
            seen.add(a['href'])
            new += 1
            data = text(c.find(class_='card__data'))
            if 'PERMAN' in data.upper():
                continue           # permanent exhibitions and services: not events
            start, end = gaia_dates(data, year)
            if not start:
                continue
            info = text(c.find(class_='card__info'))
            cat = (info.split(' ')[0] if info else '')
            out.append({'href': a['href'], 'title': text(c.find(['h2', 'h3'])) or text(a), 'start': start, 'end': end,
                        'when': data, 'cat': cat, 'info': info})
        if not new:
            break
    events = []
    for c in out:
        url = c['href'] if c['href'].startswith('http') else GAIA + c['href']
        h = get(url)
        if not h:
            continue
        s = soup(h)
        title = meta(s, 'og:title') or c['title']
        desc = text(s.find(class_='evento__texto')) or meta(s, 'og:description') or meta(s, name='description')
        desc = re.sub(r'^\S+\s+', '', desc) if c['cat'] and desc.startswith(c['cat']) else desc
        side = text(s.find(class_='evento__lateral'))
        venue = text(s.find(class_='evento__resumo--local')) or (re.search(r'Local:\s*(.+?)(?:\s+(?:Bilhetes|Saber mais|Inscri)|$)', c['info']) or [None, ''])[1]
        hours = text(s.find(class_='onde__horas'))
        sub = re.sub(r'^\S+\s*', '', c['info']).split(' Local:')[0].strip()
        ticket = next((a['href'] for a in s.find_all('a', href=True) if re.search(r'ticketline|bilhete|bol\.pt|inscri', a['href'] + a.get_text(), re.I) and a['href'].startswith('http')), '')
        info = norm(desc + ' ' + side)
        if re.search(r'entrada (?:livre|gratuita)|acesso (?:livre|gratuito)|\bgratuit[oa]\b(?! para)', info):
            price = 'Gratuito'
        else:
            pm = re.search(r'\d+(?:[.,]\d{2})?\s*(?:€|eur)\b', desc + ' ' + side)
            price = pm.group(0) if pm else ''
        cinema_kids = c['cat'].lower() == 'cinema' and re.search(r'animacao|\(vp\)', norm(title + ' ' + desc))
        events.append(raw(
            url=url, title=title, subtitle=sub if sub != title else '', start=c['start'], end=c['end'],
            venue=venue, time=hhmm(hours or c['when']), price=price,
            tags=[c['cat']] if c['cat'] else [], desc=desc[:3000], more=ticket, img=meta(s, 'og:image'),
            cc='Gaia', src='Gaia Cultura', id=slug_id('gaia', c['href'], title),
            family=bool(c['cat'].lower().startswith('inf') or cinema_kids or is_family(title, sub, desc))))
    return events


# ---------------------------------------------------------------- Maia
MAIA = 'https://www.visitmaia.pt'


def maia():
    h = get(MAIA + '/experiencias/todoseventos')
    links = sorted({re.sub(r'^.*?/eventos/', '', a['href']).strip('/') for a in soup(h).find_all('a', href=True)
                    if '/eventos/' in a['href']} - {''}) if h else []
    events = []
    for slug in links:
        url = f'{MAIA}/eventos/{slug}'
        p = get(url)
        if not p:
            continue
        s = soup(p)
        cal = s.find(class_='atcb')
        js = {}
        if cal:
            for k in ('name', 'description', 'startDate', 'endDate', 'startTime', 'location'):
                m = re.search(rf'"{k}"\s*:\s*"(.*?)"\s*,', cal.get_text(), re.S)
                if m:
                    js[k] = htmllib.unescape(htmllib.unescape(m.group(1))).strip()
        if not js.get('startDate'):
            continue
        rows = {}
        for tr in s.find_all('tr'):
            tds = tr.find_all('td')
            if len(tds) >= 2:
                rows[text(tds[0]).lower()] = text(tds[1])
        title = js.get('name') or meta(s, 'og:title')
        desc = re.sub(r'\s+', ' ', js.get('description', '')) or meta(s, 'og:description')
        more = next((a['href'] for a in s.find_all('a', href=True) if re.search(r'inscri|bilhete|reserv', a.get_text(), re.I) and a['href'].startswith('http') and 'visitmaia' not in a['href']), '')
        events.append(raw(
            url=url, title=title, start=js['startDate'][:10] + 'T12:00:00Z', end=(js.get('endDate') or js['startDate'])[:10] + 'T12:00:00Z',
            venue=js.get('location') or rows.get('local', ''), time=hhmm(js.get('startTime', '')),
            price=rows.get('preços') or rows.get('precos') or rows.get('preço', ''), desc=desc[:3000], more=more,
            img=meta(s, 'og:image'), cc='Maia', src='Visit Maia', id=slug_id('maia', slug, title),
            family=is_family(title, desc)))
    return events


# ---------------------------------------------------------------- Vila do Conde
VC = 'https://agenda.cm-viladoconde.pt/'
VC_EVENT = re.compile(r'href="(?:https://agenda\.cm-viladoconde\.pt)?/?(evento/[^"#?]+)"')


def vc_dates(start, end, time_):
    """Start '5 Dez', End '— 26 Dez 2026' (the year is only on the end date)."""
    def dm(t):
        m = re.search(r'(\d{1,2})\s+([A-Za-zç]{3})\w*\.?(?:\s+(\d{4}))?', t)
        return (int(m.group(1)), MON.get(norm(m.group(2))[:3]), int(m.group(3)) if m.group(3) else None) if m else None
    a, b = dm(start), dm(end) or dm(start)
    if not a or not a[1] or not b or not b[1]:
        return '', ''
    yb = b[2] or a[2] or time.localtime().tm_year
    ya = a[2] or (yb - 1 if a[1] > b[1] else yb)
    return iso(ya, a[1], a[0]), iso(yb, b[1], b[0])


def vila_do_conde(limit=160):
    def blk(s, n):
        return s.find(attrs={'data-bl-name': n})
    queue = VC_EVENT.findall(get(VC + 'seccao/toda-a-familia/')) + VC_EVENT.findall(get(VC + 'calendario/'))
    seen, events = set(), []
    while queue and len(seen) < limit:
        p = queue.pop(0).rstrip('/') + '/'
        if p in seen:
            continue
        seen.add(p)
        h = get(VC + p)
        if not h:
            continue
        queue += [x for x in VC_EVENT.findall(h) if x.rstrip('/') + '/' not in seen]
        s = soup(h)
        card = blk(s, 'Card. Card Event') or s
        tags = [text(x) for x in card.find_all(attrs={'data-bl-name': re.compile(r'^Tag \d')}) if text(x)]
        if 'Toda a Família' not in tags:
            continue
        start, end = vc_dates(text(blk(card, 'Start')), text(blk(card, 'End')), '')
        if not start:
            continue
        title = meta(s, 'og:title') or text(blk(card, 'Title'))
        desc = meta(s, name='description')
        loc = text(blk(card, 'Location'))
        more = next((a['href'] for a in (blk(s, 'Bilheteira') or s).find_all('a', href=True) if a['href'].startswith('http')), '') if blk(s, 'Bilheteira') else ''
        body = norm(desc)
        events.append(raw(
            url=VC + p, title=title, subtitle=text(blk(card, 'Subtitle')), start=start, end=end,
            venue=loc, address=loc, time=hhmm(text(blk(card, 'Date')).split('—')[-1].split(str(start[:4]))[-1]),
            price='Entrada gratuita' if 'Entrada Gratuita' in tags or re.search(r'entrada (livre|gratuita)', body) else '',
            tags=[t for t in tags if t not in ('Toda a Família', 'Entrada Gratuita')], desc=desc[:3000], more=more,
            img=meta(s, 'og:image'), cc='Vila do Conde', src='Agenda Vila do Conde', id=slug_id('vc', p, title),
            family=True))
    return events


SOURCES = [('Gaia', gaia), ('Maia', maia), ('Vila do Conde', vila_do_conde)]


def main(dst):
    out = []
    for name, fn in SOURCES:
        try:
            evs = fn()
            fam = [e for e in evs if e['family']]
            print(f'{name}: {len(evs)} events read, {len(fam)} for families')
            out += fam
        except Exception as e:      # one broken site must not stop the others
            print(f'{name}: FAILED ({type(e).__name__}: {e}); skipped this time')
    json.dump(out, open(dst, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main(sys.argv[1])
