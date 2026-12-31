"""Classify family events by age, price, indoor/outdoor and type using plain rules.

Every derived label carries a 'source' so the page can show whether it came from
the event's own text ("indicado") or from a guess ("estimado").
"""
import json, re, sys, unicodedata


def norm(s):
    s = (s or '').replace('€', ' eur ').replace('–', '-').replace('—', '-')
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower()
    return re.sub(r'\s+', ' ', s)


BUCKETS = [('0-3', 0, 3), ('3-6', 3, 6), ('6-10', 6, 10), ('10+', 10, 99)]


def buckets_for(lo, hi):
    return [b for b, a, z in BUCKETS if lo < z and hi > a] or ['10+']


def audience(aud):
    """Agenda Cultural de Lisboa says who each event is for: 'bebes', 'criancas', or an age such as '6'."""
    lo = [int(a) for a in aud if a.isdigit()]
    if lo:
        return buckets_for(min(lo), 99), 'indicado', f'{min(lo)}+ anos'
    if 'bebes' in aud:
        return ['0-3', '3-6', '6-10'] if 'criancas' in aud else ['0-3'], 'indicado', 'Bebés e crianças' if 'criancas' in aud else '0–3 anos'
    return None


def age(ev):
    if audience(ev.get('aud') or []):
        return audience(ev['aud'])
    m = re.search(r'\(>\s*(\d{1,2}) anos', ev['desc'])          # «Famílias e público geral (>6 anos)»
    r = m or re.search(r'(\d{1,2})\s*\+', ev['price'])
    if r:
        lo = int(r.group(1))
        return buckets_for(lo, 99), 'indicado', f'{lo}+ anos' if lo else 'Todas as idades'
    t = norm(' '.join([ev['title'], ev['subtitle'], ev['desc'], ev['price']]))
    m = re.search(r'\b(?:dos|entre os|de)\s*(\d{1,2})\s*(?:meses)?\s*(?:aos|e os|a)\s*(\d{1,2})\s*anos', t) \
        or re.search(r'\b(\d{1,2})\s*(?:-|–|a)\s*(\d{1,2})\s*anos', t)
    if m:
        lo, hi = int(m.group(1)), int(m.group(2))
        if 'meses' in t[m.start():m.end()]:
            lo = 0
        if lo <= hi <= 18:
            return buckets_for(lo, hi + 1), 'indicado', f'{lo}–{hi} anos'
    m = re.search(r'\b(\d{1,2}) aos (\d{1,2}) meses', t)
    if m and int(m.group(2)) <= 48:
        return buckets_for(0, 3 if int(m.group(2)) <= 36 else 4), 'indicado', f'{m.group(1)}–{m.group(2)} meses'
    m = re.search(r'\bbebes ate (?:as? )?criancas (?:d[oe]s?|ate) (?:os )?(\d{1,2}) anos', t)
    if m:
        return buckets_for(0, int(m.group(1)) + 1), 'indicado', f'0–{m.group(1)} anos'
    m = re.search(r'\bm\s*/\s*(\d{1,2})\s*\+? ate aos (\d{1,2}) anos', t)          # «M/0+ até aos 6 anos»
    if m:
        return buckets_for(int(m.group(1)), int(m.group(2)) + 1), 'indicado', f'{m.group(1)}–{m.group(2)} anos'
    m = re.search(r'\bm\s*/\s*(\d{1,2})\b', t) or re.search(r'(?:a partir d[oa]s?|maiores de|mais de)\s*(\d{1,2})\s*anos', t)
    if m:
        lo = int(m.group(1))
        return buckets_for(lo, 99), 'indicado', f'{lo}+ anos' if lo else 'Todas as idades'
    if re.search(r'\d+ ?meses ?\+', ev['price'].lower()):
        return [b for b, _, _ in BUCKETS], 'indicado', 'Bebés e crianças'
    if re.search(r'\bbebes?\b|primeira infancia|0 aos 3', t):
        return ['0-3'], 'indicado', '0–3 anos'
    if re.search(r'todos os publicos|todas as idades|toda a familia|maiores de 0|m/0', t):
        return [b for b, _, _ in BUCKETS], 'indicado', 'Todas as idades'
    return [b for b, _, _ in BUCKETS], 'estimado', 'Idade não indicada'


# «6+» or «3 meses+», written next to the price.
AGE_TAG = re.compile(r'\b\d{1,2}\s*(?:meses\s*)?\+')


