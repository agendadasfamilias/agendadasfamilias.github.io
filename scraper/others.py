"""Family events from the municipalities around Porto (Gaia, Maia, Vila do Conde, Matosinhos), from the
Lisbon area (Lisboa, some of its museums and theatres, Cascais, Almada, Odivelas, Sintra) and from the Estrelas & Ouriços magazine (facts only, see estrelas_ouricos).

Each source returns raw events in the same shape as parse.py, plus:
  cc      municipality shown on the page
  src     source name shown on the event page
  id      unique id (prefixed per source)
  family  True when the event is for children or families
  aud     optional, who the source says it is for (list of slugs)
  pick    optional, True when it was chosen by hand (data/escolhidos.json): the source does not say it is for families
  days    optional, the exact days, when it does not happen every day between start and end

A source that fails is skipped with a message, so one broken site never stops
the agenda from being published; its events stay in data/events.json until
they end.

Usage: others.py OUT.json
"""
import concurrent.futures, datetime, gzip, hashlib, html as htmllib, json, os, re, sys, threading, time, unicodedata
import urllib.error, urllib.parse, urllib.request
from bs4 import BeautifulSoup

UA = 'Mozilla/5.0 (agenda-familias-porto; uso pessoal, sem fins comerciais)'
DELAY = 0.5
PICKS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'escolhidos.json')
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


# A site that stops answering must not hold up the whole update (on 21 Dec 2026 one did, for 20 minutes,
# and GitHub cancelled the run). After MAX_FAILS pages in a row without an answer the rest of that site is
# skipped, and no source may take more than BUDGET seconds; get() then returns '' at once.
MAX_FAILS = 3
BUDGET = 480
fails = {}                       # host -> pages in a row that failed
clock = threading.local()        # .end = when this source's time is up


def get(url):
    host = urllib.parse.urlsplit(url).netloc
    if fails.get(host, 0) >= MAX_FAILS or time.monotonic() > getattr(clock, 'end', float('inf')):
        return ''
    # Some addresses carry letters like «º», which must be escaped.
    req = urllib.request.Request(urllib.parse.quote(url, safe="%/:?=&#+,;@!$()*~'[]"), headers={'User-Agent': UA, 'Accept-Encoding': 'gzip'})
    why = ''
    for attempt in range(3 if not fails.get(host) else 1):
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                b = r.read()
                h = (gzip.decompress(b) if r.headers.get('Content-Encoding') == 'gzip' else b).decode('utf-8', 'replace')
            fails[host] = 0
            time.sleep(DELAY)
            return h
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return ''
            why = f'HTTP {e.code}'
        except Exception as e:
            why = f'{type(e).__name__}: {e}'
        time.sleep(2 * (attempt + 1))
    fails[host] = fails.get(host, 0) + 1
    print(f'no answer: {url} ({why})' + ('; site skipped this time' if fails[host] >= MAX_FAILS else ''), flush=True)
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


def picks():
    """Addresses in data/escolhidos.json: events that suit families although their source does not say so."""
    try:
        return {x['link'].rstrip('/') for x in json.load(open(PICKS, encoding='utf-8'))}
    except (OSError, ValueError, KeyError) as err:
        print(f'data/escolhidos.json ignored ({err})')
        return set()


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


# ---------------------------------------------------------------- Matosinhos
# Two sites of the same municipality, on the same CMS: the culture portal (museums, theatre, library;
# newest dates first) and the general agenda. The portal goes first because it has prices.
MAT = [('https://www.culturamatosinhos.pt', '/eventos-9', '?events_list_118_page=%d&paginating=true', 'Cultura Matosinhos'),
       ('https://www.cm-matosinhos.pt', '/eventos', '', 'Câmara Municipal de Matosinhos')]
MAT_PAGES = 4
MAT_FAMILY = r'em familia\b|convida\w* (?:as criancas|os mais novos)|crianca traz adulto|historias (?:de encantar|magicas)|oficinas? (?:de|da) (?:natal|pascoa|carnaval|verao|primavera)'
# Birthday parties, visits only for schools and groups, contests and sold-out events are not a plan for the weekend.
MAT_NOT = r'festas? de aniversario|grupos organizados|grupos escolares|\bconcurso\b|evento esgotado'


def matosinhos_event(url, src, today, cc='Matosinhos', prefix='mat'):
    """→ (raw event, has it ended?) or (None, None) when the page has no event."""
    s = soup(get(url))
    box = s.find(class_='event_detail')
    start, end = (text(s.find('var', class_=c))[:10] for c in ('atc_date_start', 'atc_date_end'))
    title = text(s.find('var', class_='atc_title')) or meta(s, 'og:title')
    if not (box and title and re.fullmatch(r'\d{4}-\d\d-\d\d', start)):
        return None, None
    end = max(start, end)

    def field(name):
        e = box.find('div', class_=name)
        v = e.find(class_='widget_value') if e else None
        return unicodedata.normalize('NFKC', text(v or e))
    body, hours, price, summary = (field(c) for c in ('text', 'schedule', 'price', 'summary'))
    info = norm(' '.join((title, summary, body, price)))
    if not price:
        m = re.search(r'\d+(?:[.,]\d{2})?\s*€(?: por \w+)?', body)
        price = m.group(0) if m else 'Gratuito' if re.search(r'(?:entrada|acesso|participacao) (?:e )?(?:livre|gratuita|gratuito)', info) else ''
    # Hours that change with the day of the week go to the description, not to the card.
    varies = re.search(r'segunda|terca|quarta|quinta|sexta|sabado|domingo|fim.de.semana', norm(hours))
    desc = ' '.join(x for x in (summary if summary and summary not in body else '', body, f'Horário: {hours}' if varies else '') if x)
    venue = field('location') or text(s.find('var', class_='atc_location'))
    return raw(
        url=url, title=title, start=start + 'T12:00:00Z', end=end + 'T12:00:00Z',
        venue='' if venue == 'Evento' else venue,  # «Evento» is the CMS's filler for "no place given"
        time='' if varies else hhmm(hours),
        price=price, desc=desc[:3000], img=meta(s, 'og:image'), cc=cc, src=src,
        id=slug_id(prefix, url, title),
        family=bool((is_family(title, summary, body) or re.search(MAT_FAMILY, info)) and not re.search(MAT_NOT + '|' + ADULT, info))), end < today


