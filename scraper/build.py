"""Build the site in docs/: the agenda (index.html) and one page per event (e/<id>/).

Each event page has its own title, description and image in the link preview
(Open Graph), so a link sent by WhatsApp or Messenger shows the event, plus an
.ics file to add it to a phone calendar.
"""
import datetime, html, json, os, re, shutil, sys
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
        out.append(('free', 'Grátis'))
    elif e.get('pl'):
        out.append(('', e['pl']))
    if e.get('ags') == 'indicado':
        out.append(('', 'Idade: ' + e['agl']))
    if e.get('sp') and e['sp'] != 'Não indicado':
        out.append(('est' if e.get('sps') == 'estimado' else '', e['sp'] + (' (estimado)' if e.get('sps') == 'estimado' else '')))
    out += [('', k) for k in e.get('k', []) if k != 'Outro']
    return ''.join(f'<span class="tag {c}">{esc(t)}</span>' for c, t in out)


def event_page(tpl, e):
    url = f'{SITE}/e/{e["id"]}/'
    where = ', '.join(x for x in [e.get('v'), e.get('a')] if x)
    maps = 'https://www.google.com/maps/search/?api=1&query=' + quote(where + ', Porto') if where else ''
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
    }
    out = tpl
    for k, v in rep.items():
        out = out.replace('{{' + k + '}}', v)
    # Drop optional blocks whose value is empty.
    for k in ['IMG', 'SUB', 'ADDRESS', 'MAPS', 'MORE']:
        out = re.sub(r'<!--if %s-->.*?<!--/if-->' % k, '' if not rep[k] else r'\g<0>', out, flags=re.S)
    return out


def main():
    events = [e for e in json.load(open(DATA, encoding='utf-8')) if ID_RE.match(e.get('id', '')) and day(e.get('s'))]
    today = datetime.date.today().isoformat()

    # Agenda page: upcoming only, short descriptions.
    lst = [dict(e, d=short(e.get('d'), 400)) for e in events if ((e.get('e') or e['s'])[:10]) >= today]
    t = open(os.path.join(TPL, 'template.html'), encoding='utf-8').read()
    data = json.dumps(lst, ensure_ascii=False).replace('</', '<\\/')
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    t = t.replace('/*DATA*/[]', data).replace('/*UPDATED*/', stamp).replace('{{SITE}}', esc(SITE))
    os.makedirs(DOCS, exist_ok=True)
    open(os.path.join(DOCS, 'index.html'), 'w', encoding='utf-8').write(t)

    # One page per event.
    tpl = open(os.path.join(TPL, 'event.html'), encoding='utf-8').read()
    edir = os.path.join(DOCS, 'e')
    os.makedirs(edir, exist_ok=True)
    ids = set()
    for e in events:
        ids.add(e['id'])
        d = os.path.join(edir, e['id'])
        os.makedirs(d, exist_ok=True)
        open(os.path.join(d, 'index.html'), 'w', encoding='utf-8').write(event_page(tpl, e))
        open(os.path.join(d, 'evento.ics'), 'w', encoding='utf-8', newline='').write(ics(e, f'{SITE}/e/{e["id"]}/'))
    for name in os.listdir(edir):
        if name not in ids and ID_RE.match(name):
            shutil.rmtree(os.path.join(edir, name))
    print(f'built index ({len(lst)} upcoming) and {len(ids)} event pages')


if __name__ == '__main__':
    main()
