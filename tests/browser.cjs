const { chromium } = require('playwright');
const { pathToFileURL } = require('node:url');
const path = require('node:path');
const assert = require('node:assert/strict');

(async () => {
  const browser = process.env.BROWSER_CDP ? await chromium.connectOverCDP(process.env.BROWSER_CDP) : await chromium.launch({headless:true, executablePath:process.env.BROWSER_PATH});
  try {
    for (const width of [390, 1280]) {
      const page = await browser.newPage({viewport:{width,height:850}});
      const errors = [];
      page.on('pageerror', err => errors.push(err.message));
      const target = process.argv[2];
      await page.goto(target.startsWith('http://') ? target : pathToFileURL(path.resolve(target)).href);
      assert.equal(await page.locator('#ranking tr').count(),3);
      await page.locator('#query').fill('demo-e');
      assert.equal(await page.locator('#ranking tr').count(),1);
      await page.locator('#minimum').fill('100');
      assert.equal(await page.locator('#empty').isVisible(),true);
      await page.locator('#right').selectOption('DEMO-B');
      assert.match(await page.locator('#compareHead').innerText(),/DEMO-B/);
      assert.equal(await page.locator('#simulation').isVisible(),true);
      assert.equal(await page.evaluate(() => document.body.scrollWidth <= innerWidth),true);
      const event = page.waitForEvent('download');
      await page.getByRole('link',{name:/PDF/}).click();
      assert.equal((await event).suggestedFilename(),'ranking.pdf');
      assert.deepEqual(errors,[]);
      await page.close();
      console.log('PASS dashboard width=' + width);
    }
  } finally { await browser.close() }
})().catch(err => {console.error(err);process.exitCode=1});