def matosinhos():
    today, events, seen = datetime.date.today().isoformat(), [], set()

    def words(t):
        return {w for w in re.findall(r'[a-z]{4,}', norm(t)) if w != 'natal'}
    for base, path, more, src in MAT:
        for page in range(1, MAT_PAGES + 1 if more else 2):
            h = get(base + path + (more % page if page > 1 else ''))
            urls = [u for u in dict.fromkeys(re.findall(r'href="(?:%s)?(/eventos?/[^"#?]+)"' % re.escape(base), h)) if u not in seen]
            seen.update(urls)
            current = 0
            for u in urls:
                e, ended = matosinhos_event(base + u, src, today)
                if not e or ended:
                    continue
                current += 1
                # The same event on both sites: overlapping dates and a shared title word (or the same title).
                twin = next((o for o in events if o['src'] != src and o['start'] <= e['end'] and e['start'] <= o['end'] and
                             (norm(o['title']) == norm(e['title']) or words(o['title']) & words(e['title'])
                              or (o['start'], o['end'], o['venue']) == (e['start'], e['end'], e['venue']))), None)
                if twin:
                    for k in ('venue', 'time', 'price'):
                        twin[k] = twin[k] or e[k]
                    continue
                events.append(e)
            if not current:
                break
    return events


# ---------------------------------------------------------------- Lisboa
# Agenda Cultural de Lisboa: open data of the city council (CC BY licence, dados.cm-lisboa.pt), read
# through its API and not from the site's pages. The description comes already shortened.
LX = 'https://www.agendalx.pt/wp-json/agendalx/v1/events'
LX_KIND = {'artes': 'exposição', 'teatro': 'teatro', 'musica': 'música', 'visitas-guiadas': 'visita', 'cinema': 'cinema',
           'ciencias': 'exposição', 'literatura': 'livro', 'danca': 'dança', 'feiras': 'feira'}


def lx_price(e):
    """Prices come as serialised PHP: pairs of value and, sometimes, who pays it."""
    if e.get('price_cat') == 'free':
        return 'Gratuito'
    out = []
    for item in re.split(r'i:\d+;a:\d+:', e.get('price_val') or '')[1:]:
        f = dict(re.findall(r's:\d+:"(value|description)";s:\d+:"(.*?)";', item))
        v = f.get('value', '').strip()
        if re.search(r'\d', v):
            v = re.sub(r'\s+', ' ', re.sub(r'\s*€', ' €', v if v.endswith('€') else v + ' €'))
            out.append(v + (f' {f["description"].strip()}' if f.get('description') else ''))
    return ', '.join(out)


def weekly_hours(t):
    """The one time in «dom: 11h» or «sáb: 15h; dom: 15h»; '' when there are several or none."""
    times = {hhmm(x) for x in re.findall(r'\d{1,2}\s*h\s*\d{0,2}', t or '')}
    return times.pop() if len(times) == 1 else ''


def lisboa():
    today, seen, out, chosen = datetime.date.today().isoformat(), set(), [], picks()
    for tag in ('tags=familias&', 'tags=criancas&', 'tags=bebes&') + (('',) if chosen else ()):   # last, everything: for the ones chosen by hand
        for page in range(1, 16):
            got = json.loads(get(f'{LX}?{tag}per_page=50&page={page}') or '[]')
            for e in got:
                if e['id'] in seen:
                    continue
                seen.add(e['id'])
                aud = list(e.get('target_audience') or {})
                tags = list(e.get('tags_name_list') or {})
                pick = not {'familias', 'criancas', 'bebes'} & set(aud + tags)
                if pick and e['link'].rstrip('/') not in chosen or {'14', '16', '18'} & set(aud):
                    continue
                days = sorted(d for d in e.get('occurences') or [] if d >= today)
                if not days:
                    continue
                every = (datetime.date.fromisoformat(days[-1]) - datetime.date.fromisoformat(days[0])).days + 1
                if pick and len(days) < 3:       # year-round visits come with one made-up day per year
                    span = pt_range(e.get('string_dates') or '')
                    if span and (span[1] - span[0]).days > 200:
                        days, every, e['occurences'] = [today, span[1].isoformat()], 0, [span[0].isoformat()]
                hours = e.get('string_times') or ''
                body = text(soup(' '.join(e.get('description') or [])))
                body = body if len(body) > 20 else ''       # some come cut after the first letter
                venues = [htmllib.unescape(v['name']) for v in (e.get('venue') or {}).values()]
                kinds = [LX_KIND[k] for k in e.get('categories_name_list') or {} if k in LX_KIND]
                sparse = len(days) < every * .8
                first = days[0] if sparse or len(days) == 1 else min(e['occurences'])
                out.append(raw(
                    url=e['link'], title=text(soup(e['title']['rendered'])), subtitle=text(soup(e.get('subtitle') or '')),
                    start=first + 'T12:00:00Z', end=days[-1] + 'T12:00:00Z', days=days[:80] if sparse else [],
                    venue=' / '.join(venues) if len(venues) < 3 else 'Vários locais', time=weekly_hours(hours), price=lx_price(e),
                    desc=' '.join(x for x in (body, f'Horário: {hours}.' if hours else '') if x),
                    tags=kinds + (['ar livre'] if 'ar-livre' in tags else []), aud=aud,
                    img=e.get('featured_media_large') or '', cc='Lisboa', src='Agenda Cultural de Lisboa',
                    id=slug_id('lx', str(e['id']), text(soup(e['title']['rendered']))), family=True, pick=pick))
            if len(got) < 50:
                break
    if not out:
        raise RuntimeError('no events in the API')
    return out


