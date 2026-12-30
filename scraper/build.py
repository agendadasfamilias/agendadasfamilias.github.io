"""Build the site in docs/: the agenda, one page per event (e/<id>/), the form and the about page.

One agenda (docs/) for the whole country, filtered by region on the page itself; docs/porto/ and
docs/lisboa/ only open it with that region chosen. Everything exists twice: in Portuguese and, under
docs/en/, in English. The templates in site/ are written in Portuguese with each phrase marked
{~like this~}; site/en.json has the English for each one. The events come in Portuguese;
data/traducoes.json has their automatic translation (see traducao/), shown on the English pages.

Each event page has its own title, description and image in the link preview
(Open Graph), so a link sent by WhatsApp or Messenger shows the event, plus an
.ics file to add it to a phone calendar.
"""
import collections, datetime, html, json, os, re, shutil, sys
from urllib.parse import quote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import horarios

ROOT = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.environ.get('SITE_URL', 'https://agendadasfamilias.github.io').rstrip('/')
DATA = os.path.join(ROOT, 'data', 'events.json')
DOCS = os.path.join(ROOT, 'docs')
TPL = os.path.join(ROOT, 'site')

# Regions, in the order shown. To add one: its name, where to read the weather, and its towns.
# A town in no region goes to «Outras zonas», so nothing is lost.
REGIONS = {
    'porto': dict(name='Porto e arredores', at='latitude=41.15&longitude=-8.61', inside='no Porto e arredores',
                  towns=['Porto', 'Gaia', 'Matosinhos', 'Maia', 'Gondomar', 'Valongo', 'Vila do Conde', 'Póvoa de Varzim', 'Espinho',
                         'Santa Maria da Feira', 'Santo Tirso', 'Trofa', 'Paredes', 'São João da Madeira', 'Oliveira de Azeméis', 'Arouca', 'Vale de Cambra', 'Penafiel']),
    'lisboa': dict(name='Lisboa e arredores', at='latitude=38.72&longitude=-9.14', inside='em Lisboa e arredores',
                   towns=['Lisboa', 'Oeiras', 'Cascais', 'Sintra', 'Amadora', 'Odivelas', 'Loures', 'Mafra', 'Vila Franca de Xira', 'Azambuja', 'Torres Vedras']),
    'setubal': dict(name='Setúbal e Margem Sul', at='latitude=38.52&longitude=-8.89', inside='em Setúbal e na Margem Sul',
                    towns=['Setúbal', 'Almada', 'Seixal', 'Barreiro', 'Moita', 'Montijo', 'Alcochete', 'Palmela', 'Sesimbra', 'Grândola', 'Alcácer do Sal', 'Santiago do Cacém', 'Sines']),
    'braga': dict(name='Braga e arredores', at='latitude=41.55&longitude=-8.42', inside='em Braga e arredores',
                  towns=['Braga', 'Guimarães', 'Barcelos', 'Famalicão', 'Vila Nova de Famalicão', 'Esposende', 'Fafe', 'Vizela', 'Vila Verde', 'Amares',
                         'Póvoa de Lanhoso', 'Terras de Bouro', 'Vieira do Minho', 'Cabeceiras de Basto', 'Celorico de Basto']),
    'aveiro': dict(name='Aveiro e arredores', at='latitude=40.64&longitude=-8.65', inside='em Aveiro e arredores',
                   towns=['Aveiro', 'Ílhavo', 'Vagos', 'Ovar', 'Murtosa', 'Estarreja', 'Águeda', 'Albergaria-a-Velha', 'Oliveira do Bairro', 'Anadia', 'Mealhada', 'Sever do Vouga']),
    'coimbra': dict(name='Coimbra e arredores', at='latitude=40.21&longitude=-8.43', inside='em Coimbra e arredores',
                    towns=['Coimbra', 'Figueira da Foz', 'Cantanhede', 'Montemor-o-Velho', 'Condeixa-a-Nova', 'Lousã', 'Miranda do Corvo', 'Penacova', 'Penela', 'Soure', 'Mira',
                           'Oliveira do Hospital', 'Arganil', 'Góis', 'Tábua', 'Pampilhosa da Serra', 'Vila Nova de Poiares']),
    'viana': dict(name='Viana do Castelo e arredores', at='latitude=41.69&longitude=-8.83', inside='em Viana do Castelo e arredores',
                  towns=['Viana do Castelo', 'Ponte de Lima', 'Ponte da Barca', 'Arcos de Valdevez', 'Caminha', 'Vila Nova de Cerveira', 'Valença', 'Monção', 'Melgaço', 'Paredes de Coura']),
    'leiria': dict(name='Leiria e arredores', at='latitude=39.74&longitude=-8.81', inside='em Leiria e arredores',
                   towns=['Leiria', 'Marinha Grande', 'Batalha', 'Porto de Mós', 'Pombal', 'Alcobaça', 'Nazaré', 'Caldas da Rainha', 'Óbidos', 'Peniche', 'Bombarral', 'Ansião',
                          'Alvaiázere', 'Figueiró dos Vinhos', 'Pedrógão Grande', 'Castanheira de Pera']),
    'santarem': dict(name='Santarém e arredores', at='latitude=39.24&longitude=-8.69', inside='em Santarém e arredores',
                     towns=['Santarém', 'Tomar', 'Torres Novas', 'Ourém', 'Abrantes', 'Entroncamento', 'Almeirim', 'Alpiarça', 'Benavente', 'Cartaxo', 'Chamusca', 'Constância', 'Coruche',
                            'Ferreira do Zêzere', 'Golegã', 'Mação', 'Rio Maior', 'Salvaterra de Magos', 'Sardoal', 'Vila Nova da Barquinha']),
    'faro': dict(name='Faro e Algarve', at='latitude=37.02&longitude=-7.93', inside='em Faro e no resto do Algarve',
                 towns=['Faro', 'Loulé', 'Olhão', 'Tavira', 'Portimão', 'Lagos', 'Lagoa', 'Silves', 'Albufeira', 'São Brás de Alportel', 'Vila Real de Santo António', 'Castro Marim', 'Alcoutim',
                        'Monchique', 'Aljezur', 'Vila do Bispo']),
    'madeira': dict(name='Madeira e Porto Santo', at='latitude=32.65&longitude=-16.91', inside='na Madeira e no Porto Santo',
                    towns=['Funchal', 'Câmara de Lobos', 'Santa Cruz', 'Machico', 'Santana', 'São Vicente', 'Porto Moniz', 'Calheta', 'Ponta do Sol', 'Ribeira Brava', 'Porto Santo', 'Madeira']),
    'acores': dict(name='Açores', at='latitude=37.74&longitude=-25.67', inside='nos Açores', towns=['Ponta Delgada', 'Angra do Heroísmo', 'Ribeira Grande', 'Praia da Vitória', 'Horta']),
    'outras': dict(name='Outras zonas', at='', inside='noutras zonas', towns=[]),
}
LANGS = {'pt': '', 'en': 'en/'}
EN = json.load(open(os.path.join(TPL, 'en.json'), encoding='utf-8'))
try:
    TRANSLATED = json.load(open(os.path.join(ROOT, 'data', 'traducoes.json'), encoding='utf-8'))
