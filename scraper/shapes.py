"""Draws the geometric tiles used as event placeholders and decoration (run once; output in site/shapes/)."""
import os

C = dict(cream='#f3ece0', ink='#141414', red='#e8402f', orange='#f47a2c', yellow='#fcd431', pink='#f3a6c8',
         green='#11865c', blue='#2f63d8', lilac='#c5b3f4', mint='#a9dcc6', lime='#d6e872', aqua='#9ad8e0', sky='#a8c8f0', peach='#f7b58f')


def cell(kind, x, y, bg, fg, s=50):
    bg, fg = C[bg], C[fg]
    r = s / 2
    out = f'<rect x="{x}" y="{y}" width="{s}" height="{s}" fill="{bg}"/>'
    if kind == 'circle':
        out += f'<circle cx="{x + r}" cy="{y + r}" r="{r}" fill="{fg}"/>'
    elif kind == 'half':        # half circle sitting on the bottom edge
        out += f'<path d="M{x} {y + s}A{r} {r} 0 0 1 {x + s} {y + s}Z" fill="{fg}" transform="translate(0 {-r / 2})"/>'
    elif kind == 'halfdown':
        out += f'<path d="M{x} {y}A{r} {r} 0 0 0 {x + s} {y}Z" fill="{fg}"/>'
    elif kind == 'quarter':     # quarter circle from the bottom-left corner
        out += f'<path d="M{x} {y + s}V{y}A{s} {s} 0 0 1 {x + s} {y + s}Z" fill="{fg}"/>'
    elif kind == 'quarter2':
        out += f'<path d="M{x + s} {y}H{x}A{s} {s} 0 0 0 {x + s} {y + s}Z" fill="{fg}"/>'
    elif kind == 'arch':
        out += (f'<path d="M{x + 4} {y + s}V{y + r}A{r - 4} {r - 4} 0 0 1 {x + s - 4} {y + r}V{y + s}Z" fill="{fg}"/>'
                f'<path d="M{x + 16} {y + s}V{y + r + 2}A{r - 16} {r - 16} 0 0 1 {x + s - 16} {y + r + 2}V{y + s}Z" fill="{bg}"/>')
    elif kind == 'rainbow':
        for i, rr in enumerate([22, 16, 10]):
            out += f'<path d="M{x + r - rr} {y + s - 6}A{rr} {rr} 0 0 1 {x + r + rr} {y + s - 6}" fill="none" stroke="{fg}" stroke-width="4"/>'
    elif kind == 'dots':
        for dx in (14, 36):
            for dy in (14, 36):
                out += f'<circle cx="{x + dx}" cy="{y + dy}" r="9" fill="{fg}"/>'
    elif kind == 'star':
        import math
        pts = ' '.join(f'{x + r + (22 if i % 2 == 0 else 11) * math.cos(i * math.pi / 8):.1f},{y + r + (22 if i % 2 == 0 else 11) * math.sin(i * math.pi / 8):.1f}' for i in range(16))
        out += f'<polygon points="{pts}" fill="{fg}"/>'
    elif kind == 'arrow':
        out += f'<path d="M{x + 10} {y + 40}L{x + 36} {y + 14}M{x + 16} {y + 12}H{x + 38}V{y + 34}" fill="none" stroke="{fg}" stroke-width="8" stroke-linecap="square"/>'
    elif kind == 'acute':       # half circle on top plus the accent of an Í (the letter itself is drawn without it)
        out += (f'<path d="M{x} {y}A{r} {r} 0 0 0 {x + s} {y}Z" fill="{fg}"/>'
                f'<polygon points="{x + 27},{y + 1} {x + 35},{y + 1} {x + 28},{y + 8} {x + 21},{y + 8}" fill="{C["ink"]}"/>')
    elif kind == 'ring':
        out += f'<circle cx="{x + r}" cy="{y + r}" r="{r - 3}" fill="{fg}"/><circle cx="{x + r}" cy="{y + r}" r="{r * .42}" fill="{bg}"/>'
    elif kind == 'tri':         # diagonal half
        out += f'<path d="M{x} {y + s}L{x + s} {y}V{y + s}Z" fill="{fg}"/>'
    elif kind == 'poppy':       # a poppy seen from above: four overlapping petals, centre in the background colour
        for dx, dy in ((-7, -7), (7, -7), (7, 7), (-7, 7)):
            out += f'<circle cx="{x + r + dx}" cy="{y + r + dy}" r="13" fill="{fg}"/>'
        out += f'<circle cx="{x + r}" cy="{y + r}" r="7.5" fill="{bg}"/>'
    elif kind == 'eye':         # lens shape with a pupil
        out += f'<path d="M{x} {y + r}Q{x + r} {y - 6} {x + s} {y + r}Q{x + r} {y + s + 6} {x} {y + r}Z" fill="{fg}"/><circle cx="{x + r}" cy="{y + r}" r="8" fill="{bg}"/>'
    return out


