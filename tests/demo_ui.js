// Thử trang demo trên Chromium: hình, số trên màn hình và file CSV phải cùng một danh sách.
// node tests/demo_ui.js [file hoặc URL] [thư mục ảnh]     Cần gói playwright.
const { chromium } = require('playwright'), fs = require('fs'), path = require('path');
const { solve } = require('../demo/ma_nguon/solver.js'), D = require('../demo/ma_nguon/data.json');
const target = process.argv[2] || path.join(__dirname, '../docs/index.html'), shots = process.argv[3];
const url = /^https?:/.test(target) ? target : 'file://' + path.resolve(target);
const rows = [], check = (name, ok, actual) => rows.push([ok ? 'PASS' : 'FAIL', name, actual]);
const vi = (x, d) => x.toLocaleString('vi-VN', { minimumFractionDigits: d, maximumFractionDigits: d });

(async () => {
  const browser = await chromium.launch(), page = await browser.newPage({ viewport: { width: 1366, height: 768 }, reducedMotion: 'reduce', deviceScaleFactor: 2 });
  const errors = [], external = [];
  page.on('pageerror', e => errors.push(String(e)));
  page.on('request', r => { if (/^http/.test(r.url()) && !r.url().startsWith(url)) external.push(r.url()); });
  await page.goto(url);
  const tab = j => page.click(`[data-j="${j}"]`), text = s => page.innerText(s);
  const set = async v => { for (const [k, x] of Object.entries(v)) await page.fill('#k-' + k, String(x)); };
  const shot = async n => shots && page.screenshot({ path: path.join(shots, n + '.png') });

  await tab(2);
  await page.fill('#b-bud', '3');
  const want = { area: 13, ratio: 262, milp: 231 }, got = {};
  for (const k in want) {
    await page.click(`#b-rule [data-k=${k}]`);
    got[k] = await text('#b-num');
    if (k !== 'ratio') await shot('chon_mai_' + k);
  }
  check('500 tỷ: số mái theo ba cách chọn', Object.entries(want).every(([k, n]) => got[k].includes(`\n${n}\n`)), JSON.stringify(want));
  check('MILP 500 tỷ hiện 57,9 triệu số', got.milp.includes('57,9 triệu'), '57,9 triệu số');

  const cases = [[0, 30, 0, 0], [30, 10, 5, 7], [30, 10, 25, 7], [20, 15, 20, 5], [40, 5, 30, 10], [0, 30, 0, 1.5], [0, 10, 0, 0]];
  let ok = 0;
  for (const [dn, cap, pub, trust] of cases) {
    await tab(4);
    await set({ dn, cap, pub, trust });
    const r = solve(D, { B: 500, capex: 12.5, dn: dn / 100, cap: cap >= 30 ? 1 : cap / 100, pub: pub / 100, trust: 1 - trust / 100 });
    const s = await text('#r-num');
    await page.click('#r-go');
    const end = await text('#end'), wait = page.waitForEvent('download');
    await page.click('#csv');
    const lines = fs.readFileSync(await (await wait).path(), 'utf-8').split('\n').slice(12).map(l => l.split(',')[1]);
    ok += r.ok && s.includes(vi(r.n, 0)) && s.includes(vi(r.g / 1e6, 1)) && end.startsWith(vi(r.n, 0) + ' mái') && lines.join() === r.pick.map(i => D.id[i]).join();
  }
  check('Màn hình, đề xuất và CSV cùng một danh sách', ok === cases.length, `${ok}/${cases.length} cấu hình`);
  await shot('de_xuat');

  await tab(4);
  await page.evaluate(() => { const a = document.getElementById('k-dn'); a.max = 100; a.value = 100; document.getElementById('k-cap').value = 5; a.dispatchEvent(new Event('input')); });
  const warn = await text('#r-h');
  await page.click('#r-go');
  check('Yêu cầu không thể đạt: không đưa danh sách, khoá nút tải', warn.includes('chưa tìm được') && await page.isDisabled('#csv'), warn.slice(0, 60));

  let bad = 0;
  for (const j of [1, 2, 3, 4, 5]) { await tab(j); bad += /NaN|undefined|Infinity/.test(await text('body')); }
  await tab(3);
  for (const p of [1, 2, 3, 4]) { await page.click(`#m-steps [data-p="${p}"]`); bad += /NaN|undefined|Infinity/.test(await text('body')); await shot('ml_' + p); }
  check('Không có NaN hay undefined ở 5 màn và 4 bước ML', bad === 0, `${bad} màn lỗi`);
  check('Không lỗi JavaScript, không gọi mạng ngoài', !errors.length && !external.length, `${errors.length} lỗi, ${external.length} yêu cầu ngoài`);
  await browser.close();
  rows.forEach(r => console.log(r.join(' | ')));
  const pass = rows.filter(r => r[0] === 'PASS').length;
  console.log(`${pass}/${rows.length} PASS  ${url.startsWith('http') ? url : path.basename(target)}`);
  process.exit(pass === rows.length ? 0 : 1);
})().catch(e => { console.error(e); process.exit(1); });
