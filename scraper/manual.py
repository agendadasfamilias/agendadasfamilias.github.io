"""Events added by hand in data/manuais.json, for those no source publishes.

Each entry (Portuguese keys, so it can be edited on GitHub without code):
  titulo      required
  data        required, AAAA-MM-DD
  data_fim    optional, AAAA-MM-DD (for exhibitions, holiday camps)
  hora        optional, HH:MM
  sessoes     optional, list of "AAAA-MM-DD HH:MM" (or only the date), when days or times vary;
              then data and data_fim are the first and the last day
  local       required
  morada      optional
  concelho    optional, default Porto
  preco       optional, e.g. "Gratuito" or "5 €"; empty = not indicated
  idade       optional, e.g. "a partir dos 3 anos" or "dos 6 aos 12 anos"
  tipo        optional, e.g. Cinema, Palco, Oficina, Histórias
  espaco      optional, Interior or Exterior; empty = guessed from the venue
  descricao   optional
  link        required, page where people confirm the details
  fonte       optional, name of that page, default "página do organizador"
  imagem      optional, image address

An entry with a missing or wrong required field is skipped with a message;
the others still go in. Usage: manual.py DATA_JSON OUT.json
"""
import datetime, hashlib, json, re, sys, unicodedata


def slug(s):
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', '-', s).strip('-')[:60]


def day(s):
    return datetime.date.fromisoformat(str(s or '').strip()[:10])


def timetable(sessions, today):
    """The sessions still ahead → time, hours and days, written as the other sources do."""
    slots = {}
    for x in sessions:
        d, _, t = str(x).strip().partition(' ')
        if t and not re.fullmatch(r'\d{1,2}:\d{2}', t):
            raise ValueError(f'sessão "{x}" não é AAAA-MM-DD HH:MM')
        slots.setdefault(day(d), []).extend([t] if t else [])
    slots = {d: sorted(slots[d]) for d in sorted(slots) if d >= today or d == max(slots)}
    out = dict(days=[d.isoformat() for d in slots])
    h = lambda ts: ' + '.join(t.replace(':', 'h') for t in ts)
    times = {tuple(t) for t in slots.values()}
    if len(times) == 1:
        ts = times.pop()
        return dict(out, time=ts[0] if ts else '', hours=h(ts) if len(ts) > 1 else '')
    return dict(out, time='', hours=' · '.join(f'{d.day}/{d.month}: {h(t)}' for d, t in slots.items() if t))


def convert(m):
    for k in ('titulo', 'data', 'local', 'link'):
        if not str(m.get(k) or '').strip():
            raise ValueError(f'falta "{k}"')
    start = day(m['data'])
    end = day(m['data_fim']) if m.get('data_fim') else start
    hora = str(m.get('hora') or '').strip()
    if hora and not re.fullmatch(r'\d{1,2}[:h]\d{2}', hora):
        raise ValueError(f'hora "{hora}" não é HH:MM')
    hora = hora.replace('h', ':')
    idade = str(m.get('idade') or '').strip()
    desc = str(m.get('descricao') or '').strip()
    key = f"{m['titulo']}|{start}|{hora}|{m['local']}"
    more = timetable(m['sessoes'], datetime.date.today()) if m.get('sessoes') else {}
    return dict(
        url=m['link'].strip(), title=m['titulo'].strip(), subtitle='',
        start=f'{start}T12:00:00Z', end=f'{end}T12:00:00Z', time=hora,
        venue=m['local'].strip(), address=str(m.get('morada') or '').strip(),
        price=str(m.get('preco') or '').strip(), tags=[m['tipo']] if m.get('tipo') else [],
        desc=(desc + (f' Idade: {idade}.' if idade else '')).strip(), more='', section='',
        space=str(m.get('espaco') or '').strip(), img=str(m.get('imagem') or '').strip(), cc=str(m.get('concelho') or 'Porto').strip(),
        src=str(m.get('fonte') or 'página do organizador').strip(),
        id='m-' + slug(m['titulo']) + '-' + hashlib.sha1(key.encode()).hexdigest()[:6], family=True) | more


def main(src, dst):
    try:
        items = json.load(open(src, encoding='utf-8'))
    except FileNotFoundError:
        items = []
    except ValueError as err:
        print(f'MANUAIS: o ficheiro data/manuais.json tem um erro de escrita e foi ignorado ({err}).')
        items = []
    out = []
    for n, m in enumerate(items, 1):
        try:
            out.append(convert(m))
        except Exception as err:
            print(f'MANUAIS: evento n.º {n} ({m.get("titulo", "sem título") if isinstance(m, dict) else "?"}) ignorado: {err}')
    print(f'{len(out)} manual events')
    json.dump(out, open(dst, 'w', encoding='utf-8'), ensure_ascii=False)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
