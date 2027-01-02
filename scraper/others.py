"""Family events from the municipalities around Porto (Gaia, Maia, Vila do Conde, Matosinhos), from the
Lisbon area (Lisboa, some of its museums and theatres, Cascais, Almada, Odivelas, Sintra), from the regions in NEW and from the Estrelas & Ouriços magazine (facts only, see estrelas_ouricos).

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
          r'(?:destinatarios|publico.alvo|publico)\W{1,4}(?:[a-z]+ ){0,3}?(?:criancas|familias|bebes)|'
          r'colonias? de|\(vp\)|versao portuguesa|\bdos (?:\d|1[0-2]) aos \d{1,2} anos|\bas criancas\b|ferias (?:de natal|da pascoa|de verao|escolares|desportivas)|'
          r'\b(?:os|dos|aos) mais novos|para a infancia|familias com criancas|\bnas criancas\b|diversao para todas as idades|(?:publico|etaria|idades?): ?\d ?- ?\d{1,2} anos|'
          r'carrossel|carrosseis|pista de gelo|insuflave|comboio de natal')
# Names that are enough on their own. Christmas villages and town programmes rarely say «famílias», and a long programme
# may mention «seniores» once: the words in ADULT do not count against these, unless they are in the name itself.
TITLE = (r'^aldeia (?:de |do )?(?:pai )?natal|^aldeia presepio|vila natal|pista de (?:gelo|patinagem)|parada de natal|comboio (?:de natal|turistico|do patrimonio)|animacao de natal|'
         r'floresta encantada|^\w+ encantada$|\be natal(?: 20\d\d)?$|mar de natal|lugar do natal|nosso natal|vive o natal|natal com todos|^natal (?:em|no|na) (?!comercio)|festividades de natal|^boas festas em |'
         r'^de pequenino|para a infancia|marioneta')
ADULT = r'maiores de 1[2-8]|\bm/1[2-8]\b|\bsenior|estrangeiros|empresari'


def norm(s):
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower()
    return re.sub(r'\s+', ' ', s)


def slug_id(prefix, key, title):
    """Stable, URL-safe id: prefix + words of the title + a short hash of the source's own key."""
    words = re.sub(r'[^a-z0-9]+', '-', norm(title)).strip('-')[:60].strip('-')
    return f'{prefix}-{words}-{hashlib.sha1(key.encode()).hexdigest()[:6]}'


def titled(title):
    t = norm(title).strip(' "“”')
    return bool(re.search(TITLE, t)) and not re.search(ADULT, t)


def is_family(*texts):
    if titled(texts[0]):
        return True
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
            # A refusal can come as a tiny page with no error; say so, to tell it from an agenda with no events.
            if len(h) < 1500 and h.lstrip()[:1] == '<':
                print(f'tiny answer: {url} ({len(h)} characters): {re.sub(chr(10), " ", h)[:160]}', flush=True)
            time.sleep(DELAY)
            return h
        except urllib.error.HTTPError as e:
            if e.code == 404:
                print(f'not found: {url}', flush=True)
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


def dotted(t):
    """«10.30h» and «11.50 horas» → «10h30»: the full stop was read as the end of a number, which gave times such as 30:00."""
    return re.sub(r'\b([01]?\d|2[0-3])\.([0-5]\d)\s*h(?:oras?\b)?', r'\1h\2', t or '')


def hhmm(t):
    m = re.search(r'(\d{1,2})\s*[:h]\s*(\d{2})?', dotted(t))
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
    # The calendar page is empty without JavaScript, so we read every section (Christmas has its own, with a new address each year).
    home = get(VC)
    sections = dict.fromkeys(['seccao/toda-a-familia/'] + re.findall(r'href="/?(seccao/[^"#?]+)', home + get(VC + 'seccoes/')))
    queue = [x for u in sections for x in VC_EVENT.findall(get(VC + u))] + VC_EVENT.findall(home)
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
        title = meta(s, 'og:title') or text(blk(card, 'Title'))
        # The search description is often cut short; the page has the whole text.
        desc = max([meta(s, name='description')] + [text(x) for x in s.find_all(attrs={'data-bl-name': 'Text'})], key=len)
        # Not everything for families has the tag: «promete encantar miúdos e graúdos» counts too, except in exhibitions.
        if 'Toda a Família' not in tags and ('Exposição' in tags or not is_family(title, desc) or re.search(CMS_NOT, norm(title))):
            continue
        start, end = vc_dates(text(blk(card, 'Start')), text(blk(card, 'End')), '')
        if not start:
            continue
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


def matosinhos_event(url, src, today, cc='Matosinhos', prefix='mat', cats=None):
    """→ (raw event, has it ended?) or (None, None) when the page has no event. The page's categories are added to cats."""
    s = soup(get(url))
    box = s.find(class_='event_detail')
    start, end = (text(s.find('var', class_=c))[:10] for c in ('atc_date_start', 'atc_date_end'))
    title = text(s.find('var', class_='atc_title')) or meta(s, 'og:title')
    if box and not start:        # some councils show the dates but leave out the calendar button
        when = pt_range(re.sub(r"'(\d\d)\b", r'20\1', text(box.find(class_='dates'))))
        start, end = (d.isoformat() for d in when) if when else ('', '')
        ds = re.findall(r'(\d{4})/(\d\d)/(\d\d)', text(box.find(class_='dates')))       # «2026/11/28 a 2027/01/06»
        if ds:
            start, end = '-'.join(ds[0]), '-'.join(ds[-1])
    if box and cats is not None:
        cats += [text(x) for x in box.select('.categories span')]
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
    several = len(hours) <= 300 and len(set(re.findall(r'\d{1,2}(?:h\d{0,2}|:\d\d)', hours))) > 1
    desc = ' '.join(x for x in (summary if summary and summary not in body else '', body, f'Horário: {hours}' if varies and not several else '') if x)
    venue = field('location') or text(s.find('var', class_='atc_location'))
    return raw(
        url=url, title=title, start=start + 'T12:00:00Z', end=end + 'T12:00:00Z',
        venue='' if venue == 'Evento' else venue,  # «Evento» is the CMS's filler for "no place given"
        time='' if varies else hhmm(hours), hours=hours if several else '',
        price=price, desc=desc[:3000], img=meta(s, 'og:image'), cc=cc, src=src,
        id=slug_id(prefix, url, title),
        family=titled(title) or bool((is_family(title, summary, body) or re.search(MAT_FAMILY, info)) and not re.search(MAT_NOT + '|' + ADULT, info))), end < today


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
    t = dotted(t)
    times = {hhmm(x) for x in re.findall(r'\d{1,2}\s*h\s*\d{0,2}', t or '')}
    return times.pop() if len(times) == 1 else ''


