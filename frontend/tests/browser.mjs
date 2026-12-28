import {chromium} from 'playwright-core'
import AxeBuilder from '@axe-core/playwright'
import assert from 'node:assert/strict'

const base = 'http://127.0.0.1:5173/'
const browser = await chromium.launch({channel:'msedge'})
const errors = []
let audits = 0
const pause = ms => new Promise(resolve => setTimeout(resolve, ms))
const button = (page,name) => page.getByRole('button',{name,exact:true})
async function setup(width,height) {
  const context = await browser.newContext({viewport:{width,height}, hasTouch:width < 641,
    isMobile:width < 641, reducedMotion:'reduce'})
  const page = await context.newPage()
  page.setDefaultTimeout(4200)
  page.on('pageerror', e => errors.push(e.message))
  page.on('console', msg => {
    if (msg.type() === 'error' && !msg.text().includes('net::ERR_INTERNET_DISCONNECTED')) errors.push(msg.text().slice(0,120))
  })
  const calls = []
  await page.route('**/*', route => {
    const url = route.request().url()
    if (!url.startsWith(base)) {
      errors.push('Unexpected external request')
      return route.abort()
    }
    if (url.includes('/api/')) calls.push(url.slice(base.length))
    return route.continue()
  })
  await page.goto(base)
  await page.evaluate(() => document.fonts.ready)
  assert.deepEqual(calls,[])
  return {context,page,calls}
}
async function audit(page) {
  const result = await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']).analyze()
  assert.deepEqual(result.violations.map(v => [v.id, v.nodes.map(n => n.target)]), [])
  audits++
}
async function fits(page) {
  const clipped = await page.evaluate(() => [...document.querySelectorAll('html,body,.wrap,.quick button,dialog,.transcript,.bar,.entry,.bubble,.visitor')].filter(e => e.scrollWidth > e.clientWidth + 1).map(e => e.className || e.tagName))
  assert.deepEqual(clipped,[])
  if (await page.locator('dialog').isVisible()) {
    const bounds = await page.locator('.entry').boundingBox()
    assert.ok(bounds.y >= 0 && bounds.y + bounds.height <= page.viewportSize().height)
  }
}
async function snap(page,name) {
  await page.mouse.move(0,0)
  await page.screenshot({path:'test-results/' + name + '.png'})
}
async function layouts(width,height) {
  const {context,page} = await setup(width,height)
  const chat = page.locator('dialog')
  const field = page.locator('textarea')
  await fits(page)
  if ([1440,390,768].includes(width)) await snap(page,width)
  await audit(page)
  await page.keyboard.press('Tab')
  assert.ok(await page.locator('.skip').evaluate(e => e === document.activeElement))
  for (const link of await page.locator('nav a').all()) {
    await link.click()
    assert.equal(new URL(page.url()).hash,await link.getAttribute('href'))
  }
  for (const control of await page.locator('summary').all()) {
    await control.press('Enter')
    assert.ok(await control.evaluate(e => e.parentElement.open))
    await control.press('Space')
  }
  await page.locator('footer a').last().click()
  await button(page,'Ask CloudAssist').press('Enter')
  assert.ok(await field.evaluate(e => document.activeElement === e))
  assert.equal(await chat.evaluate(e => e.matches(':modal')),width <= 640)
  await fits(page)
  await audit(page)
  if ([1440,390,768].includes(width)) await snap(page,'chat'+width)
  assert.ok(await button(page,'Reset conversation').isDisabled())
  await field.fill('   ')
  assert.ok(await button(page,'Send question').isDisabled())
  await field.fill('x'.repeat(510))
  assert.equal((await field.inputValue()).length,500)
  await fits(page)
  await page.keyboard.press('Escape')
  assert.ok(await page.locator('.primary').evaluate(e => e === document.activeElement))
  await page.locator('.launcher').click()
  assert.equal((await field.inputValue()).length,500)
  await button(page,'Reset conversation').click()
  await page.keyboard.press('Escape')
  assert.equal((await field.inputValue()).length,500)
  await button(page,'Reset conversation').click()
  await button(page,'Clear').click()
  assert.equal(await field.inputValue(),'')
  await button(page,'Minimize chat').click()
  await button(page,'Chat with us').click()
  assert.ok(await chat.isVisible())
  await page.evaluate(() => {document.documentElement.style.fontSize = '200%'})
  await fits(page)
  await context.close()
  console.log('PASS viewport',width,height)
}
async function flow(width) {
  const {context,page,calls} = await setup(width,width===390?844:940)
  const field = page.locator('textarea')
  const chat = page.locator('dialog')
  const answer = page.locator('[data-kind]')
  const send = async (text,kind) => {
    const n = await answer.count()
    await field.fill(text)
    await field.press('Enter')
    await answer.nth(n).waitFor()
    assert.equal(await answer.nth(n).getAttribute('data-kind'),kind)
  }
  await page.emulateMedia({reducedMotion:'no-preference'})
  if (width === 390) await page.locator('.primary').tap()
  else await page.locator('.primary').click()
  await chat.getByText('How much is shipping?').click()
  await answer.first().waitFor()
  assert.match(await answer.first().textContent(),/₹79.*₹1,500/)
  assert.deepEqual(calls,['api/chat'])
  await fits(page)
  await audit(page)
  await snap(page,'reply'+width)
  await button(page,'Helpful').click()
  await page.getByText('Thanks for your feedback').first().waitFor()
  assert.equal(await button(page,'Not helpful').count(),0)
  await field.fill('My parcel')
  await field.press('Shift+Enter')
  assert.ok((await field.inputValue()).includes('\n'))
  await field.press('Enter')
  await page.locator('[data-kind=clarify]').waitFor()
  await button(page,'Not helpful').click()
  await page.getByText('Thanks for your feedback').nth(1).waitFor()
  assert.equal(calls.filter(x => x === 'api/feedback').length,2)
  await send('Where is my food delivery?', 'fallback')
  await chat.getByText('What payment methods do you accept?').click()
  await answer.nth(3).waitFor()
  assert.match(await answer.nth(3).textContent(),/cards and UPI/)
  await pause(700)
  await send('<img src=x onerror=alert(1)>', 'fallback')
  assert.equal(await chat.locator('img').count(),0)
  await fits(page)
  await field.fill('draft')
  await button(page,'Minimize chat').click()
  await page.locator('.launcher').click()
  assert.equal(await answer.count(),5)
  assert.equal(await field.inputValue(),'draft')
  await button(page,'Reset conversation').click()
  await button(page,'Cancel').click()
  assert.equal(await answer.count(),5)
  await button(page,'Reset conversation').click()
  await button(page,'Clear').click()
  assert.equal(await answer.count(),0)
  await button(page,'Minimize chat').click()
  for (const [i,re] of [/₹79/, /tracking link/, /14 days/].entries()) {
    await pause(550)
    await page.locator('.quick button').nth(i).click()
    await answer.nth(i).waitFor()
    assert.match(await answer.nth(i).textContent(),re)
    await page.keyboard.press('Escape')
  }
  await page.reload()
  await page.locator('.launcher').click()
  assert.equal(await answer.count(),0)
  assert.deepEqual(await page.evaluate(() => [localStorage.length,sessionStorage.length,document.cookie]),[0,0,''])
  await context.close()
  console.log('PASS real chat and feedback',width)
}
async function faults() {
  const {context,page,calls} = await setup(390,844)
  await page.locator('.launcher').click()
  const input = page.locator('textarea')
  const answer = page.locator('[data-kind]')
  const block = r => r.abort('internetdisconnected')
  await input.fill('composing')
  await input.dispatchEvent('keydown',{key:'Enter',isComposing:true,bubbles:true})
  assert.equal(await input.inputValue(),'composing')
  await page.route('**/api/chat', block, {times:1})
  await input.fill('Where is my order?')
  await input.press('Enter')
  await button(page,'Retry').click()
  await answer.waitFor()
  assert.equal(await page.locator('.visitor').count(),1)
  await page.route('**/api/feedback',block,{times:1})
  await button(page,'Helpful').click()
  await button(page,'Retry feedback').click()
  await page.getByText('Thanks for your feedback').waitFor()
  let release
  const gate = new Promise(resolve => {release = resolve})
  await page.route('**/api/chat',async r => {await gate; await r.abort()},{times:1})
  await input.fill('Where is my order?')
  const n = calls.length
  await input.press('Enter')
  await page.locator('.waiting.visible').waitFor()
  await input.fill('new draft')
  await input.press('Enter')
  assert.ok(await button(page,'Send question').isDisabled())
  assert.equal(await input.inputValue(),'new draft')
  await button(page,'Reset conversation').click()
  await button(page,'Clear').click()
  release()
  await pause(200)
  assert.equal(await answer.count(),0)
  assert.equal(calls.length,n)
  let unblock
  const hold = new Promise(resolve => {unblock = resolve})
  await page.route('**/api/chat', async route => {await hold; await route.abort()}, {times:1})
  await input.fill('How much is shipping?')
  await input.press('Enter')
  await page.getByText('The request timed out.',{exact:false}).waitFor({timeout:12500})
  unblock()
  await button(page,'Retry').click()
  await answer.waitFor()
  await context.close()
  console.log('PASS timeout and retry')
  console.log('PASS network interruption, explicit retry and reset during request')
}
try {
  console.log('Edge',browser.version())
  for (const [w,h] of [[320,640],[360,800],[390,844],[768,1024],[1024,768],[1440,940],[1920,1080],[844,390]]) await layouts(w,h)
  await flow(390)
  await flow(1440)
  await faults()
  assert.deepEqual(errors,[])
  console.log('PASS',audits,'axe scans, no unexpected console or page errors')
} finally {
  await browser.close()
}