# ---------------------------------------------------------------- Cascais
# Cascais 360º, the council's agenda. The list page links every event, for children or not: the category
# is only on each event's page. Those pages repeat a 1 MB map, so only the event itself is read.
CS = 'https://360.cascais.pt'
CS_MAX_DAYS = 183       # year-round clubs and courses would fill every single day


def cascais():
    today, out = datetime.date.today(), []
    M = r'(jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)[a-z]*'
    paths = list(dict.fromkeys(re.findall(r'href="(/pt/agenda/[a-z0-9-]+)"', get(CS + '/pt/agenda/infantil'))))
    if not paths:
        raise RuntimeError('no events on the list page')
    for path in paths:
        h = get(CS + path)
        if 'field--name-field-date' not in h:
            continue
        im = re.search(r'property="og:image" content="([^"]+)"', h[:6000])
        title = htmllib.unescape(re.search(r'<title>(.*?)</title>', h).group(1)).split(' | Cascais 360')[0].strip()
        s = soup(h[h.index('<article'):h.index('</article')])

        def field(name, label):
            f = s.select_one('.field--name-field-' + name)
            return re.sub('^' + label, '', text(f)).strip()
        cats = field('categoria-evento', '')
        body = re.sub(r'^Descrição\s*', '', field('texto-web', ''))
        if 'infantil' not in norm(cats):       # guessing from the text brought in adult courses
            continue
        # «10 Jan 2027», «22 a 30 Dez 2026», «05 Jan a 31 Dez 2027», «12 Dez 2026 a 3 Jan 2027»
        ds = norm(field('date', 'Data'))
        m = re.search(r'(\d{1,2})(?: ' + M + r')?(?: (\d{4}))? (?:a|ate) (\d{1,2}) ' + M + r' (\d{4})', ds)
        one = re.search(r'(\d{1,2}) ' + M + r' (\d{4})', ds)
        try:
            if m:
                end = datetime.date(int(m.group(6)), MON[m.group(5)], int(m.group(4)))
                start = datetime.date(int(m.group(3) or m.group(6)), MON[m.group(2) or m.group(5)], int(m.group(1)))
            else:
                start = end = datetime.date(int(one.group(3)), MON[one.group(2)], int(one.group(1)))
        except (AttributeError, ValueError):
            continue
        if end < today or (end - start).days > CS_MAX_DAYS:
            continue
        hours = re.sub(r'^\[ ver detalhe \]\s*', '', field('horario', 'Horário'))
        place = field('ponto', 'Local')
        pm = re.search(r'Nome (.+?)(?: Morada (.+?))?(?: Freguesia| Geolocaliza| \(|$)', place)
        out.append(raw(
            url=CS + path, title=title, start=start.isoformat() + 'T12:00:00Z', end=end.isoformat() + 'T12:00:00Z',
            venue=(pm.group(1) if pm else '').strip(), address=(pm.group(2) or '' if pm else '').strip(),
            time=hhmm(hours) if start == end else weekly_hours(hours), price=field('preco-descricao', 'Preço')[:120], tags=cats.split(),
            desc=' '.join(x for x in (body[:2600], f'Horário: {hours}' if hours else '') if x),
            img=im.group(1) if im else '', cc='Cascais', src='Cascais 360º', id=slug_id('cs', path, title), family=True))
    return out


# ---------------------------------------------------------------- Estrelas & Ouriços
# A family magazine (SAPO). Only facts are taken (title, dates, place, price, age) plus a link to
# the article: never its text or photos. Two kinds of page, both listed in the site's sitemaps:
#   - weekly/monthly round-ups, where each suggestion ends with lines 📅 dates, 💰 price, 📍 place, 🙋 age;
#   - single activity pages with «Datas» and «Morada» boxes.
# Only suggestions with a real date range in the Porto or Lisbon areas are kept; places that are only a city
# name, open-ended runs («a partir de…») and dates that cannot be read are left out.
EO = 'https://estrelaseouricos.sapo.pt'
EO_DAYS = 45            # pages changed in the last EO_DAYS days
EO_MAX = 180            # pages read per run, at most
EO_CC = [('Vila do Conde', r'vila do conde'), ('Matosinhos', r'matosinhos|leca da palmeira|senhora da hora|quinta de santiago'),
         ('Gaia', r'\bgaia\b'), ('Maia', r'\bmaia\b'), ('Gondomar', r'gondomar'), ('Valongo', r'valongo|ermesinde'),
         ('Porto', r'\bporto\b(?! (?:de mos|santo|moniz|e norte))')]
# Venues that round-ups name without the city.
EO_VENUES = r'casa da musica|serralves|rivoli|coliseu do porto|coliseu porto|sa da bandeira|cinema batalha|alfandega do porto|sea life|planetario do porto|palacio de cristal|world of discoveries|teatro campo alegre|mosteiro de sao bento da vitoria'
LX_VENUES = (r'oceanario|gulbenkian|centro cultural de belem|\bccb\b|pavilhao do conhecimento|jardim zoologico|\bmaat\b|politeama|tivoli bbva|coliseu dos recreios|'
             r'museu da marioneta|lu\.?ca|culturgest|cinemateca|meo arena|sagres campo pequeno|parque eduardo vii|padrao dos descobrimentos|mosteiro dos jeronimos|castelo de s(?:ao|\.) jorge')