def lisboa():
    today, seen, out, chosen = datetime.date.today().isoformat(), set(), [], picks()
    for tag in ('tags=familias&', 'tags=teg-familias&', 'tags=criancas&', 'tags=bebes&') + (('',) if chosen else ()):   # last, everything: for the ones chosen by hand
        for page in range(1, 16):
            got = json.loads(get(f'{LX}?{tag}per_page=50&page={page}') or '[]')
            for e in got:
                if e['id'] in seen:
                    continue
                seen.add(e['id'])
                aud = list(e.get('target_audience') or {})
                tags = list(e.get('tags_name_list') or {})
                pick = not {'familias', 'teg-familias', 'criancas', 'bebes'} & set(aud + tags)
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
        # Guessing from the whole text brought in adult courses: only what the page says about the public counts.
        who = re.search(r'publico.alvo ?: ?.{0,90}', norm(body))
        kids = who and re.search(r'famil|crianc', who.group(0)) or re.search(r'convida (?:as )?(?:criancas|familias)', norm(body))
        if 'infantil' not in norm(cats) and not kids or 'para adultos' in norm(title):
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
    more = {d: slots[d] - {''} for d in ds}
    several = sessions(more) if len(times) > 1 and all(more.values()) and (len(ds) <= 12 or len({tuple(sorted(t)) for t in more.values()}) == 1) else {}
    return dict(start=f'{ds[0]}T12:00:00Z', end=f'{ds[-1]}T12:00:00Z', time=times.pop() if len(times) == 1 else several.get('time', ''), hours=several.get('hours', ''),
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
    for aud, page in ((a, n) for a in (30876, 30875) for n in range(1, 4)):       # page 2 also brings page 1
        s = soup(get(f'https://gulbenkian.pt/agenda/?filter%5Bafter%5D={today}&filter%5Btax%5D%5Baudience%5D%5B%5D={aud}&page={page}'))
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
    # The public «Famílias», and the categories «Crianças» and «Crianças e Jovens»: many events only carry one of them.
    for key, page in ((k, n) for k in ('public_target=10389', 'field_category_target_id=10207', 'field_category_target_id=10958') for n in range(3)):
        s = soup(get(f'{base}/eventos?{key}&page={page}'))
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
        if end < today or (end - start).days > MAX_DAYS or lo and int(lo.group(1)) >= 13 or 'senior' in norm(title) or for_schools(body) or re.search(r'^plano nacional de cinema|esgotad', norm(title)):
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
    kids = {x['href'].split('?')[0] for x in (box.select('a[href*="icagenda/"]') if box else [])}
    for a in dict.fromkeys(x['href'].split('?')[0] for x in s.select('a[href*="icagenda/"]')):       # the other parts too: the museums' Christmas workshops are under «Exposições»
        p = soup(get(base + a))
        for x in p(['script', 'style', 'nav', 'header', 'footer']):
            x.decompose()
        t = text(p.find('body'))
        ds = re.findall(r'20\d\d-\d\d-\d\d', t)
        title = text(p.find('h1') or p.find('h2'))
        m = re.search(r'Local (.+?) (Neste |No |Na |Um |Uma |A |O |Em |Os |As |Há )(.+?)(?: Todas as datas|$)', t)
        if not ds or not title or max(ds) < today.isoformat():
            continue
        if a not in kids and (not is_family(title, t) or for_schools(t) or re.search(CMS_NOT, norm(title))):
            continue
        out.append(raw(url=base + a, title=title, start=f'{min(ds)}T12:00:00Z', end=f'{max(ds)}T12:00:00Z',
                       venue=m.group(1) if m and len(m.group(1)) < 90 else 'Sintra', desc=(m.group(2) + m.group(3))[:2800] if m else '',
                       img=meta(p, 'og:image'), cc='Sintra', src='Agenda Cultural de Sintra', id=slug_id('sin', a, title), family=True))
    return out


# ---------------------------------------------------------------- Setúbal, Braga and Aveiro
# Councils on the same CMS as Matosinhos. None reserves its contents from automatic reading (robots.txt checked on 23 Dec 2026).
CMS_NOT = MAT_NOT + r'|municipio em agenda|temporada do cineteatro|passagem de ano|reveillon(?!.*oficina)|dadivas de sangue|^agenda (?:municipal|cultural)|^programacao |boas festas e bom ano|^social \||esgotad|^candidaturas|^rastreio'
CMS_KIDS = r'crianc|infan[ct]|famil'
# Library and museum sessions for classes, not for families.
SCHOOLS = (r'\b(?:1|uma) turma\b|(?:para|a) (?:as )?(?:escolas|jardins de infancia|instituicoes de ensino)|publico escolar|grupos escolares|'
           r'publico.alvo:? *(?:creches?|pre.escolar|1.? ?(?:ciclo|ceb)|atl|escolas|alunos|comunidade escolar)|minimo de \d+ (?:e|participantes)')


def for_schools(t):
    t = norm(t)
    return bool(re.search(SCHOOLS, t)) and not re.search(r'publico.alvo:?[^|.]{0,60}famil|familias com criancas|pais e filhos', t)


def nice(t, desc=''):
    """Titles that come all in capitals → sentence case."""
    letters = [c for c in t if c.isalpha()]
    if letters and (sum(map(str.isupper, letters)) > .4 * len(letters) or re.search(r'(?:\b[A-ZÀ-Ú]{2,}\b[ ,]+){3}', t)):
        t = re.sub(r'\b\w+\b', lambda m: m.group(0).lower() if m.group(0).isupper() else m.group(0), t)
        for w in set(re.findall(r'\b[a-zà-ú]{4,}\b', t)):         # names: written with a capital, and never without, in the description
            if re.search(r'[a-zà-ú,] ' + w.capitalize() + r'\b', desc) and not re.search(r'\b' + w + r'\b', desc):
                t = re.sub(r'\b' + w + r'\b', w.capitalize(), t)
        t = re.sub(r'( com )([a-zà-ú]+ [a-zà-ú]+)$', lambda m: m.group(1) + m.group(2).title(), t)
        t = re.sub(r'(, de )(\w+(?: \w+)*)$', lambda m: m.group(1) + ' '.join(w if w in ('e', 'de', 'da', 'do') else w[:1].upper() + w[1:] for w in m.group(2).split()), t)
        t = re.sub(r'(^|[.:|–-] |[“"«])(\w)', lambda m: m.group(1) + m.group(2).upper(), t)
    return t.strip()


def cms(base, lists, cc, src, prefix, pages=12, kids=False, towns=None, seen=None):
    """Events for children and families in one of these sites. lists: pages with events; the ones with %d have several pages.
    kids: the list is only for children. towns: the list covers several towns; the event's category says which."""
    today, seen, out = datetime.date.today().isoformat(), set() if seen is None else seen, []
    for path in lists:
        for page in range(1, pages + 1 if '%d' in path else 2):
            h = get(base + (path % page if '%d' in path else path))
            urls = [u for u in dict.fromkeys(re.findall(r'href="(?:%s)?(/[^"#?]*/?evento(?:-\d+)?/[^"#?/]+)' % re.escape(base), h)) if u.rsplit('/', 1)[-1] not in seen]
            current = 0
            for u in urls:
                seen.add(u.rsplit('/', 1)[-1])
                cats = []
                e, ended = matosinhos_event(base + u, src, today, cc, prefix, cats)
                if not e or ended:
                    continue
                current += 1
                days = (datetime.date.fromisoformat(e['end'][:10]) - datetime.date.fromisoformat(e['start'][:10])).days
                info = norm(' '.join((e['title'], e['desc'])))
                if days > MAX_DAYS or re.search(CMS_NOT, norm(e['title'])) or not titled(e['title']) and re.search(r'\bseniores\b|\bm/1[2-8]\b|vencer a idade', info) or for_schools(e['desc']):
                    continue
                if towns:
                    town = [c for c in cats if c in towns]
                    if len(set(town)) != 1:
                        continue
                    e['cc'] = town[0]
                if re.match(r'exposicao|exibicao do filme|cinema', norm(e['title'])) and not re.search(r'crianc|infant', info):
                    continue
                e['title'] = nice(htmllib.unescape(e['title']).replace(' amp; ', ' & ').replace('#039;', "'"), e['desc'])
                if not e['time'] and e['start'] == e['end']:
                    e['time'] = weekly_hours(e['desc'])
                e['tags'] = [c.split('|')[-1].strip() for c in cats if c not in (towns or ()) and not c.startswith(('CIRA', 'AGENDA'))]
                e['family'] = e['family'] or kids or bool(re.search(CMS_KIDS, norm(' '.join(e['tags'] + [e['title']]))))
                out.append(e)
            if not current:
                break
    return out


def same_event(a, b):
    """The same event told by two sources: overlapping dates in the same town and nearly the same words in the title."""
    wa, wb = ({w for w in re.findall(r'[a-z]{4,}', norm(e['title']))} for e in (a, b))
    small = min(len(wa), len(wb))
    return a['cc'] == b['cc'] and a['start'][:10] <= b['end'][:10] and b['start'][:10] <= a['end'][:10] and bool(small) and len(wa & wb) >= max(1, .6 * small)


AMRS = ['Alcácer do Sal', 'Alcochete', 'Barreiro', 'Grândola', 'Moita', 'Montijo', 'Palmela', 'Santiago do Cacém', 'Seixal', 'Sesimbra', 'Setúbal', 'Sines']


def moita():
    return cms('https://www.cm-moita.pt', ['/conhecer/agenda-de-eventos?events_list_7_page=%d'], 'Moita', 'Câmara Municipal da Moita', 'moi')


def palmela():
    return cms('https://www.cm-palmela.pt', ['/viver/cultura/agenda-de-eventos?events_list_2_page=%d&paginating=true'], 'Palmela', 'Câmara Municipal de Palmela', 'pal', pages=1)


def montijo():
    return cms('https://www.mun-montijo.pt', ['/conhecer/o-que-fazer/eventos', '/viver/cultura/cinema-teatro-joaquim-d-almeida/programacao-75'], 'Montijo', 'Câmara Municipal do Montijo', 'mon')


def sesimbra():
    return cms('https://www.sesimbra.pt', ['/agenda-online'], 'Sesimbra', 'Câmara Municipal de Sesimbra', 'ses')


# «Acontece», the agenda of the association of municipalities of the Setúbal region: its list for children.
def acontece():
    got = cms('https://www.aconteceagenda.pt', [f'/listagem-infantil?events_list_32_page=%d&start_date={datetime.date.today()}'], '', 'Acontece (Região de Setúbal)', 'aco', kids=True, towns=AMRS, seen=(seen := set()))
    # The whole agenda, for the ones that are for families but are not in that list.
    got += [e for e in cms('https://www.aconteceagenda.pt', [f'/agenda-regional-35?events_list_35_page=%d&start_date={datetime.date.today()}'], '', 'Acontece (Região de Setúbal)', 'aco', towns=AMRS, seen=seen) if e['family']]
    out = []
    for e in got:
        if not any(same_event(e, o) for o in out):
            out.append(e)
    return out


def luisa_todi():
    out, today = [], datetime.date.today().isoformat()
    base = 'https://www.forumluisatodi.pt'
    for u in dict.fromkeys(re.findall(base + r'/espetaculo/[^"#?]+', get(base + '/pesquisa/categoria/criancas/'))):
        s = soup(get(u))
        for x in s.find_all('script', type='application/ld+json'):
            got = json.loads(x.string or '[]')
            for e in got if isinstance(got, list) else [got]:
                if e.get('@type') == 'Event' and e['endDate'][:10] >= today:
                    body = text(soup(htmllib.unescape(e.get('description') or '')).find() and soup(htmllib.unescape(e['description']).replace('\\n', ' ')))
                    out.append(raw(url=u, title=nice(htmllib.unescape(e['name'])), start=e['startDate'][:10] + 'T12:00:00Z', end=e['endDate'][:10] + 'T12:00:00Z',
                                   time=e['startDate'][11:16], venue='Fórum Municipal Luísa Todi', desc=body[:2800], img=e.get('image') or '', tags=['espetáculo'],
                                   cc='Setúbal', src='Fórum Luísa Todi', id=slug_id('flt', u, e['name']), family=True))
    return out


# The list shows ten events at most: it is read day by day, for the coming week and the weekends of the next two months.
def aveiro():
    today = datetime.date.today()
    days = [d for d in (today + datetime.timedelta(n) for n in range(63)) if d.weekday() > 4 or (d - today).days < 7]
    return cms('https://www.cm-aveiro.pt', [f'/visitantes/agenda-aveiro?events_calendar_list_7_day={d:%Y%m%d}' for d in days], 'Aveiro', 'Agenda Aveiro', 'ave')


def ilhavo():
    return cms('https://www.cm-ilhavo.pt', [f'/municipio/comunicacao/eventos?events_list_16_page=%d&start_date={datetime.date.today()}'], 'Ílhavo', 'Câmara Municipal de Ílhavo', 'ilh', pages=4)


def vagos():
    return cms('https://www.cm-vagos.pt', ['/municipio/comunicacao/agenda-proximos-eventos/todos-os-eventos?events_list_9_page=%d'], 'Vagos', 'Câmara Municipal de Vagos', 'vag', pages=2)


def famalicao():
    return cms('https://www.famalicao.pt', [f'/comunicacao/agenda?events_list_83_page=%d&paginating=true&start_date={datetime.date.today()}'], 'Famalicão', 'Agenda de Famalicão', 'fam', pages=7)


# Braga: the public library. The list says who each session is for; the same story time has one page per day.
def blcs():
    base, today, groups, out = 'https://www.blcs.pt/portal/', datetime.date.today(), {}, []
    for a in soup(get(base + 'eventos.aspx')).select('h4 a[href^="evento.aspx"]'):
        p = a.parent.find_next_sibling('p')
        m = re.match(r'(\d\d)-(\d\d)-(\d{4}) (\d\d:\d\d)\s*(.*)', text(p))
        if m and re.search(r'crianc|famil|bebe', norm(m.group(5))) and not re.match(r'(?:blcs )?pais ou', norm(m.group(5))):
            g = groups.setdefault(text(a), dict(url=base + a['href'], who=re.sub(r'^BLCS\s*', '', m.group(5)), slots={}))
            g['slots'].setdefault(datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1))), set()).add(m.group(4) if m.group(4) != '00:00' else '')
    for title, g in groups.items():
        # On school days, the sessions before half past four are for classes.
        slots = {d: {h for h in hs if d.weekday() > 4 or d.month in (7, 8) or (d.month, d.day) >= (12, 18) or (d.month, d.day) <= (1, 3) or h >= '16:30'} for d, hs in g['slots'].items()}
        when = on_days({d: hs for d, hs in slots.items() if hs}, today) if any(slots.values()) else None
        if not when:
            continue
        s = soup(get(g['url']))
        t = text(s.body)
        body = re.search(r'(?:Descrição|Sinopse)\s*:\s*(.*?)(?: Marcar Marcar| Marcar Tipo de Participante|$)', t)
        body = body.group(1) if body else ''
        if not body or for_schools(t[t.find('Destinat'):]):
            continue
        img = s.select_one('img[src*="images/eventos/"]')
        out.append(raw(url=g['url'], title=title, venue='Biblioteca Lúcio Craveiro da Silva', desc=f'{g["who"]}. {body}'[:2800],
                       price='Gratuito' if re.search(r'gratuit|entrada livre', norm(body)) else '', img=base + img['src'] if img else '',
                       cc='Braga', src='Biblioteca Lúcio Craveiro da Silva', id=slug_id('blc', title, title), family=True, **when))
    return out


def theatro_circo():
    today, out = datetime.date.today(), []
    for u in dict.fromkeys(re.findall(r'https://theatrocirco\.com/event/[^"#?]+', get('https://theatrocirco.com/event_tag/infantojuvenil-pt/'))):
        s = soup(get(u))
        top = s.select_one('.title-top')
        when = pt_range(re.sub(r'\([^)]*\)', '', text(top.select_one('.event-meta')))) if top else None
        if not when or when[1] < today:
            continue
        group = (when[1] - when[0]).days > 60      # a group that meets once a month: only its first day, while enrolment is open
        if group:
            if when[0] < today:
                continue
            when = (when[0], when[0])
        head = [text(x) for x in top.select('h1, h2')]
        info = [text(x) for x in top.select('.info-box > div:not(.bottom) > span')]
        body = ' '.join(text(x) for x in s.select('section.text p'))
        cost = re.search(r'[^·]*€|entrada (?:livre|gratuita)', text(top.select_one('.bottom')), re.I)
        hours = info[0] if info and re.search(r'\d\s*h|:\d\d', info[0]) else ''
        if re.search(r'(?:exclusiv\w+|apenas|so) para escolas', norm(hours + ' ' + body)):
            continue
        # «Sex 10h30 (escolas) · Sáb 15h (público geral)»: only the days open to everybody.
        if 'escolas' in norm(hours):
            hours = ' · '.join(x.strip() for x in hours.split('·') if 'escolas' not in norm(x))
            wd = {'sab': 5, 'dom': 6}.get(norm(hours)[:3])
            days = [when[0] + datetime.timedelta(n) for n in range((when[1] - when[0]).days + 1)]
            days = [d for d in days if d.weekday() == wd and d >= today]
            if not days:
                continue
            when = (days[0], days[-1])
            hours = hours.replace(' (público geral)', '')
        img = meta(s, 'og:image')
        out.append(raw(url=u, title=head[0] + (f' – {head[1]}' if len(head) > 1 and len(head[0]) < 12 else ''), start=f'{when[0]}T12:00:00Z', end=f'{when[1]}T12:00:00Z',
                       time=weekly_hours(hours), venue='Theatro Circo', desc=' '.join(x for x in ('Esta é a primeira de várias sessões.' if group else '', body[:2600], f'Horário: {hours}' if hours else '') if x),
                       price=cost.group(0).strip() if cost else '', tags=[x.strip() for x in text(top.select_one('.event-meta')).split('→')[-1].split(',') if x.strip() != 'Infantojuvenil'],
                       img=img, cc='Braga', src='Theatro Circo', id=slug_id('tci', u, head[0]), family=True))
    return out


# gnration (Braga): only the sessions of its education service that are for children or families.
def gnration():
    today, out = datetime.date.today(), []
    for c in soup(get('https://www.gnration.pt/type/servico-educativo/')).select('.card'):
        a, when = c.select_one('a[href*="/event/"]'), pt_range(text(c.select_one('.card__date')))
        if not a or not when or when[1] < today:
            continue
        s, price, title = soup(get(a['href'])), text(c.select_one('.card__price')), text(c.select_one('.card__title'))
        art = s.select_one('article')
        for x in art(['form', 'ul', 'script', 'style']):
            x.decompose()
        body = ' '.join(text(x) for x in art.select('p') if len(text(x)) > 60)
        info = norm(' '.join((title, price, body)))
        if not re.search(r'crianc|familias|jovens (?:entre|dos)', info) or re.search(r'\bm/1[2-8]\b', norm(text(art))) or for_schools(body):
            continue
        img = art.select_one('img[src*="/uploads/"]')
        out.append(raw(url=a['href'], title=title[:1].upper() + title[1:], start=f'{when[0]}T12:00:00Z', end=f'{when[1]}T12:00:00Z', time=hhmm(text(c.select_one('.card__hour'))),
                       venue='gnration', desc=body[:2800], price=re.sub(r'\beur\b', '€', price).split(', mediante')[0], tags=[text(c.select_one('.card__category')).split('/')[-1].strip()],
                       img=img['src'] if img else '', cc='Braga', src='gnration', id=slug_id('gnr', a['href'], title), family=True))
    return out


