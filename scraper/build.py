"""Build the site in docs/: the agenda, one page per event (e/<id>/), the form and the about page.

There is one agenda per area (docs/ for Porto, docs/lisboa/ for Lisbon) and everything exists twice:
in Portuguese and, under docs/en/, in English. The templates in site/ are written in Portuguese with
each phrase marked {~like this~}; site/en.json has the English for each one. Titles, descriptions and
places of the events are always as the source wrote them, in Portuguese.

Each event page has its own title, description and image in the link preview
(Open Graph), so a link sent by WhatsApp or Messenger shows the event, plus an
.ics file to add it to a phone calendar.
"""
import collections, datetime, html, json, os, re, shutil, sys
from urllib.parse import quote

ROOT = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.environ.get('SITE_URL', 'https://agendadasfamilias.github.io').rstrip('/')
DATA = os.path.join(ROOT, 'data', 'events.json')
DOCS = os.path.join(ROOT, 'docs')
TPL = os.path.join(ROOT, 'site')

# Towns shown in the Lisbon agenda; everything else is in the Porto one.
LISBON = {'Lisboa', 'Oeiras', 'Cascais', 'Sintra', 'Amadora', 'Odivelas', 'Loures', 'Almada', 'Seixal', 'Mafra',
          'Vila Franca de Xira', 'Barreiro', 'Montijo', 'Palmela', 'Setúbal', 'Sesimbra', 'Moita', 'Alcochete'}
AREAS = {'porto': dict(city='Porto', path='', coords='latitude=41.15&longitude=-8.61'),
         'lisboa': dict(city='Lisboa', path='lisboa/', coords='latitude=38.72&longitude=-9.14')}
LANGS = {'pt': '', 'en': 'en/'}
EN = json.load(open(os.path.join(TPL, 'en.json'), encoding='utf-8'))

MON = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto',
       'setembro', 'outubro', 'novembro', 'dezembro']
DOW = ['segunda-feira', 'terça-feira', 'quarta-feira', 'quinta-feira', 'sexta-feira', 'sábado', 'domingo']
MON_EN = 'January February March April May June July August September October November December'.split()
DOW_EN = 'Monday Tuesday Wednesday Thursday Friday Saturday Sunday'.split()
ID_RE = re.compile(r'^[a-z0-9][a-z0-9-]{0,150}$')

esc = lambda s: html.escape(str(s or ''), quote=True)


def day(iso):
    try:
        return datetime.date.fromisoformat((iso or '')[:10])
    except ValueError:
        return None


def area(e):
    return 'lisboa' if e.get('cc') in LISBON else 'porto'


def L(text, lang):
    """A short phrase in the page's language: filter names, ages, labels."""
    if lang == 'pt' or not text:
        return text
    if text in EN:
        return EN[text]
    return re.sub(r'\banos\b', 'years', text) if re.fullmatch(r'[\d–+ ]+anos', text) else text


def words(tpl, lang):
    """The template in one language."""
    def one(m):
        if lang == 'pt':
            return m.group(1)
        if m.group(1) not in EN:
            raise SystemExit(f'site/en.json has no English for: {m.group(1)}')
        return EN[m.group(1)]
    out = re.sub(r'\{~(.*?)~\}', one, tpl)
    return out if lang == 'pt' else out.replace('«', '“').replace('»', '”')


def fill(tpl, rep):
    """Puts the values in, in one pass, so a value with «{{…}}» in it is left alone."""
    return re.sub(r'\{\{([A-Z_]+)\}\}', lambda m: rep.get(m.group(1), m.group(0)), tpl)


def dm(d, lang, year=False):
    """«10 de janeiro», with the year when it is far away or asked for."""
    far = year or abs((d - datetime.date.today()).days) > 300
    if lang == 'en':
        return f'{d.day} {MON_EN[d.month - 1]}' + (f' {d.year}' if far else '')
    return f'{d.day} de {MON[d.month - 1]}' + (f' de {d.year}' if far else '')