# The Lisbon area. Towns come before «Lisboa», which addresses also use as the name of the district.
EO_LX = [('Oeiras', r'oeiras|alges|carnaxide|porto salvo|linda-a-velha|paco de arcos|barcarena'), ('Cascais', r'cascais|estoril|carcavelos|parede\b'),
         ('Sintra', r'\bsintra\b|queluz|cacem|mem martins'), ('Amadora', r'amadora'), ('Odivelas', r'odivelas|pontinha'),
         ('Loures', r'\bloures\b|sacavem|moscavide'), ('Almada', r'almada|cacilhas|caparica'), ('Seixal', r'seixal|amora\b'),
         ('Mafra', r'\bmafra\b|ericeira'), ('Vila Franca de Xira', r'vila franca de xira|alverca'), ('Barreiro', r'barreiro'),
         ('Montijo', r'montijo'), ('Lisboa', r'\blisboa\b')]
TOWNS = {norm(c) for c, _ in EO_CC + EO_LX} | {'vila nova de gaia'}


def eo_cc(place):
    p = norm(place)
    for cc, rx in EO_LX:
        if re.search(rx, p):
            return cc
    if re.search(r'coimbra|braga|aveiro|algarve|amarante|leiria|setubal|santarem|evora|faro\b|viseu|guimaraes', p):
        return ''
    if re.search(EO_VENUES, p):
        return 'Porto'
    if re.search(LX_VENUES, p):
        return 'Lisboa'
    for cc, rx in EO_CC:
        if re.search(rx, p):
            return cc
    return ''


def eo_year(month, today):
    return today.year + 1 if month < today.month - 2 else today.year


def eo_dates(t, today):
    """'20 dez.: 11h', '16 a 24 dez.', '21, 22, 23, 28 dez.', '1 dez. a 6 jan.', 'Até 10 jan.' → (start, end, time) or None."""
    t = norm(t)
    if re.match(r'\s*(a partir d|desde)', t):
        return None
    M = r'(jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)[a-z]*\.?'
    s = e = None
    m = re.search(r'(\d{1,2})\s*(?:de\s*)?' + M + r'\s*(?:a|-)\s*(\d{1,2})\s*(?:de\s*)?' + M, t)
    if m:
        s, e = (int(m.group(1)), MON[m.group(2)]), (int(m.group(3)), MON[m.group(4)])
    elif re.search(r'(\d{1,2})\s*(?:a|-)\s*(\d{1,2})\s*(?:de\s*)?' + M, t):
        m = re.search(r'(\d{1,2})\s*(?:a|-)\s*(\d{1,2})\s*(?:de\s*)?' + M, t)
        s, e = (int(m.group(1)), MON[m.group(3)]), (int(m.group(2)), MON[m.group(3)])
    elif re.search(r'((?:\d{1,2}\s*,\s*)+\d{1,2})(?:\s*e\s*(\d{1,2}))?\s*(?:de\s*)?' + M, t):
        m = re.search(r'((?:\d{1,2}\s*,\s*)+\d{1,2})(?:\s*e\s*(\d{1,2}))?\s*(?:de\s*)?' + M, t)
        days = [int(x) for x in re.findall(r'\d{1,2}', m.group(1))] + ([int(m.group(2))] if m.group(2) else [])
        s, e = (days[0], MON[m.group(3)]), (days[-1], MON[m.group(3)])
    elif re.search(r'\bate\s*(\d{1,2})\s*(?:de\s*)?' + M, t):
        m = re.search(r'\bate\s*(\d{1,2})\s*(?:de\s*)?' + M, t)
        e = (int(m.group(1)), MON[m.group(2)])
    elif re.search(r'(\d{1,2})\s*(?:de\s*)?' + M, t):
        m = re.search(r'(\d{1,2})\s*(?:de\s*)?' + M, t)
        s = e = (int(m.group(1)), MON[m.group(2)])
    else:
        return None
    try:
        end = datetime.date(eo_year(e[1], today), e[1], e[0])
        start = datetime.date(eo_year(s[1], today), s[1], s[0]) if s else today
        if start > end:
            start = start.replace(year=start.year - 1)
    except ValueError:
        return None
    if end < today or (end - start).days > 120:
        return None
    tm = hhmm(t[m.end():m.end() + 25]) if start == end and re.match(r'[^a-z]{0,4}\d{1,2}\s*h', t[m.end():m.end() + 8]) else ''
    return start, end, tm


def eo_clean(line):
    line = htmllib.unescape(re.sub(r'<[^>]+>', '', line)).replace('\u200d', '').replace('\ufe0f', '')
    line = re.sub(r'^[^\w«"“(]+', '', line.strip())          # leading emoji / bullets
    return re.sub(r'^\d{1,2}\.\s*', '', line).strip(' -–|')


def eo_item(url, title, dates, place, price, age, today, tags):
    d = eo_dates(dates, today)
    cc = eo_cc(place)
    venue = re.sub(r'\s*,\s*(' + '|'.join(sorted(TOWNS, key=len, reverse=True)) + r')\s*$', '', place, flags=re.I).strip()
    if not (d and cc and title and venue) or norm(venue) in TOWNS:
        return None
    start, end, tm = d
    age = re.sub(r'^(\d{1,2})\s*aos', r'dos \1 aos', age.strip())      # «6 aos 13 anos» → «dos 6 aos 13 anos»
    facts = ' '.join(x for x in [f'Idade: {age}.' if age else '', 'Sugestão da revista Estrelas & Ouriços: datas, horários e preços na página do artigo.'] if x)
    return raw(url=url, title=title[:140], start=iso(start.year, start.month, start.day), end=iso(end.year, end.month, end.day),
               time=tm, venue=venue, price=price, tags=tags, desc=facts, cc=cc, src='revista Estrelas & Ouriços',
               id=slug_id('eo', f'{url}|{title}|{start}', title), family=True)