def teatro_aveirense():
    base, today, out = 'https://www.teatroaveirense.pt', datetime.date.today(), []
    for u in dict.fromkeys(re.findall(r'href="(/pt/evento/[^"#?]+)', get(base + '/pt/programacao/'))):
        m = soup(get(base + u)).select_one('main')
        if not m or not m.select_one('h1'):
            continue
        title, body, sheet = text(m.select_one('h1')), text(m.select_one('.texto div')), text(m.select_one('.ficha_tecnica'))
        hours = [text(x) for x in m.select('.horarios li')]
        info = norm(' '.join((title, body, sheet, *hours)))
        if not re.search(r'crianc|para a infancia|para (?:toda a familia|familias)|publico familiar|bebes|maiores de (?:[1-5] anos|\d+ meses)', info) or re.search(r'maiores de 1[2-8]', info):
            continue
        slots = {}
        for h in hours:
            r = pt_range(h)
            if r and not re.search(r'escol', norm(h)):
                for n in range((r[1] - r[0]).days + 1):
                    slots.setdefault(r[0] + datetime.timedelta(n), set()).update(hhmm(x) for x in re.findall(r'\b\d{1,2}h\d{0,2}\b', h) or [''])
        when = on_days(slots, today) if slots else None
        if not when or for_schools(body + ' ' + sheet) or not any(d.weekday() > 4 for d in slots if d >= today):      # weekdays only: sessions for schools
            continue
        price = re.search(r'Pre[çc]o\w*:?\s*(\d+(?:,\d+)?\s*€)', sheet)
        room = re.search(r'— (.+)$', hours[0])
        img = m.select_one('.img_wrap img')
        out.append(raw(url=base + u, title=title, venue='Teatro Aveirense' + (f' – {room.group(1)}' if room else ''), desc=f'{body[:2500]} {sheet[:120] if sheet.startswith("Maiores") else ""}'.strip(),
                       price=price.group(1) if price else 'Gratuito' if re.search(r'entrada (?:livre|gratuita)', info) else '', tags=[text(x).replace('Categoria ', '') for x in m.select('.categoria-item')],
                       img=base + img['src'] if img else '', cc='Aveiro', src='Teatro Aveirense', id=slug_id('tav', u, title), family=True, **when))
    return out


def agueda():
    return cms('https://www.cm-agueda.pt', ['/viver/comunicacao/eventos-agueda'], 'Águeda', 'Câmara Municipal de Águeda', 'agu')


# Barcelos: its agenda has a card per event; dates without a year are in the current one.
def barcelos():
    base, today, out, seen = 'https://agenda.barcelos.pt', datetime.date.today(), [], set()

    def day(t):
        m = re.search(r'(\d{1,2}) ' + MONTHS + r'\.?(?: (\d{4}))?', norm(t))
        return datetime.date(int(m.group(3) or today.year), MON[m.group(2)], int(m.group(1))) if m else None
    for page in range(1, 6):
        cards = [c for c in soup(get(f'{base}/eventos?page={page}')).select('div[data-key]') if c['data-key'] not in seen]
        for c in cards:
            seen.add(c['data-key'])
            a, kind, title = c.select_one('.copy a[href]'), text(c.select_one('figcaption')), text(c.select_one('h2'))
            line = text(c.select_one('.copy p')).replace('Esgotado', '').strip(' •')
            parts = [x.strip() for x in line.split('•')]
            ds = [d for d in map(day, parts) if d]
            if not a or not ds or max(ds) < today or (max(ds) - min(ds)).days > MAX_DAYS or 'Esgotado' in text(c):
                continue
            s = soup(get(base + a['href']))
            for x in s(['script', 'style', 'form', 'nav', 'footer']):
                x.decompose()
            t = text(s.body)
            body = t.split(parts[-1], 1)[-1].strip(' •') if parts[-1] in t else ''
            body = re.split(r' (?:Partilhar|Adicionar ao|Eventos relacionados|Outros eventos)', body)[0]
            info = norm(' '.join((kind, title, body)))
            if re.search(CMS_NOT, norm(title)) or not (is_family(title, kind, body) or re.search(CMS_KIDS, norm(kind + ' ' + title))) or re.search(r'\bm/1[2-8]\b', info):
                continue
            time_ = next((hhmm(p.split()[-1]) for p in parts if re.fullmatch(r'\d{1,2}h\d{0,2}', p)), '')
            img = c.select_one('img')
            out.append(raw(url=base + a['href'], title=nice(title), start=f'{min(ds)}T12:00:00Z', end=f'{max(ds)}T12:00:00Z', time=time_, venue=parts[-1], desc=body[:2800],
                           tags=[kind], img=base + img['src'] if img else '', cc='Barcelos', src='Agenda Barcelos', id=slug_id('bar', c['data-key'], title), family=True))
        if not cards:
            break
    return out


# ---------------------------------------------------------------- Two venues in Porto that announce earlier than the Agenda Porto
# run.py joins these with the Agenda Porto's own entry when both have the event (join_venues).
def sessions(slots):
    """{date: {times}} → the first time and «10h00 + 11h30», when they are the same on every day."""
    every = {tuple(sorted(t)) for t in slots.values()}
    if len(every) == 1:
        times = every.pop()
        return dict(time=times[0], hours=' + '.join(t.replace(':', 'h') for t in times) if len(times) > 1 else '')
    return dict(time='', hours=' · '.join(f"{d.day}/{d.month}: {' + '.join(t.replace(':', 'h') for t in sorted(slots[d]))}" for d in sorted(slots)))


# Casa da Música. Its terms allow non-commercial use with the source and a link: facts, picture and link, never the texts.
CDM = 'https://casadamusica.com/agenda/'


def casa_da_musica():
    today = datetime.date.today()
    last, found = today + datetime.timedelta(days=MAX_DAYS), {}

    def cards(url):
        for c in soup(get(url)).select('[itemtype="https://schema.org/Event"]'):
            a, when = c.select_one('[itemprop=name]'), c.select_one('time')
            if a and when:
                yield c, a, datetime.datetime.fromisoformat(when['datetime'])
    # What the venue files under «Música para Famílias», and the activities of its education service.
    music = {text(a) for _, a, _ in cards(CDM + '?' + urllib.parse.urlencode({'filter[tax][musical_styles][]': 609}))}
    for page in range(1, 25):
        got = list(cards(f'{CDM}page/{page}/'))
        for c, a, when in got:
            sub = text(c.select_one('.uppercase.mt-xs')) if c.select_one('.uppercase.mt-xs') else ''
            if today <= when.date() <= last and (text(a) in music or 'casa educa' in sub.lower()):
                g = found.setdefault(text(a), dict(c=c, url=a['href'], sub=sub, slots={}))
                g['slots'].setdefault(when.date(), set()).add(when.strftime('%H:%M'))
        if not got or got[-1][2].date() > last:
            break
    out = []
    for title, g in found.items():
        page = text(soup(get(g['url'])))
        m = re.search(r'P[ÚU]BLICO ALVO\s*(.{4,90}?(?:anos\)?|$))', page)
        public = m.group(1).strip() if m else ''
        lo = re.search(r'>\s*(\d+)', public)
        if title not in music and not re.match(r'fam[ií]lias', public, re.I) or lo and int(lo.group(1)) >= 12:
            continue
        cost = re.findall(r'\d+,\d\d', text(g['c'].select_one('.whitespace-nowrap.text-base')) if g['c'].select_one('.whitespace-nowrap.text-base') else '')
        price = ' – '.join(f'{c} €' for c in cost)
        # The list only shows the child's price, 0,50 €, but nobody goes in without an adult.
        two = re.search(r'€ ?([\d,]+) Criança até (\d+) anos € ?([\d,]+) Adulto', page)
        if two:
            eur = lambda x: f"{float(x.replace(',', '.')):.2f} €".replace('.', ',')
            price = f'{eur(two.group(3))} adulto, {eur(two.group(1))} criança até aos {two.group(2)} anos'
        img, when = g['c'].find('img'), on_days(g['slots'], today)
        out.append(raw(url=g['url'], title=title, venue='Casa da Música', address='Av. da Boavista, 604-610', price=price, pmin=float(two.group(3).replace(',', '.')) if two else None,
                       desc=' '.join(x for x in (f'Público: {public}.' if public else '', 'Descrição e bilhetes na página da Casa da Música.') if x),
                       tags=['oficina'] if 'oficina' in g['sub'].lower() else ['concerto'], img=img.get('src', '') if img else '',
                       cc='Porto', src='Casa da Música', id=slug_id('csm', title, title), family=True, **{**when, **sessions(g['slots'])}))
    return out


# Batalha Centro de Cinema: the calendar has every film; each film's page says if it belongs to «Sessões para Famílias».
BATALHA = 'https://www.batalhacentrodecinema.pt/'


def batalha():
    today, found = datetime.date.today(), {}

    def part(x, name):
        x = x.find(attrs={'data-bl-name': name}) if x else None
        return text(x) if x else ''
    for c in soup(get(BATALHA + 'calendario/')).find_all(attrs={'data-bl-name': 'Card. Card Viewing'}):
        a, hour = c.find('a', href=True), part(c, 'hour')
        m = re.match(r'(\d{1,2}) ([A-Za-z]{3})', part(c, 'Start'))
        # Family sessions are in the morning or afternoon.
        if not a or not m or m.group(2).lower() not in MON or part(c, 'Tag') != 'Filme' or not '08:00' <= hour < '18:00':
            continue
        month = MON[m.group(2).lower()]
        d = datetime.date(today.year + (month < today.month - 2), month, int(m.group(1)))
        g = found.setdefault(a['href'], dict(c=c, title=part(c, 'Titulo'), by=part(c, 'Directors film'), slots={}))
        g['slots'].setdefault(d, set()).add(hour)
    out = []
    for path, g in found.items():
        when = on_days(g['slots'], today)
        s = when and soup(get(BATALHA + path))
        if not s or 'Programa: Sessões para Famílias' not in text(s):
            continue
        age = part(s, 'Age restriction').replace('Classificação etária', '').strip()
        img, body = g['c'].find('img'), re.sub(r' ([,.;:])', r'\1', max((t for t in (text(p) for p in s.find_all('p')) if len(t) > 120), key=len, default=''))
        out.append(raw(url=BATALHA + path, title=g['title'], subtitle=f"Sessões para Famílias · {g['by']}" if g['by'] else 'Sessões para Famílias',
                       venue='Batalha Centro de Cinema', address='Praça da Batalha, 47', desc=' '.join(x for x in (body[:2600], f'Classificação: {age}.' if age else '') if x),
                       tags=['cinema'], img=(img.get('data-src') or '') if img else '', cc='Porto', src='Batalha Centro de Cinema',
                       id=slug_id('bat', path, g['title']), family=True, **{**when, **sessions(g['slots'])}))
    return out


# ---------------------------------------------------------------- Councils and venues around Porto (robots.txt checked on 26 Dec 2026)
# Loures, Lousada and Mafra refuse the connection; Ticketline's terms forbid automatic reading. None of them is read.
def in_window(when, today):
    return when and when[1] >= today and (when[1] - when[0]).days <= MAX_DAYS


def no_year(t, today):
    """«20 Dezembro» → this year, or next year only when this year's date was more than 60 days ago."""
    for y in (today.year - 1, today.year, today.year + 1):
        w = pt_range(f'{t} {y}')
        if w and (today - w[1]).days < 60:
            return w


def span(when):
    return dict(start=f'{when[0]}T12:00:00Z', end=f'{when[1]}T12:00:00Z')


# Póvoa de Varzim: one request has the 100 newest events; the page of each family event says where. The site asks for 15 s between pages.
def povoa():
    today, out = datetime.date.today(), []
    for e in json.loads(get('https://www.cm-pvarzim.pt/wp-json/wp/v2/event?per_page=100') or '[]'):
        m = e['meta']
        try:
            when = [datetime.date.fromisoformat(m[k]) for k in ('_event_start_date', '_event_end_date')]
        except (KeyError, TypeError, ValueError):
            continue
        title, body = text(soup(e['title']['rendered'])), text(soup(e['content']['rendered']))
        intro = text(soup(e['excerpt']['rendered']))
        if not in_window(when, today) or not is_family(title, intro, body) or for_schools(body) or re.search(CMS_NOT + '|apoio a alunos|professores|docentes|parentalidade', norm(title)):
            continue
        time.sleep(15)
        place = soup(get(e['link'])).select_one('.entry-field-location')
        hours = m.get('event_schedule') or ''
        out.append(raw(url=e['link'], title=title, venue=re.sub(r'^Local\s*', '', text(place)), time=weekly_hours(hours),
                       price='Gratuito' if re.search(r'(?:entrada|participacao) (?:e )?(?:livre|gratuita)', norm(body)) else '',
                       desc=' '.join(x for x in (intro if intro[:60] not in body else '', body[:2800]) if x),
                       img=(e.get('yoast_head_json') or {}).get('og_image', [{}])[0].get('url', ''), cc='Póvoa de Varzim',
                       src='Câmara Municipal da Póvoa de Varzim', id=slug_id('pov', e['link'], title), family=True, **span(when)))
    return out


