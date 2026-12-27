const { chromium } = require('playwright');
const { pathToFileURL } = require('node:url');
const path = require('node:path');
const assert = require('node:assert/strict');

(async () => {
  const browser = await chromium.launch({headless:true, executablePath:process.env.BROWSER_PATH});
  try {
    for (const width of [390,1280]) {
      const page = await browser.newPage({viewport:{width,height:850}});
      const errors = [];
      page.on('pageerror', error=>errors.push(error.message));
      const target = process.argv[2];
      await page.goto(target.startsWith('http://') ? target : pathToFileURL(path.resolve(target)).href);
      assert.equal(await page.locator('#models .card').count(),3);
      assert.equal(await page.locator('#positions tr').count(),3);
      assert.equal(await page.locator('#scenarios tr').count(),2);
      assert.equal(await page.locator('#checks tr').count(),3);
      assert.equal(await page.locator('#empty').isVisible(),false);
      assert.equal(await page.evaluate(()=>document.body.scrollWidth <= innerWidth),true);
      await page.getByText('Hipóteses e limitações',{exact:true}).click();
      assert.ok(await page.locator('#warnings li').count()>=10);
      const download = page.waitForEvent('download');
      await page.getByRole('link',{name:'Relatório JSON ↓'}).click();
      assert.equal((await download).suggestedFilename(),'risk.json');
      assert.deepEqual(errors,[]);
      console.log('PASS portfolio risk width='+width);
      await page.close();
    }
  } finally { await browser.close() }
})().catch(error=>{console.error(error);process.exitCode=1});