except (OSError, ValueError):
    TRANSLATED = {}

MON = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto',
       'setembro', 'outubro', 'novembro', 'dezembro']
DOW = ['segunda-feira', 'terça-feira', 'quarta-feira', 'quinta-feira', 'sexta-feira', 'sábado', 'domingo']
MON_EN = 'January February March April May June July August September October November December'.split()
DOW_EN = 'Monday Tuesday Wednesday Thursday Friday Saturday Sunday'.split()
ID_RE = re.compile(r'^[a-z0-9][a-z0-9_-]{0,150}$')

esc = lambda s: html.escape(str(s or ''), quote=True)


def day(iso):
    try:
        return datetime.date.fromisoformat((iso or '')[:10])
    except ValueError:
        return None


def places():
    try:
        return json.load(open(os.path.join(ROOT, 'data', 'locais.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def spot(e, known):
    """[lat, lon], with a 1 at the end when it is only the neighbourhood or the town (see places.py)."""
    town = e.get('cc') or 'Porto'
    p = known.get(f'{town}|{e.get("v") or ""}') or known.get(f'{town}|')
    return {} if not p else {'at': p[:2] + ([] if p[2] in ('local', 'mao') else [1])}


def region(e):
    cc = e.get('cc') or 'Porto'
    return next((k for k, r in REGIONS.items() if cc in r['towns']), 'outras')


def L(text, lang):
    """A short phrase in the page's language: filter names, ages, labels."""
    if lang == 'pt' or not text:
        return text
    if text in EN:
        return EN[text]
    return re.sub(r'\banos\b', 'years', text) if re.fullmatch(r'[\d–+ ]+anos', text) else re.sub('meses$', 'months', text) if re.fullmatch(r'[\d–]+ meses', text) else text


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


def sessions(e):
    """Reads the source's timetable into the event: hs = the times, when there are several on every day; hd = {day: times},
    when they change with the day; hv = it has several, but the text does not say it clearly enough."""
    if not e.get('hx'):
        return
    got = horarios.slots(e['hx'], e['s'], e.get('e'), e.get('o') or [])
    if got and '*' in got:
        if e.get('h') and e['h'] not in got['*']:
            return
        e['h'] = got['*'][0]
        if len(got['*']) > 1:
            e['hs'] = got['*']
    elif got:
        e['hd'], e['h'] = got, ''
        if re.search(r'escolas', horarios.norm(e['hx'])):       # the other days are only for schools
            e['o'] = list(got)
    elif not e.get('h') and len(re.findall(horarios.TIME, horarios.norm(e['hx']))) > 2:
        e['hv'] = 1


def times_text(times, lang):
    """«11:00», «11:00, 15:00 e 17:00», «9 sessões a partir das 10:30»."""
    if len(times) > 6:
        return f'{len(times)} sessions from {times[0]}' if lang == 'en' else f'{len(times)} sessões a partir das {times[0]}'
    return ', '.join(times[:-1]) + (' and ' if lang == 'en' else ' e ') + times[-1] if len(times) > 1 else ''.join(times)


def hours_text(e, lang):
    return times_text(e.get('hs') or ([e['h']] if e.get('h') else []), lang)


def when_text(e, lang='pt'):
    s, en = day(e['s']), day(e.get('e')) or day(e['s'])
    if en and s and en < s:
        en = s
    hours = hours_text(e, lang)
    if e.get('hd') and (en == s or len(next_days(e)) == 1):
        hours = times_text(e['hd'].get((next_days(e) or [e['s'][:10]])[0], []), lang)
    t = f' · {hours}' if hours else ''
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
    # With several sessions the entry takes the whole day and lists them: this does not know which one you chose.
    several = e.get('hs') or e.get('hd') or e.get('hv')
    zone = 'Atlantic/Azores' if region(e) == 'acores' else 'Europe/Lisbon'      # Madeira keeps Lisbon time
    m = None if several else re.match(r'([01]?\d|2[0-3])[:h]([0-5]\d)', e.get('h') or '')
    clean = lambda t: re.sub(r'([,;\\])', r'\\\1', re.sub(r'\s+', ' ', t or '')).strip()
    lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//agenda-familias-porto//PT', 'BEGIN:VEVENT',
             f'UID:{e["id"]}@agenda-familias-porto',
             'DTSTAMP:' + datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')]
    if m and en == s:
        start = datetime.datetime(s.year, s.month, s.day, int(m.group(1)), int(m.group(2)))
        end = start + datetime.timedelta(hours=1, minutes=30)
        lines += [f'DTSTART;TZID={zone}:{start:%Y%m%dT%H%M%S}', f'DTEND;TZID={zone}:{end:%Y%m%dT%H%M%S}']
    else:
        lines += [f'DTSTART;VALUE=DATE:{s:%Y%m%d}', f'DTEND;VALUE=DATE:{en + datetime.timedelta(days=1):%Y%m%d}']
    if len(days) > 1:
        lines.append(f'RDATE;TZID={zone}:' + ','.join(f'{d:%Y%m%d}T{start:%H%M%S}' for d in days[1:]) if m else
                     'RDATE;VALUE=DATE:' + ','.join(f'{d:%Y%m%d}' for d in days[1:]))
    lines += [f'SUMMARY:{clean(e["t"])}', f'LOCATION:{clean(", ".join(x for x in [e.get("v"), e.get("a")] if x))}',
              f'DESCRIPTION:{clean("Horário: " + e["hx"]) + chr(92) + "n" + chr(92) + "n" if several else ""}{clean(short(e.get("d"), 600))}\\n\\n{url}', f'URL:{url}', 'END:VEVENT', 'END:VCALENDAR']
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
    if e.get('q'):
        out.append(('est', '≈ ' + L('Para famílias', lang)))
    if e.get('ins'):
        out.append(('warn', L('Inscrição', lang)))
    return ''.join(f'<span class="badge {c}">{esc(t)}</span>' for c, t in out)


def extra_rows(e, lang):
    rows = []
    # Not when it only repeats what «Quando» already says.
    if e.get('hx') and not (e.get('hs') and len(e['hs']) < 5 and not re.sub(horarios.TIME + r'|[\s+·,/]|\be\b', '', horarios.norm(e['hx']))):
        rows.append(('Horário', e['hx']))
    if e.get('ags') == 'indicado':
        rows.append(('Idade', L(e['agl'], lang)))
    if e.get('dur'):
        rows.append(('Duração', e['dur']))
    if e.get('ins'):
        rows.append(('Inscrição', L('Necessária — vê a página original', lang)))
    if e.get('cap'):
        rows.append(('Lotação', f'{e["cap"]}' if lang == 'en' else f'{e["cap"]} pessoas'))
    return ''.join(f'<div><dt>{esc(L(a, lang))}</dt><dd>{"<br>".join(esc(x) for x in b.split(" · ")) if a == "Horário" else esc(b)}</dd></div>' for a, b in rows)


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
    return f'{s.day} {mon[s.month - 1][:3]}' + (f', {hours_text(e, lang)}' if e.get('h') else '')


def during(e, a, b):
    """Is it on, some day from a to b?"""
    if e.get('o'):
        return any(a <= day(d) <= b for d in e['o'])
    return day(e['s']) <= b and (day(e.get('e')) or day(e['s'])) >= a


def related(e, upcoming, lang):
    s = day(e['s'])
    en = day(e.get('e')) or s
    near = [x for x in upcoming if x['id'] != e['id'] and region(x) == region(e)]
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


def paragraphs(text):
    return ''.join(f'<p>{esc(p)}</p>' for p in re.split(r'(?<=[.!?»])\s+(?=[A-ZÁÉÍÓÚÂÊÔÀÇ«])', text or '') if p.strip())


def english(e):
    """The automatic translation of an event: {'t', 'st', 'd'}, with '' where there is none or it is the same."""
    tr = TRANSLATED.get(e['id']) or {}
    same = lambda a, b: re.sub(r'\W', '', a or '').lower() == re.sub(r'\W', '', b or '').lower()
    return {k: '' if same(tr.get(k), e.get(k)) else tr[k] for k in ('t', 'st', 'd')} if tr else {'t': '', 'st': '', 'd': ''}


IMAGES = {}                                             # filled in main(): see images.py


def share_image(e, lang):
    """The picture for link previews: the organiser's if images.py found it good, otherwise our tiles."""
    ok, w, h = (IMAGES.get(e.get('i')) or [0, 0, 0])[:3]
    url, w, h = (e['i'], w, h) if ok else (f'{SITE}/partilha/{tile(e)}-{lang}.png', 1200, 630)
    return {'SHAREIMG': esc(url), 'SHAREW': str(w), 'SHAREH': str(h)}


def norm_place(v):
    """False for «Vários locais», which no map can find."""
    return not re.match(r'(?i)v[áa]rios\b|online\b', v or '')


def event_page(tpl, e, upcoming, lang):
    path = f'e/{e["id"]}/'
    url = f'{SITE}/{LANGS[lang]}{path}'
    cc = e.get('cc') or 'Porto'
    where = ', '.join(x for x in [e.get('v'), e.get('a')] if x)
    maps = 'https://www.google.com/maps/search/?api=1&query=' + quote(where + ', ' + cc) if where and norm_place(e.get('v')) else ''
    wtext = when_text(e, lang)
    tr = english(e) if lang == 'en' else {'t': '', 'st': '', 'd': ''}
    desc_meta = short(f'{wtext} · {e.get("v", "")}. {tr["d"] or e.get("d", "")}', 190)
    share_text = f'{e["t"]} — {wtext}, {e.get("v", "")}'
    up = '../../' if lang == 'pt' else '../../../'
    body = f'<div class="body"{PT[lang]}>{paragraphs(e.get("d"))}</div>'
    if tr['d']:
        body = (f'<div class="body">{paragraphs(tr["d"])}</div><p class="tr">Automatic translation: it can have mistakes.</p>'
                f'<details class="orig"><summary>Original text, in Portuguese</summary>{body}</details>')
    elif lang == 'en' and e.get('d'):
        text = quote(short(e['t'] + '\n\n' + e['d'], 1400))
        body = ('<p class="tr">The description is in Portuguese. <a href="https://translate.google.com/?sl=pt&amp;tl=en&amp;op=translate&amp;text='
                + text + '" target="_blank" rel="noopener">Translate it with Google</a></p>' + body)
    rep = {
        'A': up, 'HOME': '../../', 'PT': PT[lang],
        'TT': esc(' · '.join(x for x in (tr['t'], tr['st']) if x)),
        'OTHERLANG': f'../../en/{path}' if lang == 'pt' else f'../../../{path}',
        'ALTPT': esc(f'{SITE}/{path}'), 'ALTEN': esc(f'{SITE}/en/{path}'), 'ICS': f'{up}{path}evento.ics',
        'TITLE': esc(e['t']), 'SUB': esc(e.get('st')), 'DESC_META': esc(desc_meta), 'URL': esc(url),
        **share_image(e, lang),
        'IMG': esc(e.get('i')), 'WHEN': esc(wtext), 'VENUE': esc(e.get('v')), 'ADDRESS': esc(e.get('a')),
        'MAPS': esc(maps), 'TAGS': tags(e, lang), 'BODY': body, 'SRC': esc(e['u']), 'MORE': esc(e.get('m')),
        'END': esc((day(e.get('e')) or day(e['s'])).isoformat()), 'DAYS': esc(','.join(e.get('o') or [])),
        'WA': esc('https://wa.me/?text=' + quote(share_text + '\n' + url)),
        'SHARE_TEXT': esc(share_text),
        'START': esc(day(e['s']).isoformat()), 'ID': esc(e['id']),
        'PRICE': esc(L('Gratuito' if e.get('p') == 0 else (e.get('pl') or 'Por confirmar'), lang)),
        'SEE': 'See on' if lang == 'en' else 'Ver no' if re.match(r'(Acontece|Balleteatro|Batalha|Cascais 360|Centro|Cineteatro|Fórum|LU\.CA|Museu|Teatro|Theatro|Visit Maia|gnration)', e.get('src') or '') else 'Ver na',
        'EXTRA': extra_rows(e, lang), 'SRCNAME': esc(L(e.get('src') or 'Agenda Porto', lang)), 'CC': esc(L(cc, lang)),
        'RELATED': related(e, upcoming, lang), 'COLOR': color(e), 'TILE': tile(e), 'KINDS': esc(kinds(e, lang)),
    }
    out = tpl
    # Drop optional blocks whose value is empty.
    for k in ['IMG', 'TT', 'SUB', 'ADDRESS', 'MAPS', 'MORE']:
        out = re.sub(r'<!--if %s-->(.*?)<!--/if-->' % k, '' if not rep[k] else r'\1', out, flags=re.S)
    return fill(out, rep)


def tagline(lst, lang):
    """E.g. '252 programas para miúdos em 10 regiões de Portugal. Atualizado à segunda e à quinta.'"""
    if lang == 'en':
        return f'{len(lst)} things to do with kids in {len(REGIONS) - 1} regions of Portugal. Updated on Mondays and Thursdays.'
    return f'{len(lst)} programas para miúdos em {len(REGIONS) - 1} regiões de Portugal. Atualizado à segunda e à quinta.'


# Start page only: opens in the language chosen last time. Links with something after the address
# (saved events, a region) and clicks from inside the site stay where they are.
JUMP = """<script>
try {
  if (!location.hash && !location.search && !document.referrer.startsWith(location.origin) && localStorage.getItem('lingua') === 'en') location.replace('en/');
} catch (e) {}
</script>
"""

# docs/lisboa/ and the like: a page with its own title and preview, for sharing, that opens the agenda
# with that region chosen (and keeps old links working).
DOOR = """<!DOCTYPE html>
<html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><meta name="description" content="{desc}">
<meta property="og:title" content="{title}"><meta property="og:description" content="{desc}">
<meta property="og:image" content="{site}/partilha/site.png"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta name="twitter:card" content="summary_large_image"><meta property="og:url" content="{url}"><link rel="canonical" href="{url}">
<script>location.replace('../?onde={key}' + location.search.replace('?', '&') + location.hash)</script></head>
<body><p><a href="../?onde={key}">{title}</a></p></body></html>
"""


def js(x):
    return json.dumps(x, ensure_ascii=False).replace('</', '<\\/')


def regions(lst, lang):
    """The regions that have events: {key: {n, c, at}}; towns by number of events, the main one first."""
    out = {}
    for k, r in REGIONS.items():
        n = collections.Counter(e.get('cc') or 'Porto' for e in lst if region(e) == k)
        if n:
            main_town = r['towns'][0] if r['towns'] else ''
            out[k] = dict(n=L(r['name'], lang), c=sorted(n, key=lambda c: (c != main_town, -n[c], c)), at=r['at'])
    return out


def agenda_page(tpl, lst, lang, stamp):
    root = '../' * LANGS[lang].count('/')               # from this page to the top of the site
    name = 'Agenda das famílias'
    if lang == 'en':
        title = f'{name} · Kids’ events in Portugal, by day, age and price'
        desc = f'Family events in {len(REGIONS) - 1} regions of Portugal by day, with filters for place, age, price, rainy days and type of activity.'
        for e in lst:
            tr = english(e)
            e.update(d=short(tr['d'] or e.get('d'), 1500), **({'tt': tr['t']} if tr['t'] else {}))
    else:
        title = f'{name} · Eventos para miúdos, por dia, idade e preço'
        desc = f'Eventos para famílias em {len(REGIONS) - 1} regiões de Portugal, por dia, com filtros de zona, idade, preço, dia de chuva e tipo de atividade.'
    show = {t for e in lst for t in [e.get('cc') or 'Porto', e.get('agl'), e.get('sp'), *e.get('k', [])] if t} | {'Outro', 'Férias escolares'}
    tr = {t: L(t, lang) for t in sorted(show) if L(t, lang) != t}
    t = fill(tpl, {
        'A': root, 'P': '', 'SITE': SITE, 'PT': PT[lang], 'OTHERLANG': root + LANGS['en' if lang == 'pt' else 'pt'] or './',
        'ALTPT': f'{SITE}/', 'ALTEN': f'{SITE}/en/', 'PAGEURL': f'{SITE}/{LANGS[lang]}',
        'PAGETITLE': esc(title), 'PAGEDESC': esc(desc), 'TAGLINE': esc(tagline(lst, lang)), 'JUMP': JUMP if lang == 'pt' else '',
    })
    return (t.replace('/*TR*/{}', js(tr)).replace('/*REG*/{}', js(regions(lst, lang)))
            .replace('/*UPDATED*/', stamp).replace('/*DATA*/[]', js(lst)))


def write(path, text, newline=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, 'w', encoding='utf-8', newline=newline).write(text)


def main():
    events = [e for e in json.load(open(DATA, encoding='utf-8')) if ID_RE.match(e.get('id', '')) and day(e.get('s'))]
    for e in events:
        sessions(e)
    today = datetime.date.today().isoformat()
    upcoming = [e for e in events if ((e.get('e') or e['s'])[:10]) >= today]
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    read = lambda name: open(os.path.join(TPL, name), encoding='utf-8').read()

    try:
        IMAGES.update(json.load(open(os.path.join(os.path.dirname(DATA), 'imagens.json'), encoding='utf-8')))
    except (OSError, ValueError):
        pass

    os.makedirs(DOCS, exist_ok=True)
    for sub in ('vendor', 'fonts', 'shapes', 'partilha'):
        src = os.path.join(TPL, sub)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(DOCS, sub), dirs_exist_ok=True)

    # Agenda pages: upcoming only, short descriptions.
    ids, known = {e['id'] for e in events}, places()
    for lang, pre in LANGS.items():
        out = os.path.join(DOCS, pre)
        tpl = words(read('template.html').replace('{{WORDMARK}}', read('wordmark.html').strip()), lang)
        write(os.path.join(out, 'index.html'), agenda_page(tpl, [dict(e, d=short(e.get('d'), 1500), **spot(e, known)) for e in upcoming], lang, stamp))
        for key in [k for k in REGIONS if k != 'outras']:
            name = L(REGIONS[key]['name'], lang)
            write(os.path.join(out, key, 'index.html'), DOOR.format(
                lang=lang, key=key, site=SITE, url=f'{SITE}/{pre}{key}/', title=esc(f'Agenda das famílias · {name}'),
                desc=esc(f'Things to do with kids: {name}, by day, with filters for age, price and rainy days.' if lang == 'en' else
                         f'O que fazer com os miúdos {REGIONS[key]["inside"]}: eventos por dia, com filtros de idade, preço e dia de chuva.')))

        # The suggestion form and the about page.
        about = '<p>The site is in English, but the organisers write their events in Portuguese. The English titles and descriptions are automatic translations and can have mistakes; each event page also has the original text.</p>\n'
        for page in ('sugerir', 'sobre'):
            write(os.path.join(out, page, 'index.html'), fill(words(read(page + '.html'), lang), {
                'A': '../' * (1 + pre.count('/')), 'SITE': SITE, 'OTHERLANG': f'../en/{page}/' if lang == 'pt' else f'../../{page}/',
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
    n = collections.Counter(region(e) for e in upcoming)
    print('built ' + ', '.join(f'{REGIONS[k]["name"]} ({v} upcoming)' for k, v in n.items()) + f' and {len(ids)} event pages, in Portuguese and English; '
          f'{sum(bool(TRANSLATED.get(e["id"])) for e in upcoming)} of {len(upcoming)} translated')


if __name__ == '__main__':
    main()