# Gondomar: the dates have no year («20 Dezembro», «5 a 8 Janeiro»).
def gondomar():
    today, out = datetime.date.today(), []
    urls = dict.fromkeys(re.findall(r'href="(https://www\.cm-gondomar\.pt/eventos/[^"/]+/)"', get('https://www.cm-gondomar.pt/eventos/')))
    for u in list(urls)[:30]:
        s = soup(get(u))
        rows = {text(d.select_one('.labelTitle')).lower(): text(d.select_one('.value')) for d in s.select('.event-details .detail') if d.select_one('.value')}
        title, body = text(s.select_one('.event .title-001')), text(s.select_one('.event .content-002'))
        when = no_year(rows.get('data', ''), today)
        if not in_window(when, today) or not title or not is_family(title, body) or for_schools(body) or re.search(CMS_NOT, norm(title)):
            continue
        price = rows.get('entrada', '')
        out.append(raw(url=u, title=title, venue=rows.get('local', ''), time=hhmm(rows.get('hora') or rows.get('horário') or ''),
                       price='Entrada livre' if 'livre' in price.lower() else price, desc=body[:3000], img=meta(s, 'og:image'), cc='Gondomar',
                       src='Câmara Municipal de Gondomar', id=slug_id('gon', u, title), family=True, **span(when)))
    return out


# Centro Cultural de Paredes: what the venue files under «Famílias».
def paredes():
    today, out = datetime.date.today(), []
    for c in soup(get('https://www.ccparedes.pt/agenda/')).select('a.agenda-card'):
        kind, by = text(c.select_one('.agenda-card__tipo')), text(c.select_one('.agenda-card__subtitulo'))
        cells = [text(x) for x in c.select('.agenda-card__meta div')]
        m = re.match(r'(?:(\d\d)\.(\d\d)(?:\.(\d{4}))?\s*[—–-]\s*)?(\d\d)\.(\d\d)\.(\d{4})', cells[0] if cells else '')
        if not m or not re.search('Famílias|Serviço Educativo', kind):
            continue
        end = datetime.date(int(m.group(6)), int(m.group(5)), int(m.group(4)))
        when = (datetime.date(int(m.group(3) or end.year), int(m.group(2)), int(m.group(1))) if m.group(1) else end, end)
        if not in_window(when, today):
            continue
        s, title = soup(get(c['href'])), text(c.select_one('.agenda-card__titulo'))
        bits = [text(x) for x in s.select('.elementor-widget-text-editor')]
        price = next((m.group(1).strip() for m in (re.match(r'Bilhetes: ((?:[^€]{0,20}€(?: (?:crianças|adultos))?(?: / )?)+)', b) for b in bits) if m), '')
        adult = re.search(r'(\d+) ?€ adultos', price)        # nobody goes in without an adult
        age = next((b for b in bits if re.fullmatch(r'M/ ?\d+', b)), '')
        body = ' '.join(b for b in bits if len(b) > 150 and 'cookies' not in b.lower())
        if when[0] < end and re.search(r'exclusivamente ao publico escolar', norm(body)):     # the first day is for families, the others for schools
            when = (when[0], when[0]) if when[0] >= today else None
        if not when:
            continue
        out.append(raw(url=c['href'], title=nice(title), subtitle=by, venue='Centro Cultural de Paredes', time=hhmm(cells[1]) if len(cells) > 1 else '',
                       price=price, pmin=float(adult.group(1)) if adult else None, tags=['espetáculo'], desc=' '.join(x for x in (body[:2800], f'Classificação: {age}.' if age else '') if x),
                       img=meta(s, 'og:image'), cc='Paredes', src='Centro Cultural de Paredes', id=slug_id('par', c['href'], title), family=True, **span(when)))
    return out


def espinho():
    base, today, out = 'https://portal.cm-espinho.pt', datetime.date.today(), []
    for u in list(dict.fromkeys(re.findall(r'href="(/pt/eventos/[^"/]+/)"', get(base + '/pt/eventos/'))))[:30]:
        s = soup(get(base + u))
        rows = {}
        for c in s.select('.detail-event-infomation .col-event-information'):
            bits = [text(x) for x in c.find_all('span', recursive=False)]
            if len(bits) == 2:
                rows[bits[0].rstrip(': ').lower()] = bits[1]
        title, body = text(s.select_one('h1.main-title-content')), text(s.select_one('.full-text-detail'))
        rows = {k: '' if v == '-' else v for k, v in rows.items()}
        tags = [text(t) for t in s.select('.top-info-media .theme-tag')]
        when = pt_range(rows.get('data', '').replace(' - ', ' a '))
        if not in_window(when, today) or re.search(r'cancelad|adiad', norm(title + ' ' + body[:200])) or re.search(CMS_NOT, norm(title)):
            continue
        if not is_family(title, body) and not re.search(r'infantil|pre.?.escolar', norm(' '.join(tags))) or for_schools(body):
            continue
        out.append(raw(url=base + u, title=title, venue=rows.get('local', ''), price=rows.get('preço', ''), time=hhmm(rows.get('hora', '')) if when[0] == when[1] else '',
                       tags=tags, desc=' '.join(x for x in (body[:2800], f"Sessões: {rows['sessões']}." if rows.get('sessões') else '') if x),
                       img=meta(s, 'og:image'), cc='Espinho', src='Câmara Municipal de Espinho', id=slug_id('esp', u, title), family=True, **span(when)))
    return out


# São João da Madeira asks for 5 s between pages.
def sao_joao_da_madeira():
    base, today, out = 'https://www.cm-sjm.pt/', datetime.date.today(), []
    for c in soup(get(base + 'pt/agenda')).select('article.agenda-item'):
        a, days = c.select_one('h3 a'), [x['datetime'][:10] for x in c.select('time[datetime]')]
        if not a or not days:
            continue
        when = [datetime.date.fromisoformat(d) for d in (days[0], days[-1])]
        title = text(a)
        if not in_window(when, today) or re.search(CMS_NOT, norm(title)):
            continue
        time.sleep(5)
        body = text(soup(get(base + a['href'])).select_one('.activity--detail--box .title'))
        venue, img = text(c.select_one('h4')), c.find('img')
        body = body[len(venue):].strip() if venue and body.startswith(venue) else body
        if not is_family(title, body) or for_schools(body):
            continue
        out.append(raw(url=base + a['href'], title=title.replace(' | ', ': '), venue=venue, desc=body[:3000], img=base + img['src'] if img else '',
                       cc='São João da Madeira', src='Câmara Municipal de São João da Madeira', id=slug_id('sjm', a['href'], title), family=True, **span(when)))
    return out


# Cineteatro António Lamoso: the list has no descriptions, so only titles that speak for themselves are kept.
def feira():
    today, out = datetime.date.today(), []
    for c in soup(get('https://cineteatro.cm-feira.pt/')).select('article.entry'):
        title, img = text(c.find('h2')), c.find('img')
        m = re.search(r'(\d{1,2} \w{3} \d{4}) \| (\d\dh\d\d)', text(c.select_one('.tags')))
        when = m and pt_range(m.group(1))
        if not in_window(when, today) or hhmm(m.group(2)) >= '18:00' or not (is_family(title) or re.search(r'magic|crianc|marionet|conto', norm(title))):
            continue
        name, _, by = title.partition(' | ')
        if by.count(' | '):       # «cycle | title | company»
            name, _, by = by.partition(' | ')
        buy = c.select_one('a[href*="bol.pt"]')
        out.append(raw(url='https://cineteatro.cm-feira.pt/', more=buy['href'] if buy else '', title=name, subtitle=by, venue='Cineteatro António Lamoso',
                       time=hhmm(m.group(2)), tags=['espetáculo'], desc='Bilhetes e informações no site do Cineteatro António Lamoso.', img=img.get('src', '') if img else '', cc='Santa Maria da Feira',
                       src='Cineteatro António Lamoso', id=slug_id('fei', title, name), family=True, **span(when)))
    return out


# Balleteatro: the workshops of its education service that say they are for children.
def balleteatro():
    base, today, out = 'https://www.balleteatro.pt', datetime.date.today(), []
    for c in soup(get(base + '/agenda/')).select('.agenda__item'):
        a, info = c.find('a', href=True), [text(x) for x in c.select('.item__info__where > span')]
        if not a or not c.select_one('.category.servico-educativo') or len(info) != 3:
            continue
        when = no_year(info[0], today)
        s = in_window(when, today) and soup(get(base + a['href']))
        body = text(s.select_one('.description')) if s else ''
        ages = re.search(r'Destinatários: (\d+) ?[-–a] ?(\d+) anos', text(s)) if s else None
        if not (ages and int(ages.group(1)) < 12):
            continue
        what, img = [text(x) for x in c.select('.item__info__what > span')], c.find('img')
        price = re.search(r'Valor da Inscrição\s*:?\s*(\d+ ?€)', text(s))
        out.append(raw(url=base + a['href'], title=what[0], subtitle=what[1] if len(what) > 1 else '', venue=info[2], time=hhmm(info[1]),
                       price=price.group(1) if price else '', tags=['oficina'], desc=f'Idade: dos {ages.group(1)} aos {ages.group(2)} anos. {body[:2700]}',
                       img=base + img['src'] if img else '', cc='Porto', src='Balleteatro', id=slug_id('bal', a['href'], what[0]), family=True, **span(when)))
    return out


# ---------------------------------------------------------------- Viana do Castelo and Coimbra
def viana():
    out, seen = [], set()
    for e in cms('https://www.cm-viana-castelo.pt', ['/areas-de-atividade/comunicacao/agenda-de-eventos?events_list_84_page=%d&paginating=true'],
                 'Viana do Castelo', 'Câmara Municipal de Viana do Castelo', 'via'):
        # The library's story time does not say that it is for children.
        e['family'] = e['family'] or bool(re.search(r'sabado com historias|\bkids\b', norm(e['title'])))
        # «Biblioteca Municipal … - Alameda 5 de Outubro, 4900-515 Viana do Castelo»
        e['venue'], _, e['address'] = (x.strip() for x in re.sub(r'\s*(?:\||\s[-–]|,)\s*(?=(?:Rua|R\.|Praça|Largo|Alameda|Av\.|Avenida|Estr\.|\d{4}-\d{3})(?:\s|$))', '\0', e['venue'], count=1).partition('\0'))
        if not re.search(r'\d|gratuit|livre', norm(e['price'])):    # «Bilhetes à venda: …»
            e['price'] = ''
        key = (e['title'], e['start'], e['venue'])
        if key not in seen:                                 # some are published twice
            seen.add(key)
            out.append(e)
    return out


def arcos():
    return cms('https://www.cmav.pt', ['/informar/agenda-de-eventos/agenda-cultural?events_list_38_page=%d&paginating=true'],
               'Arcos de Valdevez', 'Câmara Municipal de Arcos de Valdevez', 'arc')


# Valença: its list of events has no dates, so this opens the recent ones whose address sounds like children, families or the holidays.
def valenca():
    today, out = datetime.date.today(), []
    found = re.findall(r'<loc><!\[CDATA\[(.*?)\]\].*?<lastmod><!\[CDATA\[(.{10})', get('https://cm-valenca.pt/event-sitemap.xml'), re.S)
    since = (today - datetime.timedelta(days=150)).isoformat()
    for u in [u for u, day in found if day >= since and re.search(r'cont[oa]|historia|crianc|infant|famil|natal|carnaval|pascoa|brinc|ferias|teatro|magia|duende|atl-', u.rsplit('/', 2)[1])][:30]:
        s = soup(get(u))
        box = s.select_one('.event-single_content')
        cells = [text(c) for c in box.select('tr:nth-of-type(2) td')] if box else []
        if len(cells) < 3:
            continue
        title, body = text(box.select_one('h2')), text(box).split('Info Adicional', 1)[-1].strip()
        when = span_of(cells[0])
        if not in_window(when, today) or re.search(CMS_NOT, norm(title)) or not (is_family(title, body) or re.search(CMS_KIDS + r'|sessao de conto|hora do conto|duende|\batl\b', norm(title))) or for_schools(body):
            continue
        out.append(raw(url=u, title=title, venue=cells[2], time=hhmm(cells[1]), desc=body[:3000], img=meta(s, 'og:image'), cc='Valença',
                       src='Câmara Municipal de Valença', id=slug_id('val', u, title), family=True, **span(when)))
    return out


def span_of(t):
    """«16 de Dezembro, 2026 - 30 de Dezembro, 2026»."""
    ds = [w[0] for w in map(pt_range, re.findall(r'\d{1,2} de [^\W\d]+,? \d{4}', (t or '').replace(',', ''))) if w]
    return (min(ds), max(ds)) if ds else None


