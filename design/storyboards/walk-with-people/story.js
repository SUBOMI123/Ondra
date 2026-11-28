const { chromium } = require('playwright');
(async () => { const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1536, height: 864 } });
  await p.goto('file://' + __dirname + '/story.html'); await p.evaluate(() => document.fonts.ready);
  for (let i = 1; i <= 5; i++) {
    await p.evaluate((i) => { document.querySelectorAll('.frame').forEach(f => f.classList.remove('on')); document.getElementById('f' + i).classList.add('on'); }, i);
    await p.waitForTimeout(200); await p.screenshot({ path: __dirname + `/story-${i}.jpg`, type: 'jpeg', quality: 86 });
  }
  await b.close(); })();