def nice(d, lang='pt'):
    return (f'{DOW_EN[d.weekday()]}, ' if lang == 'en' else f'{DOW[d.weekday()]}, ') + dm(d, lang)


def next_days(e):
    """The days still to come, for events that are not on every day between the first and the last."""
    today = datetime.date.today().isoformat()
    return [d for d in e.get('o') or [] if d >= today]


def day_list(days, lang, most=8):
    """«9, 16 e 23 de janeiro»; long lists stop after a few and say when the last one is."""
    ds = [day(d) for d in days]
    show, rest = ds[:most], ds[most:]
    groups = []
    for d in show:
        if groups and (groups[-1][-1].year, groups[-1][-1].month) == (d.year, d.month):
            groups[-1].append(d)
        else:
            groups.append([d])
    and_ = ' and ' if lang == 'en' else ' e '
    parts = [', '.join(str(d.day) for d in g[:-1]) + (and_ if len(g) > 1 else '') + dm(g[-1], lang) for g in groups]
    out = '; '.join(parts)
    if rest:
        out += (f'; and {len(rest)} more, until {dm(rest[-1], lang)}' if lang == 'en' else f'; e mais {len(rest)}, até {dm(rest[-1], lang)}')
    return out


def when_text(e, lang='pt'):
    s, en = day(e['s']), day(e.get('e')) or day(e['s'])
    if en and s and en < s:
        en = s
    t = f' · {e["h"]}' if e.get('h') else ''
    if not s:
        return ''
    days = next_days(e)
    if len(days) > 1:
        return day_list(days, lang) + t
    if days:
        return nice(day(days[0]), lang) + t
    if en == s:
        return nice(s, lang) + t
    return (f'{dm(s, lang)} to {dm(en, lang)}{t}' if lang == 'en' else f'De {dm(s, lang)} a {dm(en, lang)}{t}')


def short(text, n):
    text = re.sub(r'\s+', ' ', text or '').strip()
    return text if len(text) <= n else text[:n].rsplit(' ', 1)[0] + '…'


def ics(e, url):
    s = day(e['s'])
    en = day(e.get('e')) or s
    days = [day(d) for d in next_days(e)]
    if days:
        s = en = days[0]        # an entry for the next day, repeated on the others
    if en < s:
        en = s
    m = re.match(r'(\d{1,2})[:h](\d{2})', e.get('h') or '')
    clean = lambda t: re.sub(r'([,;\\])', r'\\\1', re.sub(r'\s+', ' ', t or '')).strip()
    lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//agenda-familias-porto//PT', 'BEGIN:VEVENT',
             f'UID:{e["id"]}@agenda-familias-porto',
             'DTSTAMP:' + datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')]
    if m and en == s:
        start = datetime.datetime(s.year, s.month, s.day, int(m.group(1)), int(m.group(2)))
        end = start + datetime.timedelta(hours=1, minutes=30)
        lines += [f'DTSTART;TZID=Europe/Lisbon:{start:%Y%m%dT%H%M%S}', f'DTEND;TZID=Europe/Lisbon:{end:%Y%m%dT%H%M%S}']
    else:
        lines += [f'DTSTART;VALUE=DATE:{s:%Y%m%d}', f'DTEND;VALUE=DATE:{en + datetime.timedelta(days=1):%Y%m%d}']
    if len(days) > 1:
        lines.append('RDATE;TZID=Europe/Lisbon:' + ','.join(f'{d:%Y%m%d}T{start:%H%M%S}' for d in days[1:]) if m else
                     'RDATE;VALUE=DATE:' + ','.join(f'{d:%Y%m%d}' for d in days[1:]))
    lines += [f'SUMMARY:{clean(e["t"])}', f'LOCATION:{clean(", ".join(x for x in [e.get("v"), e.get("a")] if x))}',
              f'DESCRIPTION:{clean(short(e.get("d"), 600))}\\n\\n{url}', f'URL:{url}', 'END:VEVENT', 'END:VCALENDAR']
    out = []
    for line in lines:  # fold at 74 octets as the iCalendar format asks
        b = line.encode('utf-8')
        while len(b) > 74:
            cut = 74
            while (b[cut] & 0xC0) == 0x80:
                cut -= 1
            out.append(b[:cut].decode('utf-8'))
            b = b' ' + b[cut:]
        out.append(b.decode('utf-8'))
    return '\r\n'.join(out) + '\r\n'