def cantanhede():
    base, today, out = 'https://www.cm-cantanhede.pt/mcsite/', datetime.date.today(), []
    for c in soup(get(base + 'eventos')).select('.event-block-two'):
        a = c.select_one('h3 a')
        when = pt_range(text(c.select_one('[id$=lblDtEvento]')))
        if not a or not in_window(when, today):
            continue
        s = soup(get(base + a['href']))
        body, kind, title = text(s.select_one('[id$=lblDetalhe]')), text(s.select_one('.cat-info')), text(a)
        body = body.replace('bens essenciais para famílias', 'bens essenciais')
        if re.search(CMS_NOT, norm(title)) or not (is_family(title, kind, body) or re.search(CMS_KIDS, norm(kind + ' ' + title))) or for_schools(body):
            continue
        img = c.select_one('img')
        out.append(raw(url=base + a['href'], title=title, venue=text(c.select_one('[id$=lblLocal]')).replace(' ,', ','), time=hhmm(text(c.select_one('[id$=lblHora]'))),
                       price='Gratuito' if re.search(r'(?:entrada|acesso|participacao) (?:e )?(?:livre|gratuit[ao])', norm(body)) else '',
                       desc=body[:3000], img=base + img['src'] if img else '', tags=[kind] if kind else [], cc='Cantanhede', src='Câmara Municipal de Cantanhede',
                       id=slug_id('can', a['href'], title), family=True, **span(when)))
    return out


# Coimbra has two agendas. «Coimbragenda», of the council: one request with every event.
COIMBRA_NOT = r"^coimbra natal|^animacao estende|^musica no natal|^concertos no patrimonio|^programacao"


def coimbragenda():
    base, today, out = 'https://www.coimbragenda.pt', datetime.date.today(), []
    for e in json.loads(get(base + '/api/public/events') or '[]'):
        o = next(iter(e.get('langObj') or []), {})
        try:
            when = [datetime.date.fromisoformat(e[k][:10]) for k in ('startDate', 'endDate')]
        except (KeyError, TypeError, ValueError):
            continue
        if not e.get('active') or e.get('isDeleted') or not in_window(when, today):
            continue
        title, body, who, cost = (re.sub(r'\s+', ' ', text(soup(o.get(k) or ''))).strip() for k in ('title', 'description', 'ageInfo', 'priceInfo'))
        kinds = [c['codename'] for c in e.get('categories') or []]
        kids = 'Infantil' in kinds or re.search(CMS_KIDS, norm(who))
        # «Crianças do pré-escolar e grupos de ATL»: visits for classes.
        classes = re.search(r'pre.escolar|1.? ?.? ?ciclo|\batl\b|escolar|so grupos|apenas grupos', norm(who + ' ' + cost + ' ' + body[:300])) and 'famil' not in norm(who + ' ' + body)
        if re.search(COIMBRA_NOT + '|' + CMS_NOT, norm(title)) or re.search(ADULT, norm(who + ' ' + title)) or not (kids or is_family(title, body)) or classes or for_schools(body):
            continue
        # The sessions sometimes come where the price should be.
        hours = cost if re.search(r'sess(?:ao|oes)', norm(cost)) and re.search(r'\d ?h', cost) else ''
        clock_ = f"{e['startTime'] // 3600000:02d}:{e['startTime'] // 60000 % 60:02d}" if e.get('startTime') and when[0] == when[1] else ''
        pic = e.get('image') or {}
        out.append(raw(url=f"{base}/event/{e['slug']}", title=title, venue=e.get('location') or ('Convento São Francisco' if 'Convento São Francisco' in kinds else ''),
                       time='' if hours else clock_, hours=re.sub(r'^Sess\S+ ', '', hours), price='' if hours else cost[:120], desc=' '.join(x for x in (body[:2800], who) if x),
                       tags=[k for k in kinds if k != 'Convento São Francisco'], img=f"{base}/data/{pic['fileName']}" if pic.get('fileName') and pic.get('size', 9e9) < 1500000 else '',
                       cc='Coimbra', src='Coimbragenda', id=slug_id('cmb', e['slug'], title), family=True, **span(when)))
    return out


# «Agenda Coimbra», of the council and the university: the events its first page brings along, in the page's data.
# The complete list comes from another server, whose robots.txt does not allow it.
def nuxt(h):
    """The data in a page made with Nuxt: a flat list where each number is the place of another value."""
    m = re.search(r'__NUXT_DATA__"[^>]*>(.*?)</script>', h, re.S)
    flat = json.loads(m.group(1)) if m else []

    def value(i):
        v = flat[i] if isinstance(i, int) and i >= 0 else None
        if isinstance(v, dict):
            return {k: value(x) for k, x in v.items()}
        if isinstance(v, list):
            return [value(x) for x in v if isinstance(x, int)]
        return v
    return [value(i) for i, v in enumerate(flat) if isinstance(v, dict) and 'sessions' in v and 'title' in v]


def agenda_coimbra():
    base, today, groups = 'https://agenda.coimbra.pt', datetime.date.today(), {}
    for e in nuxt(get(base + '/')):
        if e['key'] and e['title']:
            # «Explorastórias - Não é nada difícil» and «… - tarde» are the same, at another time.
            groups.setdefault(re.sub(r'\s*[-–]\s*(?:manhã|tarde)$', '', e['title'], flags=re.I), {})[e['key']] = e
    out = []
    for title, es in groups.items():
        slots, longer = {}, None
        for e in es.values():
            for x in e['sessions']:
                a, b = (datetime.date.fromisoformat(x[k]['date']) for k in ('start', 'end'))
                if a == b:
                    slots.setdefault(a, set()).add('' if x['start']['time'][:5] == '00:00' else x['start']['time'][:5])
                else:
                    longer = (a, b)
        when = on_days(slots, today) if slots else span(longer) if in_window(longer, today) else None
        if not when or re.search(COIMBRA_NOT + '|' + CMS_NOT, norm(title)):
            continue
        e = next(iter(es.values()))
        s = soup(get(f"{base}/event/{e['key']}"))
        body = max((text(d) for d in s.select('[class*=whitespace-pre], .prose, p')), key=len, default='') or meta(s, 'og:description')
        info = norm(title + ' ' + body)
        if not any('children' in e['categories'] for e in es.values()) and not re.search(CMS_KIDS, norm(title)) and not is_family(title, body):
            continue
        if (re.search(r'pre.escolar|1.? ?.? ?ciclo|\batl\b', info) and 'famil' not in info) or for_schools(body) or re.search(ADULT, info):
            continue
        about = e['metadata']
        out.append(raw(url=f"{base}/event/{e['key']}", title=title, venue=re.split(r'\s*\n|, Parque', (about.get('location') or '').strip())[0], price=(about.get('price') or '')[:120],
                       desc=body[:2800], img=meta(s, 'og:image'), cc='Coimbra', src='Agenda Coimbra', id=slug_id('agc', e['key'], title), family=True, **when))
    return out


# ---------------------------------------------------------------- Leiria, Santarém and Faro
# robots.txt checked on 26 Dec 2026. Left out because of it: the agenda of Portimão and the Teatro Virgínia, in Torres Novas.
def leiria():
    base, today, urls = 'https://leiriagenda.cm-leiria.pt/pt/agenda', datetime.date.today(), {}
    for page in ('/proximos-eventos', '/a-decorrer'):
        for a in soup(get(base + page)).select('.listing-container a[href*="/pt/agenda/"]'):
            urls.setdefault(a['href'], a)
    out = []
    for u, a in urls.items():
        kinds = [text(x) for x in a.select('.categorias small')]
        dates = re.findall(r'(\d{1,2}) ([a-z]{3})\.? (\d{4})', norm(text(a.select_one('.date'))))
        when = [datetime.date(int(y), MON[m], int(d)) for d, m, y in dates if m in MON]
        title = text(a.select_one('.proximo_title'))
        if not when or not in_window((when[0], when[-1]), today) or re.search(CMS_NOT, norm(title)) or not get_more(a):
            continue
        s = soup(get(u))
        for x in s(['script', 'style', 'nav', 'header', 'footer']):
            x.decompose()
        body = text(s.body).split('Eventos Relacionados')[0].split('Sinopse', 1)[-1].strip()
        hours = re.search(r'\d{1,2}h\d{2}(?: Até \d{1,2}h\d{2})?', text(s.body).split('Sinopse')[0])
        if not (is_family(title, body) or re.search(CMS_KIDS, norm(title)) or re.search(r'maes e bebes|ideias e brincadeiras', norm(title))) or for_schools(body):
            continue
        # «Público escolar; famílias»: on a school day, before half past four, it is for classes.
        if 'publico escolar' in norm(body) and when[0] == when[-1] and when[0].weekday() < 5 and hours and hhmm(hours.group(0)) < '16:30':
            continue
        out.append(raw(url=u, title=title, venue=text(a.select_one('.local')), time=hhmm(hours.group(0)) if hours and when[0] == when[-1] else '', desc=body[:3000],
                       price=free(body), img=meta(s, 'og:image'), tags=kinds, cc='Leiria', src='Leiriagenda', id=slug_id('lei', u, title), family=True, **span((when[0], when[-1]))))
    return out


def get_more(a):
    """Exhibitions and book launches are for grown-ups unless the title mentions children: no need to open them."""
    t = norm(text(a))
    return not re.search(r'exposicao|apresentacao do livro|stand-up', t) or re.search(CMS_KIDS, t)


def free(t):
    return 'Gratuito' if re.search(r'(?:entrada|acesso|participacao|inscric\w+)(?: e| sao)? (?:livre|gratuit[ao]s?)|\bevento gratuito', norm(t)) else ''


