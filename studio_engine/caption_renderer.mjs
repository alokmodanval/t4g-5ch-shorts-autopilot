/**
 * Cross-platform HarfBuzz PNG caption pill renderer (Windows Chrome & Linux Playwright Chromium).
 * Usage: node caption_renderer.mjs <cues.json> <outDir> <9x16|16x9> [keywords_csv]
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(path.join(__dirname, 'remotion/package.json'));
const { chromium } = require('playwright');

const [, , cuesJsonPath, outDir, aspect = '9x16', extraKeywordsCsv = ''] = process.argv;
if (!cuesJsonPath || !outDir) {
  console.error('Usage: node caption_renderer.mjs <cues.json> <outDir> <9x16|16x9> [keywords_csv]');
  process.exit(1);
}

const FONTS_DIR = path.join(__dirname, 'assets/fonts');
const WIDTH = aspect === '9x16' ? 1080 : 1920;
const HEIGHT = aspect === '9x16' ? 230 : 180;
const FONT_SIZE = aspect === '9x16' ? 38 : 34;

const DEFAULT_HIGHLIGHTS = new Set([
  'ai', 'ml', 'llm', 'chatgpt', 'python', 'api', 'gpu', 'cpu', 'tokens', 'neural',
  'shortcut', 'tools4genz', 't4g', 'physics', 'einstein', 'atom', 'quantum',
  'rigveda', 'mantra', 'agni', 'remotion', 'gemini', 'lufs', 'passkey', 'git',
  ...extraKeywordsCsv.split(',').map((s) => s.trim().toLowerCase()).filter(Boolean),
]);

function findChrome() {
  if (process.env.CHROME_EXECUTABLE && fs.existsSync(process.env.CHROME_EXECUTABLE)) {
    return process.env.CHROME_EXECUTABLE;
  }
  const winChrome = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
  if (fs.existsSync(winChrome)) return winChrome;
  return undefined;
}

function escapeHtml(s) {
  return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

function formatTokens(text) {
  return String(text)
    .split(/\s+/)
    .filter(Boolean)
    .map((tok) => {
      const clean = tok.toLowerCase().replace(/[^a-z0-9\u0900-\u097F%]/g, '');
      const hl = DEFAULT_HIGHLIGHTS.has(clean) || /^\d+(?:\.\d+)?%?$/.test(clean);
      return hl ? `<span class="hl">${escapeHtml(tok)}</span>` : `<span>${escapeHtml(tok)}</span>`;
    })
    .join(' ');
}

function fontDataUri(fileName) {
  const buf = fs.readFileSync(path.join(FONTS_DIR, fileName));
  return `data:font/ttf;base64,${buf.toString('base64')}`;
}

async function main() {
  fs.mkdirSync(outDir, { recursive: true });
  const cues = JSON.parse(fs.readFileSync(cuesJsonPath, 'utf8'));
  const notoUri = fontDataUri('NotoSansDevanagari-Bold.ttf');
  const spaceUri = fontDataUri('SpaceGrotesk-Bold.ttf');
  const interUri = fontDataUri('Inter-Bold.ttf');

  const launchOpts = { headless: true, args: ['--no-sandbox', '--disable-gpu-sandbox', '--disable-dev-shm-usage'] };
  const chromeExe = findChrome();
  if (chromeExe) launchOpts.executablePath = chromeExe;

  const browser = await chromium.launch(launchOpts);
  const page = await browser.newPage({ viewport: { width: WIDTH, height: HEIGHT }, deviceScaleFactor: 1 });

  for (const c of cues) {
    const html = `<!DOCTYPE html><html><head><meta charset="utf-8" /><style>
  @font-face { font-family: 'NotoSansDevanagari'; src: url('${notoUri}') format('truetype'); font-weight: 700; }
  @font-face { font-family: 'SpaceGrotesk'; src: url('${spaceUri}') format('truetype'); font-weight: 700; }
  @font-face { font-family: 'Inter'; src: url('${interUri}') format('truetype'); font-weight: 700; }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body { width: ${WIDTH}px; height: ${HEIGHT}px; background: transparent !important; overflow: hidden; display: flex; align-items: center; justify-content: center; }
  .pill { max-width: ${aspect === '9x16' ? 920 : 1480}px; background: rgba(8, 11, 20, 0.93); border: 1.8px solid rgba(248, 250, 252, 0.20); border-radius: 18px; padding: ${aspect === '9x16' ? '14px 28px' : '12px 30px'}; box-shadow: 0 12px 32px rgba(0, 0, 0, 0.56); text-align: center; font-family: 'NotoSansDevanagari', 'Inter', sans-serif; font-size: ${FONT_SIZE}px; font-weight: 700; line-height: 1.38; color: #F8FAFC; }
  .hl { color: #00E5FF; font-family: 'SpaceGrotesk', 'NotoSansDevanagari', sans-serif; font-weight: 700; }
</style></head><body><div class="pill">${formatTokens(c.text)}</div></body></html>`;
    await page.setContent(html, { waitUntil: 'load' });
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({ path: path.join(outDir, `cue_${String(c.index).padStart(4, '0')}.png`), omitBackground: true });
  }

  await browser.close();
  console.log(`[Captions] Rendered ${cues.length} HarfBuzz pill PNGs (${WIDTH}x${HEIGHT})`);
}

main().catch((err) => { console.error(err); process.exit(1); });