def tags(e, lang):
    out = []
    if e.get('p') == 0:
        out.append(('free', ('≈ ' if e.get('ps') == 'estimado' else '') + L('Grátis', lang)))
    if e.get('ags') == 'indicado':
        out.append(('', L(e['agl'], lang)))
    else:
        out.append(('est', L('Idade não indicada', lang)))
    if e.get('sp') and e['sp'] != 'Não indicado':
        out.append(('est', '≈ ' + L(e['sp'], lang)))
    if e.get('ins'):
        out.append(('warn', L('Inscrição', lang)))
    return ''.join(f'<span class="badge {c}">{esc(t)}</span>' for c, t in out)


def extra_rows(e, lang):
    rows = []
    if e.get('ags') == 'indicado':
        rows.append(('Idade', L(e['agl'], lang)))
    if e.get('dur'):
        rows.append(('Duração', e['dur']))
    if e.get('ins'):
        rows.append(('Inscrição', L('Necessária — vê a página original', lang)))
    if e.get('cap'):
        rows.append(('Lotação', f'{e["cap"]}' if lang == 'en' else f'{e["cap"]} pessoas'))
    return ''.join(f'<div><dt>{esc(L(a, lang))}</dt><dd>{esc(b)}</dd></div>' for a, b in rows)


def mini(e, lang):
    letter = esc((e['t'] or '?').strip()[:1] or '?')
    img = f'<img src="{esc(e["i"])}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()">' if e.get('i') else ''
    sub = ' · '.join(x for x in [short_when(e, lang), e.get('v')] if x)
    return (f'<li><a href="../{quote(e["id"])}/"><span class="th" aria-hidden="true">{letter}{img}</span>'
            f'<span><b{PT[lang]}>{esc(e["t"])}</b><small>{esc(sub)}</small></span></a></li>')


def short_when(e, lang):
    s = day(e['s'])
    en = day(e.get('e')) or s
    if not s:
        return ''
    mon = MON_EN if lang == 'en' else MON
    days = next_days(e)
    if days:
        s = en = day(days[0])
    if en and en > s:
        return f'{L("até", lang)} {en.day} {mon[en.month - 1][:3]}'
    return f'{s.day} {mon[s.month - 1][:3]}' + (f', {e["h"]}' if e.get('h') else '')


def during(e, a, b):
    """Is it on, some day from a to b?"""
    if e.get('o'):
        return any(a <= day(d) <= b for d in e['o'])
    return day(e['s']) <= b and (day(e.get('e')) or day(e['s'])) >= a


def related(e, upcoming, lang):
    s = day(e['s'])
    en = day(e.get('e')) or s
    near = [x for x in upcoming if x['id'] != e['id'] and area(x) == area(e)]
    same_day = [x for x in near if (any(during(x, day(d), day(d)) for d in next_days(e)) if e.get('o') else during(x, s, en))][:4]
    ids = {x['id'] for x in same_day}
    same_place = [x for x in near if x['id'] not in ids and x.get('v') and x.get('v') == e.get('v')][:4]
    out = ''
    if same_day:
        out += f'<h2>{L("No mesmo dia", lang)}</h2><ul class="mini">' + ''.join(mini(x, lang) for x in same_day) + '</ul>'
    if same_place:
        out += f'<h2>{L("Mais em", lang)} <span{PT[lang]}>{esc(e["v"])}</span></h2><ul class="mini">' + ''.join(mini(x, lang) for x in same_place) + '</ul>'
    return out