# Sites on the same system (Visualforma): the page carries its data as JSON.
def flight(h):
    return ''.join(json.loads('"' + x + '"') for x in re.findall(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)', h, re.S))


def objects(data, start):
    """Every JSON object of the page that begins like this."""
    for m in re.finditer(start, data):
        try:
            yield json.JSONDecoder().raw_decode(data, m.start())[0]
        except ValueError:
            pass


def visualforma(base, cc, src, prefix, venue=''):
    today, seen, out, chosen = datetime.date.today(), set(), [], picks()
    for e in objects(flight(get(base + '/agenda')), r'\{"id":\d+,"title":"[^"]*","startDate"'):
        link, kinds = e.get('link') or '', [c['title'] for c in e.get('categories') or []]
        when = [datetime.date.fromisoformat(d[:10]) for d in (e['startDate'], e.get('endDate') or e['startDate'])]
        if link in seen or not link.startswith('/agenda/') or not in_window(when, today) or 'Agenda mensal' in kinds or re.search(CMS_NOT, norm(e['title'])):
            continue
        seen.add(link)
        data = flight(get(base + link))
        info = next(objects(data, r'\{"moduleCode":"e[34]"'), {}).get('data') or {}
        parts = [v['value'] for v in objects(data, r'\{"fieldTypeId":3,"value":"') if isinstance(v.get('value'), str)]
        for i, p in enumerate(parts):              # long texts stand apart: "$1a" → «1a:T5d3,<p>…»
            m = re.match(r'\$([0-9a-f]+)$', p)
            row = m and re.search(r'(?:^|\n|>)' + m.group(1) + r':T[0-9a-f]+,(.*?)(?=\n?[0-9a-f]+:[\["T{I]|$)', data, re.S)
            parts[i] = row.group(1) if row else '' if m else p
        body, ages, hours = text(soup(' '.join(p for p in parts if 'cookies' not in p))), str(info.get('ageRange') or ''), str(info.get('schedule') or '')
        young = re.match(r'\D{0,4}[0-5]\b', ages) and re.search(r'oficina|teatro|cont[oa]|jogo', norm(' '.join([e['title'], *kinds])))
        ages = re.sub(r'\bM/?(\d)', r'M/\1', ages)
        if not (base + link in chosen or is_family(e['title'], body, ages, *kinds) or young or re.search(CMS_KIDS, norm(e['title'] + ' ' + ' '.join(kinds)))) or for_schools(body) or re.search(ADULT, norm(ages)):
            continue
        img = info.get('image') or e.get('image') or ''
        img = img[-1]['link'] if isinstance(img, list) and img else img
        out.append(raw(url=base + link, title=e['title'].strip(), venue=info.get('location') or venue, time=hhmm(hours), hours=hours if len(re.findall(r'\d{1,2}h', hours)) > 1 else '',
                       price=str(info.get('price') or '') or free(body), desc=(f'Idade: {ages}. ' if ages else '') + body[:2900], img=urllib.parse.urljoin(base, img) if img else '',
                       tags=kinds, cc=cc, src=src, id=slug_id(prefix, link, e['title']), family=True, **span(when)))
    return out


def caldas():
    return visualforma('https://www.mcr.pt', 'Caldas da Rainha', 'Câmara Municipal das Caldas da Rainha', 'cal')


def figuras():
    return visualforma('https://teatrodasfiguras.pt', 'Faro', 'Teatro das Figuras', 'fig', 'Teatro das Figuras')


def obidos():
    base, today, out = 'https://agenda.obidos.pt/', datetime.date.today(), []
    for u in dict.fromkeys(re.findall(r'href="(https://agenda\.obidos\.pt/evento/[^"/]+/)', get(base))):
        s = soup(get(u))
        for x in s(['script', 'style', 'nav', 'header', 'footer']):
            x.decompose()
        t = text(s.body)
        when = span_of(text(s.select_one('.date-location')))
        title = re.sub(r' - Agenda Cultural.*', '', meta(s, 'og:title'))
        head, _, foot = t.partition('Data :')
        body = head.split(' sec ', 1)[-1].split('Partilhar evento')[0].split('Website:')[0].strip()
        if not in_window(when, today) or re.search(CMS_NOT, norm(title)) or re.search(r'Tags [^:]*escolas', head) or not (is_family(title, body) or re.search(r'\bfamilia\b', norm(head[:300]))):
            continue
        place = re.search(r'Local : (.+?) Adicionar ao calend', foot)
        out.append(raw(url=u, title=title, venue=place.group(1) if place else '', time=hhmm((re.search(r'Hora : (\S+)', foot) or [''])[0].split(' : ')[-1]),
                       price=free(head), desc=body[:3000], img=meta(s, 'og:image'), cc='Óbidos', src='Agenda Cultural de Óbidos', id=slug_id('obi', u, title), family=True, **span(when)))
    return out


def porto_de_mos():
    base, today, out = 'https://www.municipio-portodemos.pt', datetime.date.today().isoformat(), []
    for n in sorted(set(re.findall(r'/pages/1290\?event_id=(\d+)', get(base + '/'))), key=int, reverse=True)[:20]:
        e, ended = matosinhos_event(f'{base}/pages/1290?event_id={n}', 'Câmara Municipal de Porto de Mós', today, 'Porto de Mós', 'pmo')
        if e and not ended and not re.search(CMS_NOT, norm(e['title'])) and not for_schools(e['desc']):
            e['family'] = e['family'] or bool(re.search(r'oficinas criativas|natal encantado', norm(e['title'])))
            out.append(e)
    return out


def peniche():
    return cms('https://www.cm-peniche.pt', ['/visitar/agenda-de-eventos'], 'Peniche', 'Câmara Municipal de Peniche', 'pen')


# Tomar: the theatre's home page says it all; it asks for 10 s between pages, so only the children's events are opened.
def tomar():
    today, out = datetime.date.today(), []
    for c in soup(get('https://cineteatro.cm-tomar.pt/')).select('.postWidget'):
        a, title, line = c.find('a', href=True), text(c.select_one('.nome')), text(c.select_one('.resumo'))
        when = no_year(re.sub(r' \. .*', '', line.split('|')[0]).strip(), today)
        if not a or 'infancia' not in norm(text(c.select_one('.categoria'))) or not in_window(when, today):
            continue
        time.sleep(10)
        t = text(soup(get(a['href'])).body)
        body = re.split(r'Direção Artística|Gosta deste evento|Ficha técnica', t.partition('Sinopse:')[2])[0].strip()
        img = re.search(r'url\((https://[^)]+)\)', str(c))
        out.append(raw(url=a['href'], title=title, venue=next((x.strip() for x in line.split('|')[1:] if not re.search(r'\d', x)), 'Cine-Teatro Paraíso'), time=hhmm(line), desc=body[:3000],
                       img=img.group(1) if img else '', tags=['Teatro'] if 'teatro' in norm(title) else [], cc='Tomar', src='Cine-Teatro Paraíso', id=slug_id('tom', a['href'], title), family=True, **span(when)))
    return out


def almeirim():
    base, today, out = 'https://www.cm-almeirim.pt', datetime.date.today(), []
    for c in soup(get(base + '/informacoes/eventos')).select('.blog-item'):
        a = c.select_one('a[title]')
        when = no_year(text(c.select_one('.badge')), today)
        title = a['title'].split(' | Programação')[0] if a else ''
        if not a or not in_window(when, today):
            continue
        s = soup(get(base + a['href']))
        body = text(s.select_one('[class*=item-page]') or s.main or s.body).split('Copiar Link', 1)[-1].split(' Informação Data')[0].strip()
        if re.search(CMS_NOT, norm(title)) or not is_family(title, body) and not re.search(CMS_KIDS, norm(title)) or for_schools(body):
            continue
        venue = re.search(r'Biblioteca Municipal(?: Marquesa de Cadaval)?|Cineteatro|Galeria Municipal', body)
        out.append(raw(url=base + a['href'], title=title, venue=venue.group(0) if venue else '', desc=body[:3000], price=free(body), img=meta(s, 'og:image') or c.img['src'],
                       days=saturdays(f'{when[0]}', f'{when[1]}', body), cc='Almeirim', src='Câmara Municipal de Almeirim', id=slug_id('almr', a['href'], title), family=True, **span(when)))
    return out


# Benavente: its list has every event, matches included, but not the dates; the page of each family event has them.
def benavente():
    base, today, out = 'https://www.cm-benavente.pt/index.php', datetime.date.today(), []
    for x in json.loads(get(base + '/wp-json/wp/v2/mec-events?per_page=60&_fields=link,title,content') or '[]'):
        title, body = (text(soup(htmllib.unescape(x[k]['rendered']))) for k in ('title', 'content'))
        if re.search(CMS_NOT, norm(title)) or not (is_family(title, body) or re.search(CMS_KIDS, norm(title))) or for_schools(body):
            continue
        s = soup(get(x['link']))
        ld = next((json.loads(d.string, strict=False) for d in s.find_all('script', type='application/ld+json') if '"Event"' in (d.string or '')), None)
        if not ld:
            continue
        when = [datetime.date.fromisoformat(ld[k][:10]) for k in ('startDate', 'endDate')]
        if not in_window(when, today):
            continue
        place = ld.get('location') or {}
        out.append(raw(url=x['link'], title=title, venue=htmllib.unescape(place.get('name') or ''), address=htmllib.unescape(place.get('address') or ''), time=hhmm(ld['startDate'][11:16]) if ld['startDate'][11:16] > '06:00' else '',
                       desc=body[:3000], price=free(body), img=meta(s, 'og:image'), cc='Benavente', src='Câmara Municipal de Benavente', id=slug_id('ben', x['link'], title), family=True, **span(when)))
    return out


def lagos():
    base, today, out, seen = 'https://www.cm-lagos.pt', datetime.date.today(), [], set()
    for start in (0, 20, 40, 60):
        cards = soup(get(f'{base}/municipio/eventos?filter_34[1]={today}&start={start}')).select('article.item')
        for c in cards:
            a, title = c.find('a', href=True), text(c.select_one('.item__details--title'))
            dates = re.findall(r'(\d{1,2}) ([a-z]{3})', norm(text(c.select_one('.item__details--date'))))
            if not a or a['href'] in seen or not dates or re.search(CMS_NOT, norm(title)) or not get_more(c):
                continue
            seen.add(a['href'])
            when = [no_year(f'{d} {[k for k in FULL if k.startswith(m)][0]}', today) for d, m in dates if any(k.startswith(m) for k in FULL)]
            when = (when[0][0], when[-1][1]) if when and all(when) else None
            if when and when[0] > when[1]:
                when = (when[0].replace(year=when[1].year - 1), when[1])
            if not in_window(when, today):
                continue
            s = soup(get(base + urllib.parse.quote(a['href'])))
            for x in s(['script', 'style', 'nav', 'header', 'footer']):
                x.decompose()
            body = text(s.body).split('Calendário de Eventos')[0].split('Hora de Inicio')[0].lstrip('-> ').strip()
            if not (is_family(title, body) or re.search(CMS_KIDS, norm(title))) or for_schools(body):
                continue
            out.append(raw(url=base + urllib.parse.quote(a['href']), title=nice(title, body), venue=text(c.select_one('.item__details--location')), time=hhmm(body), desc=body[:3000], price=free(body),
                           img=base + c.img['src'] if c.img else '', cc='Lagos', src='Câmara Municipal de Lagos', id=slug_id('lag', a['href'], title), family=True, **span(when)))
        if len(cards) < 20:
            break
    return out


FULL = ['janeiro', 'fevereiro', 'marco', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']


def lagoa():
    evs = cms('https://www.cm-lagoa.pt', ['/conhecer/eventos?events_list_80_page=%d&paginating=true'], 'Lagoa', 'Câmara Municipal de Lagoa', 'lgo', pages=4)
    for e in evs:
        if not re.search(r'\d|gratuit|livre', norm(e['price'])):    # «Custos sob consulta»
            e['price'] = ''
        e['days'] = saturdays(e['start'], e['end'], e['desc'])
    return evs


def saturdays(start, end, body):
    """«Entre os dias 10 de outubro e 26 de dezembro, aos sábados»: only the Saturdays; [] for any other event."""
    a, b = (datetime.date.fromisoformat(d[:10]) for d in (start, end))
    days = [a + datetime.timedelta(days=n) for n in range((b - a).days + 1)]
    return [d.isoformat() for d in days if d.weekday() == 5] if (b - a).days > 6 and 'aos sabados' in norm(body) else []


def tribe(base, cc, src, prefix):
    """Sites with The Events Calendar: one request with every event."""
    today, out = datetime.date.today(), []
    for e in json.loads(get(f'{base}/wp-json/tribe/events/v1/events?per_page=50&start_date={today}') or '{}').get('events', []):
        title, body = htmllib.unescape(e['title']), text(soup(e['description']))
        when = [datetime.date.fromisoformat(e[k][:10]) for k in ('start_date', 'end_date')]
        if not in_window(when, today) or re.search(CMS_NOT, norm(title)) or not (is_family(title, body) or re.search(CMS_KIDS + '|ferias de', norm(title))) or for_schools(body):
            continue
        place = e['venue'] if isinstance(e.get('venue'), dict) else {}
        out.append(raw(url=e['url'], title=title, venue=htmllib.unescape(place.get('venue') or ''), address=htmllib.unescape(place.get('address') or ''), time='' if e['all_day'] else e['start_date'][11:16],
                       price=e.get('cost') or free(body), desc=body[:3000], img=(e.get('image') or {}).get('url', '') if isinstance(e.get('image'), dict) else '',
                       tags=[c['name'] for c in e.get('categories') or []], cc=cc, src=src, id=slug_id(prefix, e['url'], title), family=True, **span(when)))
    return out


def tavira():
    return tribe('https://cm-tavira.pt/site', 'Tavira', 'Câmara Municipal de Tavira', 'tvr')


def ourem():
    return tribe('https://www.ourem.pt', 'Ourém', 'Câmara Municipal de Ourém', 'our')


# ---------------------------------------------------------------- Madeira and the Azores
# robots.txt checked on 26 Dec 2026. Left out because of it: Horta. The sites of the Azores government refuse automatic visits,
# teatro.cm-funchal.pt was down, and the agenda of Câmara de Lobos has old events only.
MADEIRA = ['Câmara de Lobos', 'Santa Cruz', 'Ponta do Sol', 'Ribeira Brava', 'São Vicente', 'Porto Moniz', 'Porto Santo', 'Machico', 'Santana', 'Calheta', 'Funchal']
# The agenda does not say the town; these venues are in Funchal.
IN_FUNCHAL = r'porta ?33|santo antonio|baltazar dias|atelier vicente|masf|arte sacra|santo amaro|quinta magnolia|centro de congressos|casa da luz|restock|tratuario|boa viagem|jardim municipal|praca do povo|avenida arriaga'
WEEKDAYS = ['segunda', 'terca', 'quarta', 'quinta', 'sexta', 'sabado', 'domingo']


def weekly(when, body):
    """«todas as quartas-feiras», «Sábados - 11h30»: only those days. [] when the text does not say it."""
    t = norm(body)
    on = {n for n, d in enumerate(WEEKDAYS) if re.search(rf'(?:todas as|todos os|aos|as|nos|\|) {d}s?(?:-feiras?)?\b|\b{d}s(?:-feiras)? ?-', t)}
    if not on or (when[1] - when[0]).days < 7:
        return []
    return [(when[0] + datetime.timedelta(days=n)).isoformat() for n in range((when[1] - when[0]).days + 1) if (when[0] + datetime.timedelta(days=n)).weekday() in on]


def madeira():
    base, today, out, seen = 'https://cultura.madeira.gov.pt', datetime.date.today(), [], set()
    for start in range(0, 72, 12):
        cards = soup(get(f'{base}/index.php/agenda-cultural' + (f'?start={start}' if start else ''))).select('.eb-event-item-grid-default-layout')
        for c in cards:
            a, kind = c.select_one('.eb-event-title'), ''
            if not a or a['href'] in seen:
                continue
            seen.add(a['href'])
            title, kind = re.sub(r' (?:Out|Set)\. \d{4} - \w+\. \d{4}$', '', text(a).strip('"“” ')), a['href'].split('/')[-2]
            if kind in ('exposicoes', 'conferencias') and not re.search(CMS_KIDS, norm(title)):
                continue
            s = soup(get(base + a['href']))
            # The dates have no year: the start is the last one that fits, the end comes after it.
            ds = [(int(d), MON[m]) for d, m in re.findall(r'(\d{1,2}) de ([a-z]{3})', norm(text(c.select_one('.eb-event-date-time')))) if m in MON]
            when = dates_without_year(ds, today)
            body = text(s.select_one('.eb-description-details, .eb-description, #eb-event-page'))
            body = re.split(r'Informação do evento', body)[0]
            body = re.sub(r'^\W*' + re.escape(text(a).strip('"“” ')) + r'\W*', '', body)
            days = weekly(when, body) if when else []
            if not when or when[1] < today or not (days or in_window(when, today)) or re.search(CMS_NOT, norm(title)):
                continue
            if not (is_family(title, body) or re.search(r'publico mais jovem|criancas (?:a partir )?dos \d|para todas as idades', norm(body)) and not re.search(ADULT, norm(body))) or for_schools(body):
                continue
            venue = text(c.select_one('.eb-event-location a'))
            t = norm(f'{title} {venue}')
            town = next((x for x in MADEIRA if norm(x) in t), '') or ('Funchal' if re.search(IN_FUNCHAL, t) or not venue and re.search(IN_FUNCHAL, norm(body)) else next((x for x in MADEIRA if norm(x) in norm(body)), 'Madeira'))
            if re.fullmatch(r'centro d[aeo]s? .*|.* - centro', norm(venue)):      # the middle of the town, not a cultural centre
                venue = ''
            img = c.select_one('img.eb-event-thumb')
            plan = re.search(r'Calendário: *(.{10,400})$', body)      # the opening time is not the time of the other days
            hours = plan[1] if plan else '\n'.join(x.strip() for x in re.findall(r'[^\n.]*\d{1,2}h\d{2}[^\n.]*', body)) if days else ''
            out.append(raw(url=base + a['href'], title=title, venue=venue, time=hhmm(text(c.select_one('.eb-time'))) if when[0] == when[1] else '',
                           hours=hours[:400], days=days, desc=body[:3000], price=free(body),
                           img=base + urllib.parse.quote(img['src'], safe='/%') if img else '', tags=[kind], cc=town, src='Cultura Madeira', id=slug_id('mdr', a['href'], title), family=True, **span(when)))
        if len(cards) < 12:
            break
    return out


def dates_without_year(ds, today):
    if not ds:
        return None
    (d1, m1), (d2, m2) = ds[0], ds[-1]
    best = None
    for y in (today.year - 1, today.year, today.year + 1):
        try:
            a = datetime.date(y, m1, d1)
            b = datetime.date(y + ((m2, d2) < (m1, d1)), m2, d2)
        except ValueError:
            continue
        if b >= today and best is None:
            best = (a, b)
    return best


def angra():
    today, out = datetime.date.today(), []
    for c in soup(get('https://angradoheroismo.pt/eventos/')).select('.em-item[data-href]'):
        a = c.select_one('.em-item-title a')
        title = unicodedata.normalize('NFKC', text(a))          # some titles come in «𝗯𝗼𝗹𝗱» letters
        ds = [datetime.date(int(y), int(m), int(d)) for d, m, y in re.findall(r'(\d\d)/(\d\d)/(\d{4})', text(c.select_one('.em-event-date')))]
        t = norm(title)
        if not ds or ds[-1] < today or re.search(CMS_NOT + r'|^exposicao|^conferencia|^concerto|^lancamento|^documento do mes|passagem de ano', t) and not re.search(CMS_KIDS, t):
            continue
        when = (ds[0], ds[-1])
        s = soup(get(a['href']))
        full = unicodedata.normalize('NFKC', text(s))
        body = full.split('Sinopse', 1)[-1].split('Adira à nossa newsletter')[0].strip(' |')
        kind = (re.search(r'Eventos \W*(Cinema|Conferências e Literatura|Desporto|Exposições|Formações|Música|Teatro)', full) or [''] * 2)[1]
        kind = 'Cinema' if t.startswith('cinema') else '' if kind == 'Cinema' else kind      # the Christmas programme is filed under films
        title = re.sub(r'^Cinema: ', '', title)
        days = weekly(when, body)
        if not (days or in_window(when, today)) or not (is_family(title, body[:4000]) or re.search(CMS_KIDS + r'|\(?\bvp\b', t) or re.search(r'atividades infantis', norm(body))) or for_schools(body):
            continue
        hours, venue = text(c.select_one('.em-event-time')), text(c.select_one('.em-event-location'))
        out.append(raw(url=a['href'], title=title, venue='' if norm(venue) == 'angra do heroismo' else venue, time=hhmm(hours) if ':' in hours and '00:00' not in hours else '',
                       hours=(re.search(r'Em exibição: ([^.]{10,200})', body) or ['', ''])[1], desc=body[:3000], price=free(body), img=(c.select_one('.em-item-image img') or {}).get('src', '').split('?')[0], tags=[kind] if kind else [], days=days, cc='Angra do Heroísmo',
                       src='Câmara Municipal de Angra do Heroísmo', id=slug_id('ang', a['href'], title), family=True, **span(when)))
    return out


def micaelense():
    base, today, out = 'https://www.teatromicaelense.pt', datetime.date.today(), []
    kids = get(base + '/agenda/servico-educativo/')
    for u in dict.fromkeys(re.findall(r'href="(/agenda/20\d\d-\d\d-\d\d/[^"]+)"', get(base + '/agenda/'))):
        day = datetime.date.fromisoformat(u.split('/')[2])
        if day < today:
            continue
        s = soup(get(base + u))
        title = re.sub(r'^Teatro Micaelense - | \(\d{4}-\d\d-\d\d\)$', '', meta(s, 'og:title'))
        body = text(s.body).split('Bilheteira Aluguer de Espaços', 1)[-1]
        ages = re.search(r'\bm/? ?(\d{1,2})\b', norm(body))
        if ages and int(ages[1]) >= 12 or not (u in kids or is_family(title, body)) or for_schools(body):
            continue
        price = re.search(r'\d+[.,]\d\d ?€|€ ?\d+(?:[.,]\d\d)?', body)
        intro = ' '.join(text(p) for p in s.select('.prose p') if len(text(p)) > 80 and not re.search(r'criação e interpretação|coprodução', text(p)))
        out.append(raw(url=base + u, title=nice(title), venue='Teatro Micaelense', time=hhmm((re.search(r'20\d\d, (\d{1,2}H\d\d)', body) or ['', ''])[1].lower()),
                       desc=(f'M/{int(ages[1])}. ' if ages else '') + (intro or body)[:2900], price=price[0] if price else free(body), img=urllib.parse.urljoin(base, meta(s, 'og:image')),
                       tags=['Teatro'], cc='Ponta Delgada', src='Teatro Micaelense', id=slug_id('mic', u, title), family=True, **span((day, day))))
    return out


def ponta_delgada():
    return cms('https://www.cm-pontadelgada.pt', ['/municipio/agenda'], 'Ponta Delgada', 'Câmara Municipal de Ponta Delgada', 'pdl')


def ribeira_grande():
    return cms('https://www.cm-ribeiragrande.pt', ['/municipio/comunicacao/agenda'], 'Ribeira Grande', 'Câmara Municipal da Ribeira Grande', 'rib')


# Open data (dados.gov.pt, CC BY): the events of Pombal as RSS; the date is the one of the event. Checked on 26 Dec 2026 and not used:
# Portal da Cultura (nothing for children with a date ahead), Cantanhede (the page also gives the hours), Benavente (empty), Ourém (does not answer).
def pombal():
    today, out = datetime.date.today(), []
    for i in re.findall(r'<item>(.*?)</item>', get('https://www.cm-pombal.pt/pages/322.rss'), re.S):
        tag = lambda n: htmllib.unescape((re.search(rf'<{n}>(.*?)</{n}>', i, re.S) or ['', ''])[1]).strip()
        try:
            at = datetime.datetime.strptime(tag('pubDate')[5:22], '%d %b %Y %H:%M')
        except ValueError:
            continue
        title, inside = tag('title'), soup(tag('description'))
        body, img = re.sub(r'^Sinopse: ', '', text(inside)), inside.select_one('img[src]')
        if at.date() < today or re.search(CMS_NOT, norm(title)) or not (is_family(title, body) or re.search(CMS_KIDS, norm(title))) or for_schools(body):
            continue
        out.append(raw(url=tag('link'), title=nice(title), time=f'{at:%H:%M}', desc=body[:3000], price=free(body), img=img['src'] if img else '',
                       cc='Pombal', src='Câmara Municipal de Pombal', id=slug_id('pbl', tag('link'), title), family=True, **span((at.date(), at.date()))))
    return out


# ---------------------------------------------------------------- Public libraries, December 2026
# Councils where children's activities are mostly in the library. robots.txt checked on 26 Dec 2026. Left out: the sites of Loulé, Faro,
# Silves, Albufeira, Oeiras, Loures, Mafra, Ovar and Évora refuse automatic visits; Guarda and Portimão's general agenda ask robots to stay out;
# the libraries of Guimarães, Viseu, Setúbal and Águeda have no dated events on their pages.
def cms_upcoming(base, path, cc, src, prefix, pages=4):
    return cms(base, [f'{path}_page=%d&start_date={datetime.date.today()}'], cc, src, prefix, pages=pages)


def santo_tirso():
    return cms_upcoming('https://www.cm-stirso.pt', '/conhecer/comunicacao/eventos?events_list_3', 'Santo Tirso', 'Câmara Municipal de Santo Tirso', 'sti')


def penafiel():
    return cms_upcoming('https://www.cm-penafiel.pt', '/areas-de-intervencao/comunicacao/agenda-de-eventos?events_list_83', 'Penafiel', 'Câmara Municipal de Penafiel', 'pnf')


def valongo():
    return cms_upcoming('https://www.cm-valongo.pt', '/descobrir/eventos?events_list_43', 'Valongo', 'Câmara Municipal de Valongo', 'vlg')


def braganca():
    return cms_upcoming('https://www.cm-braganca.pt', '/transparencia/comunicacao/agenda-e-eventos/todos-os-eventos?events_list_43', 'Bragança', 'Câmara Municipal de Bragança', 'brg')


def vila_franca():
    return cms('https://agenda.cm-vfxira.pt', ['/calendario'], 'Vila Franca de Xira', 'Agenda de Vila Franca de Xira', 'vfx')


def marinha_grande():
    return cms('https://www.cm-mgrande.pt', ['/comunicar/eventos'], 'Marinha Grande', 'Câmara Municipal da Marinha Grande', 'mgr')


# Torres Vedras: the list for children has one card per day. The same title on several days is one event. Football leagues are left out.
def torres_vedras():
    base, today, groups, out = 'https://www.cm-tvedras.pt', datetime.date.today(), {}, []
    for c in soup(get(base + '/agenda/categoria/juvenil')).select('.articles-list-item'):
        a, kind = c.select_one('article a[href*="/agenda/detalhes/"]'), text(c.select_one('.label'))
        title, when = text(a), pt_range(text(c.select_one('.articles-list-item__date')))
        if not a or not in_window(when, today) or kind.startswith('Desporto') or re.search(CMS_NOT, norm(title)):
            continue
        g = groups.setdefault((title, when[0] if when[0] < when[1] else None), dict(url=base + a['href'], kind=kind, when=when, days=set()))
        g['days'].add(when[0])
    for (title, long), g in groups.items():
        s = soup(get(g['url']))
        box = s.select_one('.content-container')
        if not box:
            continue
        t = text(box)
        who = re.search(r'Destinatários: (.*?)(?= Esta atividade integra| Classificação|$)', text(box.select_one('.agenda-detalhe-def')))
        who = re.sub(r'^(\d+ aos \d+ anos)', r'dos \1', who.group(1).strip()) if who else ''
        body = text(box.select_one('.sinopse'))
        if for_schools(f'{who} {body}') or re.search(ADULT, norm(who)):
            continue
        clock_ = re.sub(r'.*\|', '', text(box.select_one('.articles-date')))
        venue = re.search(r'Local: (.*?)(?= Destinatários:|$)', text(box.select_one('.agenda-detalhe-def')))
        paid = re.search(r'Preço: ([\d,.]+ ?€)', t)
        when = on_days({d: {hhmm(clock_)} for d in g['days']}, today) if not long else dict(span(g['when']), time=hhmm(clock_))
        out.append(raw(url=g['url'], title=title, subtitle=text(box.select_one('h3')), venue=venue.group(1).strip() if venue else '', price='Gratuito' if 'Atividade Gratuita' in t else paid.group(1) if paid else '',
                       desc=' '.join(x for x in (body, f'Para: {who}.' if who else '', f'Horário: {clock_.strip()}.' if ' às ' in clock_ else '', 'É preciso fazer inscrição.' if 'nscrições' in t else '') if x)[:3000],
                       img=meta(s, 'og:image') if '/assets/' in meta(s, 'og:image') else '', tags=[g['kind'].split(' ')[0]], cc='Torres Vedras', src='Câmara Municipal de Torres Vedras', id=slug_id('tvd', title, title), family=True, **when))
    return out


# Portimão (no pictures: they are in /agenda/, which robots.txt closes): the library's page has a few articles; the one of the family workshops lists its dates («30 janeiro: “Brrr! O Inverno já chegou”»).
def portimao():
    base, today, out = 'https://www.cm-portimao.pt', datetime.date.today(), []
    page = '/menus/servicos/biblioteca/agenda-biblioteca'
    for u in dict.fromkeys(re.findall(re.escape(page) + r'/biblioteca-artigo\?articleID=\d+', get(base + page))):
        s = soup(get(base + u))
        title, box = text(s.select_one('#tituloSpan')), s.select_one('#conteudo')
        if not box or re.search(CMS_NOT, norm(title)) or not is_family(title, text(box)) and not re.search(CMS_KIDS, norm(title)):
            continue
        for p in box.select('p, li'):
            m = re.match(r'(\d{1,2} (?:de )?[a-zç]+)\s*[:–-]\s*[“”"« ]*(.+?)[“”"» ]*$', text(p))
            when = no_year(m.group(1), today) if m else None
            if in_window(when, today):
                out.append(raw(url=base + u, title=m.group(2), subtitle=title, venue='Biblioteca Municipal Manuel Teixeira Gomes', desc=f'{title}. A página da biblioteca não diz a hora.',
                               tags=['Oficina', 'Histórias'], cc='Portimão', src='Biblioteca Municipal de Portimão', id=slug_id('ptm', u + m.group(1), m.group(2)), family=True, **span(when)))
    return out


# Tribo do Covelo (Porto): one page with the current cycle of Saturday sessions in the wood, «Datas: 19 de setembro 24 de outubro … Horários: … Local: …».
def saturdays_of(t, today):
    """Days without a year → dates. All the sessions are on Saturdays, which tells the year and leaves out a cycle from years ago."""
    found = [(int(d), MON[m]) for d, m in re.findall(r'(\d{1,2}) de ' + MONTHS, norm(t))]
    for year in (today.year - 1, today.year, today.year + 1):
        out, y = [], year
        for n, (d, m) in enumerate(found):
            y += n > 0 and m < found[n - 1][1]
            try:
                out.append(datetime.date(y, m, d))
            except ValueError:
                break
        if out and len(out) == len(found) and all(x.weekday() == 5 for x in out) and out[-1] >= today:
            return out
    return []


def tribo_covelo():
    url, today = 'https://tribocovelo.wixsite.com/tribo-do-covelo/inscri%C3%A7%C3%A3o', datetime.date.today()
    s = soup(get(url))
    for x in s(['script', 'style']):
        x.decompose()
    t = text(s).split('menu items.', 1)[-1].split(' Contactos ')[0].replace('\u200b', ' ').strip()
    m = re.search(r'Datas?:(.*?)Hor[áa]rios?:\s*(\S+)', t)
    days = saturdays_of(m.group(1), today) if m else []
    hand = {x[:10] for e in json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'manuais.json'), encoding='utf-8'))
            if 'Covelo' in e.get('local', '') for x in e.get('sessoes') or [e['data']]}
    if not days or hand & {f'{d}' for d in days}:       # over, or already added by hand
        return []
    ahead = [d for d in days if d >= today]
    name = re.search(r'Ciclo d[aoe] \w+', t)
    title = 'Tribo do Covelo: ' + (name.group(0).lower() if name else 'sessões no bosque')
    return [raw(url=url, title=title, venue='Parque do Covelo', time=hhmm(m.group(2)), space='Exterior', tags=['Oficina'], days=[f'{d}' for d in ahead],
                desc=re.sub(r'\s+', ' ', t[:m.start()] + ' É preciso inscrição.').strip()[:3000], cc='Porto', src='Tribo do Covelo', id=slug_id('tdc', f'{days[0]}', title),
                family=True, **span((ahead[0], ahead[-1])))]