def eo_roundup(url, h, today, tags):
    """Rendered article: each suggestion is a heading (h2-h4), a description and facts, either as
    lines 📅 💰 📍 🙋 or, in holiday-camp lists, as «Data:», «Preço:», «Localização - …» with the
    ages in the heading («Zoo de Santo Inácio | 6 aos 13 anos»)."""
    out, title, facts = [], '', {}
    camps = 'campo' in url and 'feria' in url

    def flush():
        if not (title and '📅' in facts):
            return
        name, age = title, facts.get('🙋', '')
        if '|' in title:
            name, _, age2 = title.partition('|')
            name, age = name.strip(), age or age2.strip()
        place = facts.get('📍', '')
        if camps or 'loc' in facts:
            # Camps: the place is the camp itself, in the town given by «Localização» or by its name.
            if not facts.get('loc') and not eo_cc(name):
                return
            place = f"{name}, {facts['loc']}" if facts.get('loc') else name
            if not re.search(r'campo|ferias|colonia', norm(name)):
                name = 'Campo de férias: ' + name
        it = eo_item(url, name, facts['📅'], place, facts.get('💰', ''), age, today, tags + (['Férias'] if camps else []))
        if it:
            out.append(it)

    for m in re.finditer(r'<h([2-4])[^>]*>(.*?)</h\1>|<p[^>]*>(.*?)</p>', h, re.S):
        if m.group(1):
            flush()
            title, facts = eo_clean(m.group(2)).strip('«»"“” '), {}
            continue
        para = m.group(3)
        for k in ('📅', '💰', '📍', '🙋'):
            if k in para:
                facts[k] = eo_clean(para)
        p = re.sub(r'\s+', ' ', htmllib.unescape(re.sub(r'<[^>]+>', ' ', para))).strip()
        lab = re.match(r'(Datas?|Preços?|Idades?)\s*:\s*(.+)', p)
        if lab:
            facts.setdefault({'D': '📅', 'P': '💰', 'I': '🙋'}[lab.group(1)[0]], lab.group(2))
        loc = re.search(r'Localiza[cç][aã]o\s*[-–:]\s*(.+)', p)
        if loc:
            facts['loc'] = loc.group(1).strip()
    flush()
    return out


def eo_single(url, h, today, tags):
    def box(name):
        m = re.search(r'eeoContentBlockTitle">\s*' + name + r'\s*</h5>.*?eeoCodeBlockBody">(.*?)</div>', h, re.S)
        return re.sub(r'\s+', ' ', htmllib.unescape(re.sub(r'<[^>]+>', ' ', m.group(1)))).strip() if m else ''
    t = re.search(r'<h1[^>]*>(.*?)</h1>', h, re.S)
    title = eo_clean(t.group(1)) if t else ''
    dates = box('Datas')
    if not dates or re.search(r'\b(2\.ª|3\.ª|4\.ª|5\.ª|6\.ª|sáb|dom)\b', dates.split(':')[0]) and not re.search(r'\d{1,2}\s*(?:a|,)', dates.split(':')[0]):
        return []
    place = box('Local') or box('Morada')
    it = eo_item(url, title, dates, place, '', box('Idade'), today, tags)
    return [it] if it else []


def estrelas_ouricos():
    today = datetime.date.today()
    since = (today - datetime.timedelta(days=EO_DAYS)).isoformat()
    urls = []
    for n in ('', '2', '3', '4', '5'):
        x = get(f'{EO}/job_listing-sitemap{n}.xml')
        urls += [u for u, d in re.findall(r'<loc><!\[CDATA\[(https://estrelaseouricos\.sapo\.pt/atividade/[^\]]+)\]\]></loc>\s*<lastmod><!\[CDATA\[([^\]]+)', x) if d[:10] >= since]
    if not urls:
        raise RuntimeError('no recent pages in the sitemaps')
    out = []
    for u in urls[:EO_MAX]:
        h = get(u)
        if not h:
            continue
        slug = u.rstrip('/').rsplit('/', 1)[-1]
        tags = ['Teatro'] if 'teatro' in slug else ['Cinema'] if 'cinema' in slug else []
        roundup = '📅' in h or re.search(r'<strong>\s*Datas?\s*:\s*</strong>', h)
        out += eo_roundup(u, h, today, tags) if roundup else eo_single(u, h, today, tags)
    # The same suggestion can appear in several round-ups: keep one per title and start day.
    seen, uniq = set(), []
    for e in out:
        k = (norm(e['title']), e['start'][:10])
        if k not in seen:
            seen.add(k)
            uniq.append(e)
    return uniq


# ---------------------------------------------------------------- Venues and councils in the Lisbon area
# None of these sites reserves its contents from automatic reading (robots.txt checked on 23 Dec 2026).
MONTHS = r'(jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)[a-z]*'
MAX_DAYS = 183


def pt_range(t):
    """«9 a 24 janeiro 2027», «9 e 10 janeiro 2027», «28 janeiro a 3 fevereiro 2027» → (first, last) or None."""
    t = norm(t).replace(' de ', ' ')
    m = re.search(r'(\d{1,2})(?: ' + MONTHS + r')?(?: (\d{4}))? (?:a|e|ate|-) (\d{1,2}) ' + MONTHS + r' (\d{4})', t)
    one = m or re.search(r'(\d{1,2}) ' + MONTHS + r' (\d{4})', t)
    try:
        if m:
            end = datetime.date(int(m.group(6)), MON[m.group(5)], int(m.group(4)))
            return datetime.date(int(m.group(3) or m.group(6)), MON[m.group(2) or m.group(5)], int(m.group(1))), end
        d = datetime.date(int(one.group(3)), MON[one.group(2)], int(one.group(1)))
        return d, d
    except (AttributeError, ValueError):
        return None