def svg(cells, cols, rows, s=50):
    body = ''.join(cell(k, (i % cols) * s, (i // cols) * s, bg, fg, s) for i, (k, bg, fg) in enumerate(cells))
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {cols * s} {rows * s}">{body}</svg>\n'


TILES = {
    'palco':    [('star', 'red', 'yellow'), ('half', 'pink', 'ink'), ('quarter', 'ink', 'pink'), ('circle', 'yellow', 'red')],
    'oficina':  [('quarter2', 'blue', 'yellow'), ('dots', 'yellow', 'ink'), ('arrow', 'ink', 'yellow'), ('quarter', 'orange', 'blue')],
    'historias': [('arch', 'lilac', 'ink'), ('halfdown', 'ink', 'lilac'), ('circle', 'pink', 'blue'), ('rainbow', 'blue', 'cream')],
    'cinema':   [('eye', 'ink', 'mint'), ('quarter', 'blue', 'mint'), ('circle', 'mint', 'ink'), ('half', 'ink', 'red')],
    'expo':     [('quarter2', 'cream', 'orange'), ('arch', 'orange', 'ink'), ('circle', 'ink', 'cream'), ('rainbow', 'green', 'cream')],
    'arlivre':  [('half', 'mint', 'green'), ('circle', 'green', 'yellow'), ('rainbow', 'yellow', 'green'), ('quarter', 'mint', 'ink')],
    'festa':    [('dots', 'lime', 'red'), ('star', 'yellow', 'blue'), ('circle', 'red', 'lime'), ('halfdown', 'orange', 'ink')],
    'ferias':   [('circle', 'yellow', 'aqua'), ('rainbow', 'aqua', 'blue'), ('quarter2', 'ink', 'yellow'), ('half', 'blue', 'aqua')],
    'outro':    [('circle', 'cream', 'blue'), ('quarter', 'yellow', 'ink'), ('half', 'ink', 'orange'), ('dots', 'mint', 'ink')],
}
STRIP = [('quarter', 'red', 'pink'), ('circle', 'ink', 'yellow'), ('arch', 'blue', 'cream'), ('half', 'yellow', 'ink'),
         ('star', 'green', 'mint'), ('quarter2', 'pink', 'red'), ('tri', 'ink', 'mint'), ('dots', 'lilac', 'blue'),
         ('poppy', 'cream', 'red'), ('halfdown', 'mint', 'green'), ('arrow', 'yellow', 'ink'), ('circle', 'blue', 'pink')]

# The site's name as a panel of azulejos, 8 tiles wide, in the same vocabulary as the strip.
# (letter, shape, background, shape colour, letter colour); letter None = a tile with no letter.
WORDMARK = [
    [('A', 'quarter', 'yellow', 'red', 'ink'), ('G', 'quarter', 'blue', 'red', 'cream'), ('E', 'quarter2', 'pink', 'red', 'ink'),
     ('N', 'half', 'mint', 'green', 'ink'), ('D', 'quarter', 'orange', 'yellow', 'ink'), ('A', 'arch', 'lilac', 'cream', 'ink'),
     ('das', 'halfdown', 'cream', 'pink', 'ink'), (None, 'star', 'green', 'mint', None)],
    [('F', 'quarter2', 'green', 'mint', 'ink'), ('A', 'half', 'red', 'pink', 'ink'), ('M', 'quarter', 'yellow', 'orange', 'ink'),
     ('Í', 'halfdown', 'sky', 'blue', 'ink'), ('L', 'quarter2', 'pink', 'red', 'ink'), ('I', 'half', 'lime', 'green', 'ink'),
     ('A', 'arch', 'peach', 'red', 'ink'), ('S', 'quarter2', 'blue', 'ink', 'cream')],
]


def wordmark():
    tiles = []
    for row in WORDMARK:
        for letter, kind, bg, fg, ink in row:
            art = f'<svg viewBox="0 0 50 50">{cell(kind, 0, 0, bg, fg)}</svg>'
            shown = 'I' if letter == 'Í' else letter
            txt = '' if letter is None else f'<b class="{"sm" if len(letter) > 1 else ""}" style="color:{C[ink]}">{shown}</b>'
            if letter == 'Í':   # the accent, drawn in white over the top of the black I
                txt += '<svg class="acc" viewBox="0 0 50 50"><polygon points="19,17 31,3 37,3 25,17" fill="#fffbf4"/></svg>'
            tiles.append(f'<i>{art}{txt}</i>')
    return ''.join(tiles)



# Tab icon: the first tile of the name. The A is an outline because icons cannot load the site's font.
ICON_A = 'M13.5 45 19.1 5H30.9L36.5 45H28.8L27.9 36.6H22.1L21.2 45ZM22.8 30H27.2L26.3 21.2L25.7 11.6H24.3L23.7 21.2Z'


def icon(rounded=True):
    rx = ' rx="9"' if rounded else ''
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 50 50"><clipPath id="k"><rect width="50" height="50"{rx}/></clipPath>'
            f'<g clip-path="url(#k)">{cell("quarter", 0, 0, "yellow", "red")}</g><path d="{ICON_A}" fill="{C["ink"]}"/></svg>\n')


if __name__ == '__main__':
    d = os.path.join(os.path.dirname(__file__), '..', 'site', 'shapes')
    os.makedirs(d, exist_ok=True)
    for k, cells in TILES.items():
        open(os.path.join(d, f'{k}.svg'), 'w').write(svg(cells, 2, 2))
    open(os.path.join(d, 'faixa.svg'), 'w').write(svg(STRIP, 12, 1))
    open(os.path.join(d, '..', 'wordmark.html'), 'w').write(wordmark() + '\n')
    open(os.path.join(d, 'vazio.svg'), 'w').write(svg([('arch', 'cream', 'ink'), ('circle', 'yellow', 'red'), ('quarter', 'pink', 'blue'), ('eye', 'mint', 'ink')], 2, 2))
    # favicon-32.png and icone-180.png are pictures of these two (square corners for phones, which round them).
    open(os.path.join(d, 'favicon.svg'), 'w').write(icon())