# On English pages, what stays in Portuguese says so (screen readers then read it properly).
PT = {'pt': '', 'en': ' lang="pt"'}

COLORS = {'Palco': 'pink', 'Oficina': 'yellow', 'Histórias': 'lilac', 'Cinema': 'sky', 'Exposição e visita': 'peach',
          'Ar livre e desporto': 'mint', 'Feira e festa': 'lime', 'Férias escolares': 'aqua'}


TILES = {'Palco': 'palco', 'Oficina': 'oficina', 'Histórias': 'historias', 'Cinema': 'cinema', 'Exposição e visita': 'expo',
         'Ar livre e desporto': 'arlivre', 'Feira e festa': 'festa', 'Férias escolares': 'ferias'}


def tile(e):
    return next((TILES[k] for k in e.get('k', []) if k in TILES), 'outro')


def kinds(e, lang):
    return ' · '.join(L(k, lang) for k in e.get('k', []) if k != 'Outro') or L('Outro', lang)


def color(e):
    return next((COLORS[k] for k in e.get('k', []) if k in COLORS), 'sand')


def event_page(tpl, e, upcoming, lang):
    path = f'e/{e["id"]}/'
    url = f'{SITE}/{LANGS[lang]}{path}'
    cc = e.get('cc') or 'Porto'
    where = ', '.join(x for x in [e.get('v'), e.get('a')] if x)
    maps = 'https://www.google.com/maps/search/?api=1&query=' + quote(where + ', ' + cc) if where else ''
    wtext = when_text(e, lang)
    desc_meta = short(f'{wtext} · {e.get("v", "")}. {e.get("d", "")}', 190)
    share_text = f'{e["t"]} — {wtext}, {e.get("v", "")}'
    paras = ''.join(f'<p>{esc(p)}</p>' for p in re.split(r'(?<=[.!?»])\s+(?=[A-ZÁÉÍÓÚÂÊÔÀÇ«])', e.get('d') or '') if p.strip())
    up = '../../' if lang == 'pt' else '../../../'
    translate = ''
    if lang == 'en' and e.get('d'):
        text = quote(short(e['t'] + '\n\n' + e['d'], 1400))
        translate = ('<p class="tr">The description is in Portuguese. <a href="https://translate.google.com/?sl=pt&amp;tl=en&amp;op=translate&amp;text='
                     + text + '" target="_blank" rel="noopener">Translate it with Google</a></p>')
    rep = {
        'A': up, 'HOME': '../../' + AREAS[area(e)]['path'], 'PT': PT[lang], 'TRANSLATE': translate,
        'OTHERLANG': f'../../en/{path}' if lang == 'pt' else f'../../../{path}',
        'ALTPT': esc(f'{SITE}/{path}'), 'ALTEN': esc(f'{SITE}/en/{path}'), 'ICS': f'{up}{path}evento.ics',
        'TITLE': esc(e['t']), 'SUB': esc(e.get('st')), 'DESC_META': esc(desc_meta), 'URL': esc(url),
        'IMG': esc(e.get('i')), 'WHEN': esc(wtext), 'VENUE': esc(e.get('v')), 'ADDRESS': esc(e.get('a')),
        'MAPS': esc(maps), 'TAGS': tags(e, lang), 'BODY': paras, 'SRC': esc(e['u']), 'MORE': esc(e.get('m')),
        'END': esc((day(e.get('e')) or day(e['s'])).isoformat()), 'DAYS': esc(','.join(e.get('o') or [])),
        'WA': esc('https://wa.me/?text=' + quote(share_text + '\n' + url)),
        'SHARE_TEXT': esc(share_text),
        'START': esc(day(e['s']).isoformat()), 'ID': esc(e['id']),
        'PRICE': esc(L('Gratuito' if e.get('p') == 0 else (e.get('pl') or 'Por confirmar'), lang)),
        'EXTRA': extra_rows(e, lang), 'SRCNAME': esc(L(e.get('src') or 'Agenda Porto', lang)), 'CC': esc(L(cc, lang)),
        'RELATED': related(e, upcoming, lang), 'COLOR': color(e), 'TILE': tile(e), 'KINDS': esc(kinds(e, lang)),
    }
    out = tpl
    # Drop optional blocks whose value is empty.
    for k in ['IMG', 'SUB', 'ADDRESS', 'MAPS', 'MORE']:
        out = re.sub(r'<!--if %s-->(.*?)<!--/if-->' % k, '' if not rep[k] else r'\1', out, flags=re.S)
    return fill(out, rep)