def on_days(slots, today):
    """{date: {times}} → start, end, days and time for raw(), from today on; None when it is over."""
    ds = sorted(d for d in slots if d >= today)
    if not ds:
        return None
    times = set().union(*(slots[d] for d in ds)) - {''}
    every = (ds[-1] - ds[0]).days + 1
    return dict(start=f'{ds[0]}T12:00:00Z', end=f'{ds[-1]}T12:00:00Z', time=times.pop() if len(times) == 1 else '',
                days=[d.isoformat() for d in ds[:80]] if len(ds) < every else [])


# Centro Cultural de Belém: its public events API, one entry per day.
CCB_NOT = r'festas? de aniversario|para quem educa|^atividades para familias|^visitas orientadas|^programa ludico$|territorio comum'


def ccb():
    today, groups = datetime.date.today(), {}
    url = f'https://www.ccb.pt/wp-json/tribe/events/v1/events?per_page=50&categories=familias,fabrica-das-artes&start_date={today}'
    for _ in range(8):
        got = json.loads(get(url) or '{}')
        for e in got.get('events', []):
            title = htmllib.unescape(e['title']).strip()
            cats = {c['slug'] for c in e.get('categories') or []}
            start = datetime.datetime.fromisoformat(e['start_date'])
            body = text(soup(e.get('description') or ''))
            if 'familias' not in cats and not is_family(title, body) or re.search(CCB_NOT, norm(title)):
                continue
            # On school-day mornings and afternoons these are sessions for classes.
            if 'escolas' in cats and start.weekday() < 5 and start.hour < 17:
                continue
            g = groups.setdefault(title, dict(e=e, cats=cats, body=body, slots={}))
            g['slots'].setdefault(start.date(), set()).add('' if e.get('all_day') else start.strftime('%H:%M'))
        url = got.get('next_rest_url')
        if not url:
            break
    out = []
    for title, g in groups.items():
        when = on_days(g['slots'], today)
        if not when:
            continue
        e = g['e']
        mac = 'mac-ccb' in g['cats']
        out.append(raw(url=e['url'], title=title, venue='MAC/CCB – Museu de Arte Contemporânea' if mac else 'Centro Cultural de Belém',
                       address='Praça do Império', price=htmllib.unescape(e.get('cost') or ''), desc=g['body'][:3000],
                       tags=['oficina'] if 'atividades' in g['cats'] else ['espetáculo'] if 'espetaculos' in g['cats'] else [],
                       img=(e.get('image') or {}).get('url', '') if isinstance(e.get('image'), dict) else '',
                       cc='Lisboa', src='Centro Cultural de Belém', id=slug_id('ccb', title, title), family=True, **when))
    return out


# LU.CA – Teatro Luís de Camões, the city's theatre for children.
def luca():
    today, out = datetime.date.today(), []
    for e in json.loads(get('https://lucateatroluisdecamoes.pt/wp-json/wp/v2/event?per_page=40') or '[]'):
        if 'audience-familias' not in e.get('class_list', []):
            continue
        s = soup(get(e['link']))
        main = s.find('main')
        h1 = main and main.find('h1')
        when = h1 and pt_range(text(h1.find_next('p', class_='font-bold')))
        if not when or when[1] < today or (when[1] - when[0]).days > MAX_DAYS:
            continue
        rows, order = {}, []
        for li in main.select('section li'):
            sp = li.find_all('span', recursive=False)
            if len(sp) == 2:
                rows[text(sp[0]).rstrip(': ').lower()] = text(sp[1])
        ages = [int(a) for a in re.findall(r'\+\s?(\d{1,2})\b', ' '.join(text(x) for x in main.select('.atom-tag')))]
        if ages and min(ages) >= 13:
            continue
        syn = main.find(string=re.compile(r'^\s*Sinopse\s*$'))
        body = syn.find_parent().parent if syn else None
        while body and len(text(body)) < 60 and body.parent is not main:
            body = body.parent
        body = re.sub(r'^.{0,160}?Sinopse\s*', '', text(body))
        hours = rows.get('horários') or rows.get('horário') or rows.get('sessões') or ''
        kind = main.select_one('.atom-tag')
        img = main.find('img')
        free = 'Entrada livre' if re.search(r'entrada (?:livre|gratuita)', norm(text(main))) else ''
        price = next((v for k, v in rows.items() if re.search('pre[cç]o|bilhete', k)), '') or free
        out.append(raw(url=e['link'], title=text(h1), start=f'{when[0]}T12:00:00Z', end=f'{when[1]}T12:00:00Z',
                       venue='LU.CA – Teatro Luís de Camões', address='Calçada da Ajuda, 76', price=re.sub(r'\s*/[^/]*(?:escolas|acompanhantes)[^/]*', '', price, flags=re.I)[:120],
                       time=weekly_hours(hours) if not re.search(r'\d\s*h?\d*\s*(?:-|e)\s*\d', hours) else '',
                       desc=' '.join(x for x in (f'A partir dos {min(ages)} anos.' if ages else '', body[:2600], f'Horário: {hours}' if hours else '') if x),
                       tags=[text(kind)] if kind else [], img=img.get('src', '') if img else '', cc='Lisboa', src='LU.CA',
                       id=slug_id('luca', e['link'], text(h1)), family=True))
    return out


