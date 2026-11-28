// Renders ondra-call.html to ondra-call.png (1600x900), the reception monitor's screen in the 3D scene.
const { chromium } = require('playwright');
(async () => { const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1600, height: 900 } });
  await p.goto('file://' + __dirname + '/ondra-call.html'); await p.evaluate(() => document.fonts.ready); await p.waitForTimeout(300);
  await p.screenshot({ path: __dirname + '/ondra-call.png' }); await b.close(); })();
