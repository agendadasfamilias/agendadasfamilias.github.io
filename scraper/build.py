"""Build the site in docs/: the agenda (index.html) and one page per event (e/<id>/).

Each event page has its own title, description and image in the link preview
(Open Graph), so a link sent by WhatsApp or Messenger shows the event, plus an
.ics file to add it to a phone calendar.
"""
import collections, datetime, html, json, os, re, shutil, sys
from urllib.parse import quote

ROOT = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.environ.get('SITE_URL', 'https://danieltsantos.github.io/agenda-familias-porto').rstrip('/')
DATA = os.path.join(ROOT, 'data', 'events.json')
DOCS = os.path.join(ROOT, 'docs')
TPL = os.path.join(ROOT, 'site')

MON = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto',
       'setembro', 'outubro', 'novembro', 'dezembro']
DOW = ['segunda-feira', 'terça-feira', 'quarta-feira', 'quinta-feira', 'sexta-feira', 'sábado', 'domingo']
ID_RE = re.compile(r'^[a-z0-9][a-z0-9-]{0,150}$')

esc = lambda s: html.escape(str(s or ''), quote=True)


def day(iso):
    try:
        return datetime.date.fromisoformat((iso or '')[:10])
    except ValueError:
        return None


def nice(d):
    return f'{DOW[d.weekday()]}, {d.day} de {MON[d.month - 1]}'


def when_text(e):
    s, en = day(e['s']), day(e.get('e')) or day(e['s'])
    if en and s and en < s:
        en = s
    t = f' · {e["h"]}' if e.get('h') else ''
    if not s:
        return ''
    if en == s:
        return nice(s) + t
    return f'De {s.day} de {MON[s.month - 1]} a {en.day} de {MON[en.month - 1]}{t}'


def short(text, n):
    text = re.sub(r'\s+', ' ', text or '').strip()
    return text if len(text) <= n else text[:n].rsplit(' ', 1)[0] + '…'


def ics(e, url):
    s = day(e['s'])
    en = day(e.get('e')) or s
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


def tags(e):
    out = []
    if e.get('p') == 0:
        out.append(('free', ('≈ ' if e.get('ps') == 'estimado' else '') + 'Grátis'))
    if e.get('ags') == 'indicado':
        out.append(('', e['agl']))
    else:
        out.append(('est', 'Idade não indicada'))
    if e.get('sp') and e['sp'] != 'Não indicado':
        out.append(('est', '≈ ' + e['sp']))
    if e.get('ins'):
        out.append(('warn', 'Inscrição'))
    return ''.join(f'<span class="badge {c}">{esc(t)}</span>' for c, t in out)


def extra_rows(e):
    rows = []
    if e.get('ags') == 'indicado':
        rows.append(('Idade', e['agl']))
    if e.get('dur'):
        rows.append(('Duração', e['dur']))
    if e.get('ins'):
        rows.append(('Inscrição', 'Necessária — vê a página original'))
    if e.get('cap'):
        rows.append(('Lotação', f'{e["cap"]} pessoas'))
    return ''.join(f'<div><dt>{esc(a)}</dt><dd>{esc(b)}</dd></div>' for a, b in rows)


def mini(e):
    letter = esc((e['t'] or '?').strip()[:1] or '?')
    img = f'<img src="{esc(e["i"])}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()">' if e.get('i') else ''
    sub = ' · '.join(x for x in [short_when(e), e.get('v')] if x)
    return (f'<li><a href="../{quote(e["id"])}/"><span class="th" aria-hidden="true">{letter}{img}</span>'
            f'<span><b>{esc(e["t"])}</b><small>{esc(sub)}</small></span></a></li>')


def short_when(e):
    s = day(e['s'])
    en = day(e.get('e')) or s
    if not s:
        return ''
    if en and en > s:
        return f'até {en.day} {MON[en.month - 1][:3]}'
    return f'{s.day} {MON[s.month - 1][:3]}' + (f', {e["h"]}' if e.get('h') else '')


def related(e, upcoming):
    s = day(e['s'])
    en = day(e.get('e')) or s
    same_day = [x for x in upcoming if x['id'] != e['id'] and day(x['s']) <= en and (day(x.get('e')) or day(x['s'])) >= s][:4]
    ids = {x['id'] for x in same_day}
    same_place = [x for x in upcoming if x['id'] != e['id'] and x['id'] not in ids and x.get('v') and x.get('v') == e.get('v')][:4]
    out = ''
    if same_day:
        out += '<h2>No mesmo dia</h2><ul class="mini">' + ''.join(mini(x) for x in same_day) + '</ul>'
    if same_place:
        out += f'<h2>Mais em {esc(e["v"])}</h2><ul class="mini">' + ''.join(mini(x) for x in same_place) + '</ul>'
    return out


COLORS = {'Palco': 'pink', 'Oficina': 'yellow', 'Histórias': 'lilac', 'Cinema': 'sky', 'Exposição e visita': 'peach',
          'Ar livre e desporto': 'mint', 'Feira e festa': 'lime', 'Férias escolares': 'aqua'}


TILES = {'Palco': 'palco', 'Oficina': 'oficina', 'Histórias': 'historias', 'Cinema': 'cinema', 'Exposição e visita': 'expo',
         'Ar livre e desporto': 'arlivre', 'Feira e festa': 'festa', 'Férias escolares': 'ferias'}


def tile(e):
    return next((TILES[k] for k in e.get('k', []) if k in TILES), 'outro')


def kinds(e):
    return ' · '.join(k for k in e.get('k', []) if k != 'Outro') or 'Outro'


def color(e):
    return next((COLORS[k] for k in e.get('k', []) if k in COLORS), 'sand')


