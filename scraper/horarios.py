"""Reads the free-text timetables of the Agenda Porto («10 e 24 jan · 10h00 + 11h30», «Domingos | 09h00-18h00»).

read(text, first, last) → (time, days): the first session's time, or '' when it changes with the day, and the exact
days, or [] when it is every day. It prefers saying nothing to guessing: the page also shows the text as written.
"""
import datetime, re, unicodedata

MONTHS = 'jan fev mar abr mai jun jul ago set out nov dez'.split()
DAYS = 'seg ter qua qui sex sab dom'.split()
MON = r'(' + '|'.join(MONTHS) + r')[a-z]*'
WD = r'\b(seg|ter|qua|qui|sex|sab|dom)(?:unda|ca|rta|nta|ta|ado|ingo)?s?\b(?:-feiras?)?'
TIME = r'\d{1,2}(?:\s*h\s*\d{2}|\s*h\b|:\d{2})'
SPAN = TIME + r'(?:\s*(?:-|as|ate)\s*' + TIME + r')?'


def norm(t):
    t = (t or '').replace('–', '-').replace('—', '-')
    t = unicodedata.normalize('NFKD', t).encode('ascii', 'ignore').decode()
    return re.sub(r'\s+', ' ', t.lower())


def dates(t, first, last):
    """«7, 14, 21 e 28 jan»: only if the list starts and ends on the event's own dates."""
    if re.search(r'encerrad|\d (?:de )?' + MON + r'(?: \d{4})? (?:a|ate) \d|\d a \d{1,2} (?:de )?' + MON, t):
        return []
    out = set()
    for m in re.finditer(r'((?:\d{1,2}\s*(?:,|e)\s*)*\d{1,2})\s+(?:de )?' + MON + r'\b', t):
        month = MONTHS.index(m.group(2)) + 1
        for n in re.findall(r'\d{1,2}', m.group(1)):
            for year in range(first.year, last.year + 1):
                try:
                    d = datetime.date(year, month, int(n))
                except ValueError:
                    continue
                if first <= d <= last:
                    out.add(d)
    return sorted(out)


def weekdays(t, first, last):
    """«de quarta a sábado», «Domingos», «qui e sex»: the days between the event's dates."""
    if re.search(MON + r'\b', re.sub(WD, '', t)) or re.search(r'encerrad|cada mes|exceto', t):
        return []
    on = set()
    for m in re.finditer(WD + r' a ' + WD, t):
        a, b = DAYS.index(m.group(1)), DAYS.index(m.group(2))
        on |= {(a + i) % 7 for i in range((b - a) % 7 + 1)}
    on |= {DAYS.index(m.group(1)) for m in re.finditer(WD, t)}
    if re.search(r'fi(?:m|ns) de semana', t):
        on |= {5, 6}
    n = (last - first).days + 1
    return [d for d in (first + datetime.timedelta(i) for i in range(min(n, 400))) if d.weekday() in on]


def read(text, start, end):
    t = norm(text)
    try:
        first, last = datetime.date.fromisoformat(start[:10]), datetime.date.fromisoformat((end or start)[:10])
    except ValueError:
        return '', []
    days = []
    if last > first:
        days = dates(t, first, last) or weekdays(t, first, last)
        if len(days) < 2 or days[0] != first or days[-1] != last or len(days) == (last - first).days + 1:
            days = []
    # Sessions one after the other («10h00 + 11h30») are one group; more than one group means it changes with the day.
    groups = re.findall(SPAN + r'(?:\s*(?:\+|ou|,|/|e)\s*' + SPAN + r')*', t)
    if not groups or 'inaugura' in t or (last > first and len(groups) > 1):
        return '', [d.isoformat() for d in days]
    h, mm = re.match(r'(\d{1,2})\s*[h:]?\s*(\d{2})?', groups[0]).groups()
    # After midnight it belongs to the next day: the text says it better.
    ok = 6 <= int(h) <= 23
    return f'{int(h):02d}:{mm or "00"}' if ok else '', [d.isoformat() for d in days]