# Museu da Marioneta: every date is on the event's page, «09/01/2027 - 10:30».
def marioneta():
    today, out = datetime.date.today(), []
    for e in json.loads(get('https://www.museudamarioneta.pt/wp-json/wp/v2/programacao?per_page=40') or '[]'):
        s = soup(get(e['link']))
        slots = {}
        for x in s.select('.repeater-field'):
            m = re.match(r'(\d\d)/(\d\d)/(\d{4})(?: - (\d\d:\d\d))?', text(x))
            if m:
                slots.setdefault(datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1))), set()).add(m.group(4) or '')
        when = on_days(slots, today)
        info = {}
        for lab in s.select('.prog-label'):
            nxt = lab.find_next_sibling(class_='prog-description')
            if nxt:
                info[text(lab).rstrip(':').lower()] = text(nxt)
        body = text(soup(re.sub(r'\[[^\]]+\]', ' ', e['content']['rendered'])))
        lo = re.search(r'\+\s*(\d+)', info.get('idade', ''))
        if not when or lo and int(lo.group(1)) >= 13 or re.search(ADULT, norm(body)):
            continue
        title = text(soup(e['title']['rendered']))
        title = title.capitalize() if title.islower() else title
        price = re.search(r'\d+(?:[.,]\d+)?\s*€[^.€|]{0,40}', body)
        kind = [c.split('tipo-programacao-')[1].replace('-', ' ') for c in e.get('class_list', []) if c.startswith('tipo-programacao-')]
        out.append(raw(url=e['link'], title=title, venue='Museu da Marioneta', address='Convento das Bernardas, Rua da Esperança, 146',
                       price=price.group(0).strip() if price else '', tags=kind + ['marionetas'] * (not kind),
                       desc=' '.join(x for x in (f'A partir dos {lo.group(1)} anos.' if lo else f'Idade: {info["idade"]}.' if info.get('idade') else '', body[:2800],
                                                 f'Duração: {info["duração"]}.' if info.get('duração') else '') if x),
                       img=meta(s, 'og:image'), cc='Lisboa', src='Museu da Marioneta', id=slug_id('mar', e['link'], title), family=True, **when))
    return out


# Gulbenkian: only the cards marked «Famílias» or «Crianças».
def gulbenkian():
    today, urls, out = datetime.date.today(), {}, []
    for aud in (30876, 30875):
        s = soup(get(f'https://gulbenkian.pt/agenda/?filter%5Bafter%5D={today}&filter%5Btax%5D%5Baudience%5D%5B%5D={aud}&page=1'))
        for a in s.select('a[href]'):
            metas = [text(x).rstrip(' /') for x in a.select('.fcg-card__meta-item')]
            if {'Famílias', 'Crianças'} & set(metas):
                urls.setdefault(a['href'], (text(a.select_one('.fcg-card__title')), metas))
    for url, (title, metas) in urls.items():
        s = soup(get(url))
        slots = {}
        for it in s.select('.fcg-event-session__item'):
            d = pt_range(text(it.find('time')))
            if d:
                slots.setdefault(d[0], set()).update(re.findall(r'(\d\d:\d\d) –', text(it)) or {''})
        when = on_days(slots, today)
        if not when or not title:
            continue
        box = s.select_one('.fcg-grid-event') or s
        full = text(box)
        price = re.search(r'Preço (Entrada (?:livre|gratuita)|Gratuito|[\d,]+ € – [\d,]+ €|[\d,]+ €)', full)
        place = re.search(r'Local (.+?) (?:Fundação Calouste|Centro de Arte|Museu Calouste|Jardim Gulbenkian|Preço)', full)
        body = ' '.join(dict.fromkeys(t for t in (text(p) for p in box.find_all('p')) if len(t) > 60 and 'cookies' not in t.lower()))
        ag = re.search(r'-(\d+)-(\d+)-anos', url)
        cam = 'Centro de Arte Moderna' in full
        out.append(raw(url=url, title=title, subtitle=f'{ag.group(1)}–{ag.group(2)} anos' if ag else '',
                       venue='CAM – Centro de Arte Moderna Gulbenkian' if cam else 'Fundação Calouste Gulbenkian',
                       address=place.group(1)[:60] if place else '', price=price.group(1) if price else '',
                       desc=(f'Dos {ag.group(1)} aos {ag.group(2)} anos. ' if ag else '') + (body or meta(s, name='description'))[:2800],
                       tags=[m for m in metas if m not in ('Famílias', 'Crianças')], img=meta(s, 'og:image'),
                       cc='Lisboa', src='Gulbenkian', id=slug_id('gul', url, title), family=True, **when))
    return out


# Almada: the council's calendar, filtered by «Famílias». Dates are in English on the pages.
def almada():
    base, today, out, paths = 'https://www.cm-almada.pt', datetime.date.today(), [], {}
    for page in range(3):
        s = soup(get(f'{base}/eventos?public_target=10389&page={page}'))
        for a in s.select('article.node-teaser-search'):
            link = a.select_one('h3 a[href], a[href]')
            if link:
                paths.setdefault(link['href'], None)
    for path in paths:
        s = soup(get(base + path))
        ds = [(datetime.datetime.strptime(d, '%d %B %Y').date(), h)
              for d, h in re.findall(r'(\d{1,2} [A-Z][a-z]+ 20\d\d)(?: (\d\d:\d\d))?', text(s.select_one('.infos')))]
        title = text(s.select_one('.field--name-title')) or meta(s, 'og:title')
        if not ds or not title:
            continue
        start, end = ds[0][0], max(ds[-1][0], ds[0][0])
        cats = [text(x) for x in s.select('.field--name-field-category .field__item')]
        body = text(max(s.select('.text-formatted'), key=lambda x: len(text(x)), default=None))
        lo = re.search(r'\b[mM]/(\d{1,2})\s*anos', body)
        if end < today or (end - start).days > MAX_DAYS or lo and int(lo.group(1)) >= 13 or 'senior' in norm(title):
            continue
        when = dict(start=f'{start}T12:00:00Z', end=f'{end}T12:00:00Z', time=ds[0][1] if start == end and ds[0][1] != '00:00' else '')
        if re.search(r'todos os sab', norm(title + ' ' + body)):
            when = on_days({start + datetime.timedelta(n): {''} for n in range((end - start).days + 1) if (start + datetime.timedelta(n)).weekday() == 5}, today)
            if not when:
                continue
        # The hour in the text is more reliable than the calendar's.
        hours = re.search(r'\b(\d{1,2}[hH]\d{2})\b', body[:160])
        if hours and start == end:
            when['time'] = hhmm(hours.group(1).lower())
        out.append(raw(url=base + path, title=title, venue=text(s.select_one('.field--name-field-location')) or 'Almada',
                       price='Gratuito' if 'Gratuito' in cats else '', tags=[c for c in cats if c not in ('Almada', 'Gratuito', 'Inscrição prévia', 'Exposições permanentes')],
                       desc=(body[:2800] + (' Com inscrição prévia.' if 'Inscrição prévia' in cats else '')).strip(),
                       img=meta(s, 'og:image'), cc='Almada', src='Câmara Municipal de Almada', id=slug_id('alm', path, title), family=True, **when))
    return out