def price(ev):
    t = norm(AGE_TAG.sub('', ev['price']))
    if not t.strip():
        d = norm(ev['desc'])
        if re.search(r'entrada (livre|gratuita)|gratuit|acesso livre', d):
            return 0, 'Gratuito', 'estimado'
        return None, 'Preço não indicado', 'estimado'
    if re.search(r'gratuit|entrada livre|acesso livre|^livre', t) and not re.search(r'\d+[.,]?\d*\s*(?:€|eur)', t):
        return 0, 'Gratuito', 'indicado'
    nums = [float(x.replace(',', '.')) for x in re.findall(r'(\d+(?:[.,]\d+)?)\s*(?:€|eur)', t)]
    nums += [float(x.replace(',', '.')) for x in re.findall(r'(?:€|eur)\s*(\d+(?:[.,]\d+)?)', t)]
    rng = re.findall(r'(\d+(?:[.,]\d+)?)\s*[–-]\s*\d', t)
    nums += [float(x.replace(',', '.')) for x in rng]
    if nums:
        # «0€ (até aos 10 anos), 8€ (geral)» is not free: someone pays.
        return min([n for n in nums if n] or [0]), ev['price'], 'indicado'
    return None, ev['price'], 'estimado'


OUT_VENUE = r'\b(largo|praca|parque|jardim|alameda|avenida|rua|cais|ribeira|praia|quinta|mata|horto|queimodromo|marginal|miradouro|rotunda|passeio)\b'
IN_VENUE = r'\b(teatro|museu|biblioteca|casa da musica|auditorio|cinema|shopping|arena|pavilhao|coliseu|galeria|centro|ccbombarda|bombarda|espaco|junta|mercado|escola|livraria|fundacao|palacio|igreja|sala|estudio|atelier|hotel|hospital|universidade|faculdade|loja|clube|associacao|ginasio|aquario|sea life|planetario|alfandega|batalha|rivoli|teca|cine|fabrica das historias)\b'


def space(ev):
    if ev.get('space') in ('Interior', 'Exterior'):       # said by hand
        return ev['space'], 'indicado'
    v = norm(ev['venue'] + ' ' + ev['address']).replace('parque das nacoes', '')     # a district of Lisbon, not a park
    d = norm(ev['title'] + ' ' + ev['subtitle'] + ' ' + ev['desc'])
    if 'ar livre' in ev.get('tags', []) or re.search(r'ao ar livre|ar livre|ao fresco|caminhada|passeio pedestre|piquenique|percurso pelo parque', d):
        return 'Exterior', 'indicado'
    if re.match(r'biblioteca', norm(ev['venue'])):
        return 'Interior', 'estimado'
    if re.search(r'\b(parque|jardim) de serralves\b', v) or (re.search(OUT_VENUE, norm(ev['venue']).replace('parque das nacoes', '').replace('parque multissetorial', '')) and 'um teatro em cada bairro' not in v):
        return 'Exterior', 'estimado'
    if re.search(IN_VENUE, v):
        return 'Interior', 'estimado'
    return 'Não indicado', 'estimado'


# Groups a parent would choose between; the source's own tags are finer and overlap.
TYPE_RULES = [
    ('Palco', r'\bpalco\b|teatro|marioneta|espetaculo|circo|magia|magico|danca|musica|concerto|musical|clown|palhac'),
    ('Oficina', r'oficina|workshop|atelier'),
    ('Histórias', r'\bconto|historia|leitura|livro'),
    ('Cinema', r'cinema|filme'),
    ('Exposição e visita', r'exposi|visita|museu'),
    ('Ar livre e desporto', r'desporto|corrida|caminhada|natureza|bicicleta|jogos tradicionais|parque infantil'),
    ('Feira e festa', r'feira|mercad|festa|desfile|parada|festival|carrossel|pista de gelo|aldeia de natal|casa do pai natal|animacao de natal|festividades de natal|\be natal(?: 20\d\d)?$|mar de natal|lugar do natal|nosso natal|vive o natal|natal com todos|^natal (?:em|no|na) |boas festas em|traz o natal|encantada$'),
]


HOLIDAY_RX = r'\bferias\b|\bcolonias?\b|interrupcao letiva|pausa letiva|campo de ferias|colonia de ferias|\batl\b|tempos livres'


def real_time(e):
    """The time, or '' when it does not exist («24:00», «17:75»): one of those once stopped the whole update."""
    t = e.get('time') or ''
    if t and not re.fullmatch(r'([01]?\d|2[0-3])[:h][0-5]\d', t):
        print(f'time ignored: «{t}» in {e["title"]} ({e["url"]})')
        return ''
    return t


