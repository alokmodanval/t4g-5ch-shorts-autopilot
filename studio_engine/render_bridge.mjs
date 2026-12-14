/**
 * Portable Remotion Bundle/Prebuilt Serve & Render Bridge (Windows Chrome & Ubuntu CI).
 * Reuses prebuilt remotion/build/ if present and auto-scales CPU concurrency!
 */
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REMOTION_ROOT = path.join(__dirname, 'remotion');
const require = createRequire(path.join(REMOTION_ROOT, 'package.json'));
const { bundle } = require('@remotion/bundler');
const { renderMedia, renderStill, selectComposition } = require('@remotion/renderer');

const [, , propsJsonPath, outVideoPath, outThumbPath] = process.argv;
if (!propsJsonPath || !outVideoPath) {
  console.error('Usage: node render_bridge.mjs <props.json> <clean_video.mp4> [thumb.png]');
  process.exit(1);
}

const ENTRY_POINT = path.join(REMOTION_ROOT, 'src/index.ts');
const PUBLIC_DIR = path.join(REMOTION_ROOT, 'public');
const PREBUILT_DIR = path.join(REMOTION_ROOT, 'build');

function findChrome() {
  if (process.env.CHROME_EXECUTABLE && fs.existsSync(process.env.CHROME_EXECUTABLE)) {
    return process.env.CHROME_EXECUTABLE;
  }
  const winChrome = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
  if (fs.existsSync(winChrome)) return winChrome;
  return undefined;
}

async function main() {
  const payload = JSON.parse(fs.readFileSync(propsJsonPath, 'utf8'));
  const compId = payload.aspect === '9x16' ? 'StudioVertical' : 'StudioLandscape';

  const capturesDir = path.join(PUBLIC_DIR, 'run-captures');
  fs.rmSync(capturesDir, { recursive: true, force: true });
  fs.mkdirSync(capturesDir, { recursive: true });
  for (const sc of payload.scenes || []) {
    const cap = sc?.visual_spec?.capture_image;
    if (cap && fs.existsSync(cap)) {
      const bn = path.basename(cap);
      fs.copyFileSync(cap, path.join(capturesDir, bn));
      sc.visual_spec.capture_image = `run-captures/${bn}`;
    } else if (sc?.visual_spec?.capture_image && !fs.existsSync(path.join(PUBLIC_DIR, sc.visual_spec.capture_image))) {
      delete sc.visual_spec.capture_image;
    }
  }

  let serveUrl;
  if (fs.existsSync(path.join(PREBUILT_DIR, 'index.html'))) {
    serveUrl = PREBUILT_DIR;
    console.log(`[Remotion] Reusing prebuilt bundle for ${compId}`);
  } else {
    console.log(`[Remotion] Bundling ${compId}...`);
    serveUrl = await bundle({ entryPoint: ENTRY_POINT, publicDir: PUBLIC_DIR });
  }

  const browserExecutable = findChrome();
  const concurrency = Math.max(2, Math.min(4, os.cpus()?.length || 2));
  const composition = await selectComposition({ serveUrl, id: compId, inputProps: payload, browserExecutable });

  fs.mkdirSync(path.dirname(outVideoPath), { recursive: true });
  console.log(`[Remotion] Rendering ${composition.width}x${composition.height} (${composition.durationInFrames}f @ ${composition.fps}fps, conc=${concurrency})...`);

  await renderMedia({
    composition,
    serveUrl,
    codec: 'h264',
    outputLocation: outVideoPath,
    inputProps: payload,
    crf: 19,
    pixelFormat: 'yuv420p',
    concurrency,
    browserExecutable,
    chromiumOptions: { enableMultiProcessOnLinux: true },
    onProgress: ({ progress }) => {
      const pct = Math.round(progress * 100);
      if (pct % 25 === 0) process.stdout.write(`[Remotion] ${pct}%\n`);
    },
  });

  if (outThumbPath && payload.thumbProps) {
    const thumbComp = await selectComposition({ serveUrl, id: 'StudioThumbnail', inputProps: payload.thumbProps, browserExecutable });
    fs.mkdirSync(path.dirname(outThumbPath), { recursive: true });
    await renderStill({ composition: thumbComp, serveUrl, output: outThumbPath, inputProps: payload.thumbProps, browserExecutable });
    console.log(`[Remotion] Rendered thumbnail -> ${outThumbPath}`);
  }
}

main().catch((err) => { console.error(err); process.exit(1); });