def event_page(tpl, e, upcoming):
    url = f'{SITE}/e/{e["id"]}/'
    where = ', '.join(x for x in [e.get('v'), e.get('a')] if x)
    maps = 'https://www.google.com/maps/search/?api=1&query=' + quote(where + ', ' + (e.get('cc') or 'Porto')) if where else ''
    wtext = when_text(e)
    desc_meta = short(f'{wtext} · {e.get("v", "")}. {e.get("d", "")}', 190)
    share_text = f'{e["t"]} — {wtext}, {e.get("v", "")}'
    paras = ''.join(f'<p>{esc(p)}</p>' for p in re.split(r'(?<=[.!?»])\s+(?=[A-ZÁÉÍÓÚÂÊÔÀÇ«])', e.get('d') or '') if p.strip())
    rep = {
        'TITLE': esc(e['t']), 'SUB': esc(e.get('st')), 'DESC_META': esc(desc_meta), 'URL': esc(url),
        'IMG': esc(e.get('i')), 'WHEN': esc(wtext), 'VENUE': esc(e.get('v')), 'ADDRESS': esc(e.get('a')),
        'MAPS': esc(maps), 'TAGS': tags(e), 'BODY': paras, 'SRC': esc(e['u']), 'MORE': esc(e.get('m')),
        'END': esc((day(e.get('e')) or day(e['s'])).isoformat()),
        'WA': esc('https://wa.me/?text=' + quote(share_text + '\n' + url)),
        'SHARE_TEXT': esc(share_text),
        'START': esc(day(e['s']).isoformat()), 'ID': esc(e['id']),
        'PRICE': esc('Gratuito' if e.get('p') == 0 else (e.get('pl') or 'Por confirmar')),
        'EXTRA': extra_rows(e), 'SRCNAME': esc(e.get('src') or 'Agenda Porto'), 'CC': esc(e.get('cc') or 'Porto'), 'RELATED': related(e, upcoming), 'COLOR': color(e), 'TILE': tile(e), 'KINDS': esc(kinds(e)),
    }
    out = tpl
    for k, v in rep.items():
        out = out.replace('{{' + k + '}}', v)
    # Drop optional blocks whose value is empty.
    for k in ['IMG', 'SUB', 'ADDRESS', 'MAPS', 'MORE']:
        out = re.sub(r'<!--if %s-->.*?<!--/if-->' % k, '' if not rep[k] else r'\g<0>', out, flags=re.S)
    return out


def tagline(lst):
    """E.g. '82 programas para miúdos no Porto, na Maia, em Gaia e em Vila do Conde. Atualizado à segunda e à quinta.'"""
    n = collections.Counter(e.get('cc') or 'Porto' for e in lst)
    ccs = sorted(n, key=lambda c: (c != 'Porto', -n[c], c))
    pre = [{'Porto': 'no Porto', 'Maia': 'na Maia'}.get(c, 'em ' + c) for c in ccs]
    where = pre[0] if len(pre) == 1 else ', '.join(pre[:-1]) + ' e ' + pre[-1]
    return f'{len(lst)} programas para miúdos {where}. Atualizado à segunda e à quinta.'


def main():
    events = [e for e in json.load(open(DATA, encoding='utf-8')) if ID_RE.match(e.get('id', '')) and day(e.get('s'))]
    today = datetime.date.today().isoformat()

    # Agenda page: upcoming only, short descriptions.
    lst = [dict(e, d=short(e.get('d'), 1500)) for e in events if ((e.get('e') or e['s'])[:10]) >= today]
    t = open(os.path.join(TPL, 'template.html'), encoding='utf-8').read()
    data = json.dumps(lst, ensure_ascii=False).replace('</', '<\\/')
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    t = t.replace('{{TAGLINE}}', esc(tagline(lst)))
    wm = os.path.join(TPL, 'wordmark.html')
    t = t.replace('{{WORDMARK}}', open(wm, encoding='utf-8').read().strip() if os.path.exists(wm) else '')
    t = t.replace('/*DATA*/[]', data).replace('/*UPDATED*/', stamp).replace('{{SITE}}', esc(SITE))
    os.makedirs(DOCS, exist_ok=True)
    for sub in ('vendor', 'fonts', 'shapes'):
        src = os.path.join(TPL, sub)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(DOCS, sub), dirs_exist_ok=True)
    open(os.path.join(DOCS, 'index.html'), 'w', encoding='utf-8').write(t)
    # Suggestion form: a static page.
    for page in ('sugerir', 'sobre'):
        os.makedirs(os.path.join(DOCS, page), exist_ok=True)
        shutil.copy(os.path.join(TPL, page + '.html'), os.path.join(DOCS, page, 'index.html'))

    # One page per event.
    upcoming = [e for e in events if ((e.get('e') or e['s'])[:10]) >= today]
    tpl = open(os.path.join(TPL, 'event.html'), encoding='utf-8').read()
    edir = os.path.join(DOCS, 'e')
    os.makedirs(edir, exist_ok=True)
    ids = set()
    for e in events:
        ids.add(e['id'])
        d = os.path.join(edir, e['id'])
        os.makedirs(d, exist_ok=True)
        open(os.path.join(d, 'index.html'), 'w', encoding='utf-8').write(event_page(tpl, e, upcoming))
        open(os.path.join(d, 'evento.ics'), 'w', encoding='utf-8', newline='').write(ics(e, f'{SITE}/e/{e["id"]}/'))
    for name in os.listdir(edir):
        if name not in ids and ID_RE.match(name):
            shutil.rmtree(os.path.join(edir, name))
    print(f'built index ({len(lst)} upcoming) and {len(ids)} event pages')


if __name__ == '__main__':
    main()
