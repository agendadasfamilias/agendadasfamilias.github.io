// Translates titles, subtitles and descriptions of the events into English → data/traducoes.json.
// Only what is new or changed is translated. The program is Bergamot, the one inside Firefox (MPL-2.0),
// with Mozilla's Portuguese → English model, downloaded once and checked against the fingerprints below.
// If anything fails, the site is still built: events without a translation show in Portuguese.
// Usage: npm ci --prefix traducao && node traducao/traduzir.mjs
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import crypto from 'node:crypto';
import {fileURLToPath} from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url)), ROOT = path.dirname(HERE);
const EVENTS = path.join(ROOT, 'data', 'events.json'), OUT = path.join(ROOT, 'data', 'traducoes.json');
const PKG = path.join(HERE, 'node_modules', '@browsermt', 'bergamot-translator');
const MODEL = path.join(HERE, 'modelo');
const URL_ = 'https://storage.googleapis.com/moz-fx-translations-data--303e-prod-translations-data/models/pt-en/retrain_hr_drxrs5bGSsOWvfK9lyZISw/exported/';
const FILES = {
  'model.pten.intgemm.alphas.bin': '7b854f1ec5a485dd33efd7c1bc01dd7d5a57f566957c5e47722af333f0ce9157',
  'lex.50.50.pten.s2t.bin': '2685d8b6530be92a4db4cc61f15a097eb114552be15cb6c1699e9d2d99d24470',
  'vocab.pten.spm': 'd9f46182823d5bbc84201252b2dfcac28f63e561f0ec827ed858f241864c9def',
};
const VERSION = 3;                 // change it to translate everything again
const sha = b => crypto.createHash('sha256').update(b).digest('hex');

async function file(name){
  const at = path.join(MODEL, name);
  if (!fs.existsSync(at) || sha(fs.readFileSync(at)) !== FILES[name]) {
    const r = await fetch(URL_ + name + '.gz');
    if (!r.ok) throw new Error(`${name}: HTTP ${r.status}`);
    const b = zlib.gunzipSync(Buffer.from(await r.arrayBuffer()));
    if (sha(b) !== FILES[name]) throw new Error(`${name}: not the expected file`);
    fs.mkdirSync(MODEL, {recursive: true});
    fs.writeFileSync(at, b);
  }
  const b = fs.readFileSync(at);
  return b.buffer.slice(b.byteOffset, b.byteOffset + b.length);
}

// Names that the model translates by mistake: when the Portuguese has the name, put it back.
const NAMES = [['Maia', /\bMaya\b/g], ['Gaia', /\bGaya\b/g], ['Porto', /\bOporto\b/g], ['Porto', /\bPort\b/g], ['Valongo', /\bLongvale\b/g],
  ['Batalha', /\bBattle\b/g], ['Passeio Alegre', /\bJoyful Walk\b/g],
  ['Mala Voadora', /\bFlying Bag\b/g], ['Beatriz Direito', /\bBeatriz Right\b/g], ['TULHA', /\bTWO\b/g]];
// Set phrases of these agendas, with the usual English ones.
const PHRASES = [[/hora do conto/i, /\b(?:the )?(?:time of the tale|hour of the tale|tale time|tale hour|story hour)\b/gi, 'story time'], [/ranchos/i, /\branches\b/gi, 'folk dance groups'],
  [/col[óo]nias? de/i, /\bcolon(?:y|ies)\b/gi, 'camps']];
// «A VOLTA AO MUNDO»: the model does poorly with capitals only.
const calm = s => s === s.toUpperCase() && /[A-ZÀ-Ú]{4}/.test(s) ? s[0] + s.slice(1).toLowerCase() : s;
const fix = (src, out) => {
  for (const [name, wrong] of NAMES) if (new RegExp(`\\b${name}\\b`).test(src)) out = out.replace(wrong, name);
  for (const [pt, wrong, right] of PHRASES) if (pt.test(src)) out = out.replace(wrong, right);
  out = out.trim();
  return /^[A-ZÀ-Ú]/.test(src) ? out.slice(0, 1).toUpperCase() + out.slice(1) : out;
};

const events = JSON.parse(fs.readFileSync(EVENTS, 'utf8'));
let old = {};
try { old = JSON.parse(fs.readFileSync(OUT, 'utf8')); } catch (e) {}
const key = e => sha(`${VERSION}|${e.t}|${e.st}|${e.d}`).slice(0, 12);
const today = new Date().toISOString().slice(0, 10);
const keep = {}, todo = [];
for (const e of events) {
  if (old[e.id]?.h === key(e)) keep[e.id] = old[e.id];
  else if ((e.e || e.s).slice(0, 10) >= today) todo.push(e);
}
if (todo.length) {
  // The package's worker is CommonJS, but the package does not say so.
  fs.writeFileSync(path.join(PKG, 'worker', 'package.json'), '{"type":"commonjs"}');
  const {BatchTranslator, TranslatorBacking} = await import(path.join(PKG, 'translator.js'));
  const [model, shortlist, vocab] = [await file('model.pten.intgemm.alphas.bin'), await file('lex.50.50.pten.s2t.bin'), await file('vocab.pten.spm')];
  class Local extends TranslatorBacking {
    async loadModelRegistery(){ return [{from: 'pt', to: 'en', files: {}}]; }
    async loadTranslationModel(){ return {model, shortlist, vocabs: [vocab], qualityModel: null, config: {}}; }
  }
  // Two workers only for long lists: in a short one, the second is ready when the queue is already empty and the package breaks.
  const opt = {workers: todo.length > 16 ? 2 : 1, batchSize: 8, pivotLanguage: null}, tr = new BatchTranslator(opt, new Local(opt));
  const one = async s => {
    s = calm((s || '').trim());
    return s ? fix(s, (await tr.translate({from: 'pt', to: 'en', text: s, html: false})).target.text) : '';
  };
  await Promise.all(todo.map(async e => { keep[e.id] = {h: key(e), t: await one(e.t), st: await one(e.st), d: await one(e.d)}; }));
  await tr.delete();
}
const sorted = Object.fromEntries(Object.keys(keep).sort().map(k => [k, keep[k]]));
fs.writeFileSync(OUT, JSON.stringify(sorted, null, 0).replace(/\},"/g, '},\n"'));
console.log(`${todo.length} events translated, ${Object.keys(keep).length} in all`);
process.exit(0);
