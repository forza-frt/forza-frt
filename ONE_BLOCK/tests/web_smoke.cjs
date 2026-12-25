// Touch smoke test of build/web in an emulated iPhone: node tests/web_smoke.cjs [screenshot dir]
const {chromium, devices} = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '../build/web'), out = process.argv[2] || path.join(__dirname, '../build');
const type = {'.html': 'text/html', '.js': 'text/javascript', '.wasm': 'application/wasm', '.png': 'image/png'};
const server = http.createServer((q, r) => {
  const f = path.join(root, q.url === '/' ? 'index.html' : path.basename(q.url));
  if (!fs.existsSync(f)) { r.writeHead(404); return r.end(); }
  r.writeHead(200, {'Content-Type': type[path.extname(f)] || 'application/octet-stream'}); fs.createReadStream(f).pipe(r);
}).listen(0);
(async () => {
  const b = await chromium.launch({args: ['--use-gl=swiftshader', '--enable-unsafe-swiftshader']});
  const p = await (await b.newContext(devices['iPhone 13'])).newPage(), errors = [];
  p.on('pageerror', e => errors.push(e.message)); p.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  const cdp = await p.context().newCDPSession(p), {width: W, height: H} = p.viewportSize();
  const wait = ms => p.waitForTimeout(ms), shot = n => p.screenshot({path: `${out}/web_${n}.png`});
  const touch = (type, x, y) => cdp.send('Input.dispatchTouchEvent', {type, touchPoints: type === 'touchEnd' ? [] : [{x, y}]});
  const swipe = async (dx, dy) => {
    await touch('touchStart', W / 2, H / 2);
    for (let i = 1; i < 5; i++) { await touch('touchMove', W / 2 + dx * i * 6, H / 2 + dy * i * 6); await wait(25); }
    await touch('touchEnd'); await wait(700);
  };
  const tap = async (x, y, ms = 1800) => { await touch('touchStart', x, y); await wait(90); await touch('touchEnd'); await wait(ms); };
  const boot = async () => { await p.goto(`http://localhost:${server.address().port}/`); await p.waitForSelector('#load', {state: 'hidden', timeout: 45000}); await wait(3500); };
  await boot(); await shot('1_menu');
  const s = W / 720, h = H / s; // viewport units: column is laid out from the bottom of the menu
  const at = fromBottom => H - fromBottom * s;
  await tap(W / 2, at(+(process.env.PLAY_Y || 500))); await tap(W / 2, at(75), 900); await shot('2_level');  // hint button
  for (let i = 0; i < 3; i++) await swipe(1, 0);
  await wait(3500); await shot('3_complete');
  await tap(W * .66, H / 2 + 215 * s, 2500); await shot('4_share');
  const card = await p.isVisible('#card');
  await boot(); await shot('5_after_reload');
  console.log(JSON.stringify({card, errors: errors.slice(0, 5)}));
  await b.close(); server.close();
})().catch(e => { console.error(e); process.exit(1); });