def tagline(lst, key, lang):
    """E.g. '82 programas para miúdos no Porto, na Maia, em Gaia e em Vila do Conde. Atualizado à segunda e à quinta.'"""
    city = AREAS[key]['city']
    n = collections.Counter(e.get('cc') or 'Porto' for e in lst)
    ccs = sorted(n, key=lambda c: (c != city, -n[c], c)) or [city]
    if lang == 'en':
        names = [L(c, lang) for c in ccs]
        where = 'in ' + (', '.join(names[:-1]) + ' and ' + names[-1] if len(names) > 1 else names[0])
        if len(ccs) > 5:
            where = f'in and around {L(city, lang)}'
        return f'{len(lst)} things to do with kids {where}. Updated on Mondays and Thursdays.'
    pre = [{'Porto': 'no Porto', 'Maia': 'na Maia', 'Amadora': 'na Amadora', 'Barreiro': 'no Barreiro', 'Seixal': 'no Seixal', 'Montijo': 'no Montijo'}.get(c, 'em ' + c) for c in ccs]
    where = pre[0] if len(pre) == 1 else ', '.join(pre[:-1]) + ' e ' + pre[-1]
    if len(ccs) > 5:
        where = pre[0] + ' e arredores'
    return f'{len(lst)} programas para miúdos {where}. Atualizado à segunda e à quinta.'


# Start page only: opens in the area and language chosen last time. Links with something after the
# address (saved events, old site) and clicks from inside the site stay where they are.
JUMP = """<script>
try {
  if (!location.hash && !location.search && !document.referrer.startsWith(location.origin)) {
    const to = (localStorage.getItem('lingua') === 'en' ? 'en/' : '') + (localStorage.getItem('cidade') === 'lisboa' ? 'lisboa/' : '');
    if (to) location.replace(to);
  }
} catch (e) {}
</script>
"""


def agenda_page(tpl, lists, key, lang, stamp):
    a, lst = AREAS[key], lists[key]
    other = next(k for k in AREAS if k != key)
    path = LANGS[lang] + a['path']
    root = '../' * path.count('/')                      # from this page to the top of the site
    home = '../' * a['path'].count('/')                 # to the start page in this language
    city, name = L(a['city'], lang), 'Agenda das famílias'
    if lang == 'en':
        title = f'{name} · Things to do with kids in {city}'
        desc = f'Family events in {city} by day, with filters for age, price, rainy days and type of activity.'
    else:
        title = f'{name} · {city}'
        desc = f'O que fazer com os miúdos {"no Porto" if key == "porto" else "em Lisboa"}: eventos por dia, com filtros de idade, preço, dia de chuva e tipo de atividade.'
    nav = ''.join(f'<a href="{(home + AREAS[k]["path"]) or "./"}" data-area="{k}"{" aria-current=page" if k == key else ""}>{L(AREAS[k]["city"], lang)}</a>' for k in AREAS)
    show = {t for e in lst for t in [e.get('cc') or 'Porto', e.get('agl'), e.get('sp'), *e.get('k', [])] if t} | {'Outro', 'Férias escolares'}
    tr = {t: L(t, lang) for t in sorted(show) if L(t, lang) != t}
    js = lambda x: json.dumps(x, ensure_ascii=False).replace('</', '<\\/')
    t = fill(tpl, {
        'A': root, 'P': home, 'PT': PT[lang], 'AREA': key, 'CITY': a['city'], 'COORDS': a['coords'], 'OTHERKEY': other,
        'IN_OTHER': f"in {L(AREAS[other]['city'], lang)}" if lang == 'en' else {'porto': 'no Porto', 'lisboa': 'em Lisboa'}[other],
        'OTHERAREA': home + AREAS[other]['path'] or './', 'OTHERLANG': root + LANGS['en' if lang == 'pt' else 'pt'] + a['path'] or './',
        'ALTPT': f'{SITE}/{a["path"]}', 'ALTEN': f'{SITE}/en/{a["path"]}', 'PAGEURL': f'{SITE}/{path}',
        'PAGETITLE': esc(title), 'PAGEDESC': esc(desc), 'CITYNAV': nav, 'TAGLINE': esc(tagline(lst, key, lang)),
        'JUMP': JUMP if not path else '',
    })
    return (t.replace('/*TR*/{}', js(tr)).replace('/*OTHER*/[]', js([e['id'] for e in lists[other]]))
            .replace('/*UPDATED*/', stamp).replace('/*DATA*/[]', js(lst)))