# Bibliotecas do Porto: the programme gives the days without the year («SÁB 16 JAN, 10H30 / 15H30»); the weekday tells it.
# The Agenda Porto lists most of these too, often with only the first time: run.py joins them (join_venues).
WEEKDAYS, SHORT_MONTHS = 'seg ter qua qui sex sab dom'.split(), 'jan fev mar abr mai jun jul ago set out nov dez'.split()


def library_days(when, today):
    """«QUI 7, 14, 21 E 28 JAN, 16H» or «QUA 16—SEX 18 DEZ, 15H30» → {date: {times}}; {} when it is not clear."""
    t = re.sub(r'\([^)]*\)', ' ', norm(re.sub('[—–]', ' - ', when)))
    cut = re.search(r'\b\d{1,2}\s*h', t)
    days, times = t[:cut.start()] if cut else t, {hhmm(x) for x in re.findall(r'\b\d{1,2}\s*h\s*\d{0,2}', t)} or {''}
    first = re.match(r'\s*(%s)' % '|'.join(WEEKDAYS), days)
    found, month = [], 0
    for m in reversed(list(re.finditer(r'\b(\d{1,2})\b|\b(%s)' % '|'.join(SHORT_MONTHS), days))):       # the month comes after its days
        if m.group(2):
            month = SHORT_MONTHS.index(m.group(2)) + 1
        elif month:
            found.insert(0, (int(m.group(1)), month))
    if not first or not found:
        return {}
    for year in (today.year, today.year + 1, today.year - 1):
        out, y = [], year
        for n, (d, m) in enumerate(found):
            y += n > 0 and m < found[n - 1][1]
            try:
                out.append(datetime.date(y, m, d))
            except ValueError:
                return {}
        if out[0].weekday() == WEEKDAYS.index(first.group(1)) and out[-1] >= today - datetime.timedelta(60):
            if len(out) == 2 and re.search(r'\d\s*(?:[a-z]{3}\s*)?-', days):
                out = [out[0] + datetime.timedelta(n) for n in range(max(0, (out[1] - out[0]).days) + 1)]
            return {d: times for d in out}
    return {}


