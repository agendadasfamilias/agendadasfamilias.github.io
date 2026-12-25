// Draws the pictures shown when a link is shared (Messenger, WhatsApp, LinkedIn…): one for the site and one for
// each type of event, in both languages, 1200 x 630, in site/partilha/. Run it only if the tiles or the names change:
//   node scraper/partilha.js      (needs Playwright)
const {chromium} = require('playwright'), fs = require('fs'), path = require('path');
const site = path.join(__dirname, '../site'), out = path.join(site, 'partilha');
const font = f => `url(data:font/woff2;base64,${fs.readFileSync(path.join(site, 'fonts', f)).toString('base64')})`;
const svg = f => 'data:image/svg+xml;base64,' + fs.readFileSync(path.join(site, 'shapes', f + '.svg')).toString('base64');
const mark = fs.readFileSync(path.join(site, 'wordmark.html'), 'utf8');
const TYPES = {
  palco: ['#f3a6c8', 'Palco', 'Shows'], oficina: ['#fcd431', 'Oficina', 'Workshops'], historias: ['#c5b3f4', 'Histórias', 'Stories'],
  cinema: ['#a8c8f0', 'Cinema', 'Cinema'], expo: ['#f7b58f', 'Exposição e visita', 'Exhibitions and tours'],
  arlivre: ['#a9dcc6', 'Ar livre e desporto', 'Outdoors and sport'], festa: ['#d6e872', 'Feira e festa', 'Fairs and festivals'],
  ferias: ['#9ad8e0', 'Férias escolares', 'School holidays'], outro: ['#e4d9c6', 'Para famílias', 'For families'],
};
const page = body => `<style>
@font-face{font-family:S;src:${font('bigshoulders.woff2')};font-weight:700 900}
@font-face{font-family:I;src:${font('instrument-italic.woff2')};font-style:italic}
*{box-sizing:border-box;margin:0}body{width:1200px;height:630px;overflow:hidden;background:#141414;color:#141414;position:relative}
.strip{position:absolute;left:0;right:0;height:120px;background:url(${svg('faixa')}) 0 0/auto 100% repeat-x}
.wm{display:grid;grid-template-columns:repeat(8,1fr);container-type:inline-size;text-transform:uppercase}
.wm i{position:relative;aspect-ratio:1;display:grid;place-items:center;overflow:hidden}
.wm i svg{position:absolute;inset:0;width:100%;height:100%}.wm i svg.acc{z-index:1}
.wm i b{position:relative;font:900 normal 14cqw/.8 S;padding-top:1cqw}
.wm i b.sm{font:italic 400 6.4cqw/1 I;text-transform:none;padding:0 0 1.6cqw}
.type{position:absolute;inset:0 0 100px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:34px}
.type img{width:310px;height:310px;border-radius:48px}.type h1{font:900 104px/.9 S;text-transform:uppercase;white-space:nowrap}
.foot{position:absolute;left:0;right:0;bottom:0;height:100px;background:#141414;display:grid;place-items:center}.foot .wm{width:320px}
</style>${body}`;
(async () => {
  fs.mkdirSync(out, {recursive: true});
  const b = await chromium.launch(), p = await b.newPage({viewport: {width: 1200, height: 630}});
  const shot = async (name, body) => { await p.setContent(page(body)); await p.evaluate(() => document.fonts.ready); await p.screenshot({path: path.join(out, name + '.png')}); };
  await shot('site', `<div class="strip" style="top:0"></div><div class="wm" style="position:absolute;left:120px;width:960px;top:195px">${mark}</div><div class="strip" style="bottom:0"></div>`);
  for (const [k, [c, pt, en]] of Object.entries(TYPES)) for (const [l, name] of [['pt', pt], ['en', en]])
    await shot(`${k}-${l}`, `<div style="position:absolute;inset:0;background:${c}"></div><div class="type"><img src="${svg(k)}"><h1>${name}</h1></div><div class="foot"><div class="wm">${mark}</div></div>`);
  await b.close();
})();
