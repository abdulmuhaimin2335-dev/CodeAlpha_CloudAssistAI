// Cold local preview, single tab, no chat. Network sizes include uncached browser requests.
import {chromium} from 'playwright-core'
import assert from 'node:assert/strict'

const browser = await chromium.launch({channel:'msedge'})
const samples = []
try {
  for (let run = 0; run < 5; run++) {
    const page = await browser.newPage({viewport:{width:390,height:844}, isMobile:true, hasTouch:true})
    const cdp = await page.context().newCDPSession(page)
    await cdp.send('Network.enable')
    await cdp.send('Network.setCacheDisabled',{cacheDisabled:true})
    await cdp.send('Network.emulateNetworkConditions',{offline:false,latency:80,downloadThroughput:500000,uploadThroughput:125000})
    await cdp.send('Emulation.setCPUThrottlingRate',{rate:4})
    let bytes = 0, requests = 0
    cdp.on('Network.loadingFinished', event => {bytes += event.encodedDataLength; requests++})
    await page.addInitScript(() => {
      window.metrics = {lcp:0,cls:0}
      new PerformanceObserver(entries => {
        for (const event of entries.getEntries()) window.metrics.lcp = event.startTime
      }).observe({type:'largest-contentful-paint', buffered:true})
      new PerformanceObserver(entries => {
        for (const event of entries.getEntries()) if (!event.hadRecentInput) window.metrics.cls += event.value
      }).observe({type:'layout-shift', buffered:true})
    })
    await page.goto('http://127.0.0.1:5173/')
    await page.locator('.primary').waitFor()
    await page.evaluate(() => document.fonts.ready)
    await page.waitForTimeout(1500)
    const row = {...await page.evaluate(() => window.metrics), bytes, requests}
    assert.ok(row.lcp > 0 && requests > 0 && bytes > 0)
    samples.push(row)
    await page.context().close()
  }
  console.table(samples)
  const med = key => samples.map(row => row[key]).sort((a,b) => a-b)[2]
  assert.ok(med('lcp') <= 2500 && med('cls') <= .1 && med('bytes') <= 409600 && med('requests') <= 8)
} finally {
  await browser.close()
}