def names(t):
    return re.sub(r'\b(D[aeo]s?|E)\b', lambda m: m.group(0).lower(), t.title())


def bibliotecas_porto():
    base, today, out, seen = 'https://www.bibliotecasdoporto.pt/', datetime.date.today(), [], set()
    for a in soup(get(base + 'programa/')).select('a[href*="evento/"]'):
        url = urllib.parse.urljoin(base, a['href'])
        part = lambda k: text(a.find(attrs={'data-bl-name': k}))
        when = on_days(library_days(part('hora inicio'), today), today)
        if url in seen or not when:
            continue
        seen.add(url)
        page = soup(get(url))
        blocks = [text(x) for x in page.find_all(attrs={'data-bl-name': 'Text'})]
        blocks = blocks[:next((n for n, x in enumerate(blocks) if x.startswith('ENDEREÇO')), 12)]
        body = max(blocks, key=len, default='')
        info = next((x for x in blocks if x != body and re.search(r'entrada|inscri', norm(x)) and len(x) > 15), '')
        # The ages of this session come first: the text can speak of the whole series («dos 2 aos 6 anos»).
        ages = re.search(r'\bdos \d+ aos \d+ anos', info, re.I)
        for_ages = ages.group(0).capitalize() + '. ' if ages else ''
        title = part('Display Title')
        if not (is_family(title, part('Tipo'), info, body) or re.search(r'famil|biblioteca ludica|mais novos|hora do conto|pais e filhos', norm(title))):
            continue
        out.append(raw(url=url, more=url, title=re.sub(r'(?<=» de )[^—|]+', lambda m: names(m.group(0)), nice(title, body)), venue=names(part('Local').split(' / ')[0]),
                       price=re.sub(r'^(?:(?:entradas?|inscriç(?:ão|ões)) )+(?=entrada)', '', info, flags=re.I)[:120], tags=[part('Tipo').lower()], desc=(for_ages + body + ' ' + info).strip()[:3000], img=meta(page, 'og:image'), cc='Porto',
                       src='Bibliotecas do Porto', id=slug_id('bdp', url, title), family=True, **when))
    return out


# Cinemateca Júnior: the «Sábados em Família» and school holidays cycles, published month by month.
# The quarterly programme comes out earlier, only in PDF: what is added from it by hand (data/manuais.json) is left out here.
def cinemateca_junior():
    base, today, out, seen = 'https://www.cinemateca.pt', datetime.date.today(), [], set()
    hand = {}
    for e in json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'manuais.json'), encoding='utf-8')):
        if 'Cinemateca' in e.get('local', ''):
            for x in e.get('sessoes') or [f"{e['data']} {e.get('hora', '')}"]:
                hand[x.strip()] = e['titulo']
    cost = re.search(r'Filmes - Crianças até aos 16: ([\d,]+) ?€ \| Adultos: ([\d,]+) ?€', text(soup(get(base + '/Cinemateca-Junior.aspx'))))
    films = f'{cost.group(1)} € até aos 16 anos e {cost.group(2)} € para adultos' if cost else ''
    for a in soup(get(base + '/programacao.aspx')).select('a[href*="ciclo="]'):
        if 'cinemateca junior' not in norm(text(a)):
            continue
        url = base + '/programacao.aspx' + a['href'][a['href'].index('?'):]
        for c in soup(get(url)).select('.infoDetail'):
            m = re.match(r'(\d\d)/(\d\d)/(\d{4}), (\d{1,2}h\d\d)', text(c.select_one('.infoDate')))
            if not m:
                continue
            day, clock_ = datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1))), hhmm(m.group(4))
            original, title = text(c.select_one('.infoTitleProg')), text(c.select_one('.infoTitle')) or text(c.select_one('.infoTitleProg'))
            if day < today or not title or (day, clock_) in seen:
                continue
            seen.add((day, clock_))
            if f'{day} {clock_}' in hand:
                if norm(hand[f'{day} {clock_}']) != norm(title):
                    print(f'  Cinemateca Júnior {day} {clock_}: «{title}» on the site, «{hand[f"{day} {clock_}"]}» in manuais.json')
                continue
            body = re.sub(r'consulte a FOLHA.*$|\[email.protected\]', '', ' '.join(text(x) for x in c.select('.infoBiblio, .infoText'))).strip()
            shop = re.search(r'Bilhete: ([\d,]+) ?€', body)
            out.append(raw(url=url, title=title, subtitle=original if original != title else '', venue='Cinemateca Portuguesa - Museu do Cinema', address='Rua Barata Salgueiro, 39, Lisboa',
                           time=clock_, price=f'{shop.group(1)} €' if shop else films, tags=['Oficina' if shop else 'Cinema'], desc=body[:3000], space='Interior', cc='Lisboa',
                           src='Cinemateca Júnior', id=slug_id('cin', f'{day} {clock_}', title), family=True, **span((day, day))))
    return out


NEW = [('Cinemateca Júnior', cinemateca_junior), ('Bibliotecas do Porto', bibliotecas_porto), ('Tribo do Covelo', tribo_covelo), ('Santo Tirso', santo_tirso), ('Penafiel', penafiel), ('Valongo', valongo), ('Bragança', braganca), ('Vila Franca de Xira', vila_franca),
       ('Marinha Grande', marinha_grande), ('Torres Vedras', torres_vedras), ('Portimão', portimao),
       ('Pombal', pombal), ('Madeira', madeira), ('Angra do Heroísmo', angra), ('Teatro Micaelense', micaelense), ('Ponta Delgada', ponta_delgada), ('Ribeira Grande', ribeira_grande),
       ('Leiria', leiria), ('Caldas da Rainha', caldas), ('Óbidos', obidos), ('Porto de Mós', porto_de_mos), ('Peniche', peniche),
       ('Tomar', tomar), ('Almeirim', almeirim), ('Benavente', benavente), ('Ourém', ourem),
       ('Teatro das Figuras', figuras), ('Lagos', lagos), ('Lagoa', lagoa), ('Tavira', tavira),
       ('Viana do Castelo', viana), ('Arcos de Valdevez', arcos), ('Valença', valenca), ('Coimbragenda', coimbragenda), ('Agenda Coimbra', agenda_coimbra),
       ('Cantanhede', cantanhede), ('Póvoa de Varzim', povoa), ('Gondomar', gondomar), ('Paredes', paredes), ('Espinho', espinho), ('São João da Madeira', sao_joao_da_madeira),
       ('Santa Maria da Feira', feira), ('Balleteatro', balleteatro), ('Casa da Música', casa_da_musica), ('Batalha', batalha), ('Moita', moita), ('Palmela', palmela), ('Montijo', montijo), ('Sesimbra', sesimbra), ('Acontece', acontece), ('Fórum Luísa Todi', luisa_todi),
       ('Aveiro', aveiro), ('Ílhavo', ilhavo), ('Vagos', vagos), ('Famalicão', famalicao), ('Biblioteca de Braga', blcs), ('Theatro Circo', theatro_circo), ('Barcelos', barcelos),
       ('gnration', gnration), ('Teatro Aveirense', teatro_aveirense), ('Águeda', agueda)]
SOURCES = [('Gaia', gaia), ('Maia', maia), ('Vila do Conde', vila_do_conde), ('Matosinhos', matosinhos),
           ('Lisboa', lisboa), ('Cascais', cascais), ('CCB', ccb), ('LU.CA', luca), ('Museu da Marioneta', marioneta),
           ('Gulbenkian', gulbenkian), ('Almada', almada), ('Odivelas', odivelas), ('Sintra', sintra), ('Estrelas & Ouriços', estrelas_ouricos)] + NEW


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
    # The agenda of Aveiro includes the plays of Teatro Aveirense.
    stage = [e for e in out if e['id'].startswith('tav-')]
    out = [e for e in out if not e['id'].startswith('ave-') or not any(same_event(e, o) for o in stage)]
    # The two agendas of Coimbra share events; the council's says more.
    council = [e for e in out if e['id'].startswith('cmb-')]
    out = [e for e in out if not e['id'].startswith('agc-') or not any(same_event(e, o) for o in council)]
    # «Acontece» repeats what some councils and theatres publish themselves, with more detail.
    own = [e for e in out if not e['id'].startswith(('aco-', 'eo-'))]
    out = [e for e in out if not e['id'].startswith('aco-') or not any(same_event(e, o) for o in own)]
    json.dump(out, open(dst, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main(sys.argv[1])