# Odivelas: the same CMS as Matosinhos.
def odivelas():
    base, today, out = 'https://www.cm-odivelas.pt', datetime.date.today().isoformat(), []
    path, chosen, seen = '/descubra-odivelas/agenda-e-eventos/agenda-municipal/', picks(), {}
    for page in range(1, 4):
        h = get(base + path + 'todos-os-eventos' + (f'?events_list_58_page={page}' if page > 1 else ''))
        for li in soup(h).select('li.cell'):
            a = li.select_one('a.linl_overlay[href]')
            d = re.findall(r'(?:19|20)\d\d', text(li.select_one('.dates')))
            if a and (not d or int(d[-1]) >= int(today[:4])):
                seen[a['href']] = None
    for p in seen:
        e, ended = matosinhos_event(base + p, 'Câmara Municipal de Odivelas', today, 'Odivelas', 'odi')
        if not e or ended or (datetime.date.fromisoformat(e['end'][:10]) - datetime.date.fromisoformat(e['start'][:10])).days > MAX_DAYS:
            continue
        if re.search(r'\btem 1[4-9] anos', norm(e['desc'])):       # plays about teenagers
            continue
        if not e['family'] and base + p in chosen:
            e['family'] = e['pick'] = True
        name, _, sort = (x.strip(' "“”') for x in e['title'].partition('|'))
        e['title'] = name[:1] + name[1:].lower() if sum(map(str.isupper, name)) > .6 * sum(map(str.isalpha, name)) else name      # titles come all in capitals
        # The price field also explains discounts: only its first sentence, from the amount on.
        cost = re.split(r'\||\. | Descontos?:', e['price'])[0]
        e['price'] = re.sub(r'^Valor máximo da inscrição.*? de ', 'Até ', cost).strip()[:120]
        e['tags'] = [sort] if sort and sort != 'Inscrições' else []
        out.append(e)
    return out


# Sintra: the «Infantojuvenil» part of the cultural agenda.
def sintra():
    base, today, out = 'https://agendaculturaldesintra.pt', datetime.date.today(), []
    s = soup(get(base + '/'))
    tab = next((a for a in s.select('a[href^="#"]') if norm(text(a)) == 'infantojuvenil'), None)
    box = tab and s.find(id=tab['href'][1:])
    for a in dict.fromkeys(x['href'] for x in (box.select('a[href*="icagenda/"]') if box else [])):
        p = soup(get(base + a))
        for x in p(['script', 'style', 'nav', 'header', 'footer']):
            x.decompose()
        t = text(p.find('body'))
        ds = re.findall(r'20\d\d-\d\d-\d\d', t)
        title = text(p.find('h1') or p.find('h2'))
        m = re.search(r'Local (.+?) (Neste |No |Na |Um |Uma |A |O |Em |Os |As |Há )(.+?)(?: Todas as datas|$)', t)
        if not ds or not title or max(ds) < today.isoformat():
            continue
        out.append(raw(url=base + a, title=title, start=f'{min(ds)}T12:00:00Z', end=f'{max(ds)}T12:00:00Z',
                       venue=m.group(1) if m and len(m.group(1)) < 90 else 'Sintra', desc=(m.group(2) + m.group(3))[:2800] if m else '',
                       img=meta(p, 'og:image'), cc='Sintra', src='Agenda Cultural de Sintra', id=slug_id('sin', a, title), family=True))
    return out


SOURCES = [('Gaia', gaia), ('Maia', maia), ('Vila do Conde', vila_do_conde), ('Matosinhos', matosinhos),
           ('Lisboa', lisboa), ('Cascais', cascais), ('CCB', ccb), ('LU.CA', luca), ('Museu da Marioneta', marioneta),
           ('Gulbenkian', gulbenkian), ('Almada', almada), ('Odivelas', odivelas), ('Sintra', sintra), ('Estrelas & Ouriços', estrelas_ouricos)]


def read(source):
    name, fn = source
    t = time.monotonic()
    clock.end = t + BUDGET
    try:
        evs = fn()
        fam = [e for e in evs if e['family']]
        late = '; ran out of time, the rest was skipped' if time.monotonic() > clock.end else ''
        print(f'{name}: {len(evs)} events read, {len(fam)} for families, {time.monotonic() - t:.0f} s{late}', flush=True)
        return fam
    except Exception as e:      # one broken site must not stop the others
        print(f'{name}: FAILED ({type(e).__name__}: {e}); skipped this time', flush=True)
        return []


def main(dst):
    # All sources at once: each is a different site, still read one page at a time.
    with concurrent.futures.ThreadPoolExecutor(len(SOURCES)) as pool:
        out = [e for fam in pool.map(read, SOURCES) for e in fam]
    json.dump(out, open(dst, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main(sys.argv[1])
