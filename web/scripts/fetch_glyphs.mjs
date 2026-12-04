// Descarga reproducible de los glyphs PBF (SDF) que usa MapLibre para las etiquetas. Sin dependencias.
// Origen: openmaptiles/fonts (rama gh-pages, commit fijado), generados con fontnik a partir de Noto Sans (SIL OFL 1.1).
// Uso, desde web/: node scripts/fetch_glyphs.mjs   (verifica SHA-256 y escribe en public/glyphs/)
import { createHash } from 'node:crypto';
import { mkdirSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const PAGES_COMMIT = '025ff2b2f84cc0fdf11f7b1d74b3a784595fe7a4';
const LICENSE_COMMIT = 'd48c5fce2fc58b55c98d353558d807cac45e7262';
const BASE = `https://raw.githubusercontent.com/openmaptiles/fonts/${PAGES_COMMIT}`;

// Latín básico y Latin-1 (tildes, ñ, ¿, ¡) y puntuación general (–, —, “ ”). Coinciden con GLYPH_RANGES de labels.ts.
const FILES = {
  'Klokantech Noto Sans Regular/0-255.pbf': '2b5324d3fcaa58f93c71d4e6ee70eba532f15585401d764daf99efc427a62693',
  'Klokantech Noto Sans Regular/8192-8447.pbf': 'a62e17817c512a5991bdc2167f952d90633570d1bdf7e76d80a456cfff7fd67a',
  'Klokantech Noto Sans Bold/0-255.pbf': '973da4ac63b175a25ca7c1357593d52741851e18df624e92cf3899c59b7588d9',
  'Klokantech Noto Sans Bold/8192-8447.pbf': '8a84473dd7dfecc4e132f1d5204847d6777e50a3280c55943a28df180a2be955',
};

const out = join(dirname(fileURLToPath(import.meta.url)), '..', 'public', 'glyphs');

async function download(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${response.status} al descargar ${url}`);
  return Buffer.from(await response.arrayBuffer());
}

for (const [path, expected] of Object.entries(FILES)) {
  const data = await download(`${BASE}/${path.split('/').map(encodeURIComponent).join('/')}`);
  const actual = createHash('sha256').update(data).digest('hex');
  if (actual !== expected) throw new Error(`SHA-256 distinto en ${path}: ${actual}`);
  mkdirSync(join(out, dirname(path)), { recursive: true });
  writeFileSync(join(out, path), data);
  console.log(`ok ${path} (${data.length} bytes)`);
}

const license = await download(`https://raw.githubusercontent.com/openmaptiles/fonts/${LICENSE_COMMIT}/noto-sans/LICENSE`);
writeFileSync(join(out, 'OFL.txt'), license);
console.log('ok OFL.txt');