def kind(ev):
    tags = norm(' '.join(ev['tags']))
    text = norm(ev['title'] + ' ' + ev['subtitle']).strip()
    out = []
    for src in (tags, text):
        out = [k for k, rx in TYPE_RULES if re.search(rx, src)][:2]
        if out:
            break
    # School-holiday programmes (camps, multi-day workshops) are a type parents look for on their own.
    # A film may only have holidays in its story.
    where = [ev['title'], ev['subtitle']] + ([] if (ev.get('id') or '').startswith('bat-') else [ev['desc']])
    if re.search(HOLIDAY_RX, norm(' '.join(where))):
        out.append('Férias escolares')
    return out or ['Outro']


def extras(ev):
    d = norm(ev['desc'] + ' ' + ev['price'])
    booking = bool(re.search(r'inscri[cç]|reserva (?:previa |e )?obrigat|marcacao (?:previa|obrigat)|mediante (?:inscricao|reserva|marcacao)|sujeit[oa] a (?:inscricao|reserva)', d))
    m = re.search(r'dura[cç]a?o\W{0,3}(?:aproximad[ao]\w*\W+(?:de\W+)?)?(\d+)\s*(min|h)', d) or re.search(r'\b(\d{2,3})\s*min(?:utos)?\b', d)
    dur = ''
    if m:
        n = int(m.group(1))
        unit = m.group(2) if m.lastindex and m.lastindex >= 2 else 'min'
        dur = f'{n} h' if unit == 'h' else (f'{n} min' if n < 240 else '')
    m = re.search(r'lota[cç]a?o\W{0,3}(?:maxima\W+(?:de\W+)?)?(\d{1,4})', d)
    cap = int(m.group(1)) if m else None
    return booking, dur, cap


def main(src, dst):
    evs = json.load(open(src, encoding='utf-8'))
    out = []
    seen = set()
    for e in evs:
        if not (e.get('section') == 'Famílias' or e.get('family')) or not e.get('start'):
            continue
        key = (e['title'], e['start'], e['venue'], e['time'] if e.get('src') == 'Bibliotecas do Porto' else '')     # two sessions, two pages
        if key in seen:
            continue
        seen.add(key)
        ages, asrc, alabel = age(e)
        # Tagged «Famílias» in another section but the source says teens or adults only.
        mlo = re.match(r'(\d+)', alabel)
        if e.get('section') != 'Famílias' and asrc == 'indicado' and mlo and int(mlo.group(1)) >= 13:
            continue
        pmin, plabel, psrc = price(e)
        pmin = e.get('pmin') or pmin        # the source read a better one
        plabel = re.sub(r'\s*' + AGE_TAG.pattern + r'\s*$', '', plabel).strip() or ('Gratuito' if pmin == 0 else 'Preço não indicado')
        sp, ssrc = space(e)
        ex = extras(e)
        out.append({
            't': e['title'], 'st': e['subtitle'], 'u': e['url'], 'm': e['more'],
            's': e['start'], 'e': e['end'], 'h': real_time(e),
            'v': e['venue'], 'a': e['address'],
            'ag': ages, 'ags': asrc, 'agl': alabel,
            'p': pmin, 'pl': plabel, 'ps': psrc,
            'sp': sp, 'sps': ssrc,
            'k': kind(e), 'd': e['desc'],
            'ins': ex[0], 'dur': ex[1], 'cap': ex[2],
            'i': e.get('img', ''),
            'id': e.get('id') or e['url'].rstrip('/').rsplit('/', 1)[-1],
            'src': e.get('src') or 'Agenda Porto',
            'cc': e.get('cc') or 'Porto',
            **({'hx': e['hours']} if e.get('hours') else {}),  # the timetable as the source writes it
            **({'o': e['days']} if e.get('days') else {}),   # the exact days, when it is not on every day
            **({'q': 1} if e.get('pick') else {}),           # chosen by hand: the source does not say «families»
        })
    out.sort(key=lambda x: x['s'])
    json.dump(out, open(dst, 'w', encoding='utf-8'), ensure_ascii=False)
    return out


if __name__ == '__main__':
    o = main(sys.argv[1], sys.argv[2])
    import collections
    print(len(o))
    print('age', collections.Counter((x['ags'], x['agl'][:12]) for x in o).most_common(12))
    print('price', collections.Counter((x['ps'], x['p']) for x in o).most_common(10))
    print('space', collections.Counter((x['sp'], x['sps']) for x in o))
    print('kind', collections.Counter(k for x in o for k in x['k']))