def write(path, text, newline=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, 'w', encoding='utf-8', newline=newline).write(text)


def main():
    events = [e for e in json.load(open(DATA, encoding='utf-8')) if ID_RE.match(e.get('id', '')) and day(e.get('s'))]
    today = datetime.date.today().isoformat()
    upcoming = [e for e in events if ((e.get('e') or e['s'])[:10]) >= today]
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    read = lambda name: open(os.path.join(TPL, name), encoding='utf-8').read()

    os.makedirs(DOCS, exist_ok=True)
    for sub in ('vendor', 'fonts', 'shapes'):
        src = os.path.join(TPL, sub)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(DOCS, sub), dirs_exist_ok=True)

    # Agenda pages: upcoming only, short descriptions.
    lists = {k: [dict(e, d=short(e.get('d'), 1500)) for e in upcoming if area(e) == k] for k in AREAS}
    ids = {e['id'] for e in events}
    for lang, pre in LANGS.items():
        out = os.path.join(DOCS, pre)
        tpl = words(read('template.html').replace('{{WORDMARK}}', read('wordmark.html').strip()), lang)
        for key, a in AREAS.items():
            write(os.path.join(out, a['path'], 'index.html'), agenda_page(tpl, lists, key, lang, stamp))

        # The suggestion form and the about page.
        about = '<p>The site is in English, but the titles and descriptions of the events stay in Portuguese, as the organisers wrote them. Each event page has a link to translate them with Google.</p>\n'
        for page in ('sugerir', 'sobre'):
            write(os.path.join(out, page, 'index.html'), fill(words(read(page + '.html'), lang), {
                'A': '../' * (1 + pre.count('/')), 'OTHERLANG': f'../en/{page}/' if lang == 'pt' else f'../../{page}/',
                'ALTPT': f'{SITE}/{page}/', 'ALTEN': f'{SITE}/en/{page}/', 'ABOUTLANG': about if lang == 'en' else ''}))

        # One page per event; the calendar file is the same in both languages.
        tpl = words(read('event.html'), lang)
        edir = os.path.join(out, 'e')
        for e in events:
            write(os.path.join(edir, e['id'], 'index.html'), event_page(tpl, e, upcoming, lang))
            if lang == 'pt':
                write(os.path.join(edir, e['id'], 'evento.ics'), ics(e, f'{SITE}/e/{e["id"]}/'), newline='')
        for name in os.listdir(edir):
            if name not in ids and ID_RE.match(name):
                shutil.rmtree(os.path.join(edir, name))
    print('built ' + ', '.join(f'{AREAS[k]["city"]} ({len(v)} upcoming)' for k, v in lists.items()) + f' and {len(ids)} event pages, in Portuguese and English')


if __name__ == '__main__':
    main()
