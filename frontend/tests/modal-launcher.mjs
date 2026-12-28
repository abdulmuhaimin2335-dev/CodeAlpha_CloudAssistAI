import {chromium} from 'playwright-core'
import assert from 'node:assert/strict'

const browser = await chromium.launch({channel:'msedge'})
const url = 'http://127.0.0.1:5173/'
const errors = []
async function visit(width,height,scale=1) {
  const page = await browser.newPage({viewport:{width,height}, deviceScaleFactor:scale, reducedMotion:'reduce'})
  page.setDefaultTimeout(3500)
  page.on('pageerror', e => errors.push(e.message))
  await page.goto(url)
  await page.evaluate(() => document.fonts.ready)
  return page
}

async function keyboard(width,height) {
  const page = await visit(width,height)
  const focused = async selector => assert.ok(await page.evaluate(s =>
    document.hasFocus() && document.activeElement.matches(s),selector),selector)
  const key = async (name,selector) => {
    await page.keyboard.press(name)
    await focused(selector)
  }
  await page.locator('.launcher').click()
  await focused('textarea')
  assert.ok(await page.locator('dialog:modal[aria-modal="true"]').isVisible())
  await page.evaluate(() => document.querySelector('nav a').focus())
  await focused('textarea')
  await key('Tab','[aria-label="Minimize chat"]')
  await key('Shift+Tab','textarea')
  await page.locator('textarea').fill('draft')
  await key('Tab','[aria-label="Send question"]')
  await key('Tab','[aria-label="Reset conversation"]')
  await key('Shift+Tab','[aria-label="Send question"]')
  await key('Tab','[aria-label="Reset conversation"]')
  await key('Enter','.confirmation button:first-of-type')
  await key('Tab','.confirmation button:last-of-type')
  await key('Tab','[aria-label="Minimize chat"]')
  await key('Shift+Tab','.confirmation button:last-of-type')
  await key('Escape','textarea')
  assert.equal(await page.locator('textarea').inputValue(),'draft')
  await key('Escape','.launcher')
  await page.locator('.primary').click()
  await page.locator('[aria-label="Minimize chat"]').click()
  await focused('.primary')
  await page.locator('.outline').click()
  await page.setViewportSize({width:1024,height:768})
  await page.locator('dialog[aria-modal="false"]').waitFor()
  await page.locator('nav a').first().focus()
  await focused('nav a')
  await page.setViewportSize({width,height})
  await page.locator('dialog:modal').waitFor()
  await key('Escape','.outline')
  await page.close()
  console.log('PASS focus cycle, background, Escape, restoration and resize',width)
}

// Simulate browser zoom with the corresponding CSS viewport and device scale.
async function layout(w,h,scale) {
  const page = await visit(Math.round(w/scale),Math.round(h/scale),scale)
  const result = await page.evaluate(async () => {
    const launcher = document.querySelector('.launcher')
    const controls = [...document.querySelectorAll('a,main button,header button,summary')]
    const collisions = []
    const positions = new Set([0])
    for (const el of controls) {
      const box = el.getBoundingClientRect()
      if (box.top >= 0) positions.add(Math.max(0,box.bottom-innerHeight+48))
    }
    positions.add(document.body.scrollHeight)
    for (const y of positions) {
      window.scrollTo(0,y)
      await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))
      const b = launcher.getBoundingClientRect()
      for (const el of controls) {
        const a = el.getBoundingClientRect()
        if (a.right>b.left && a.left<b.right && a.bottom>b.top && a.top<b.bottom)
          collisions.push([el.innerText,scrollY])
      }
    }
    return {collisions, overflow:document.documentElement.scrollWidth-innerWidth,
      reachable:launcher.getBoundingClientRect().bottom<=innerHeight}
  })
  assert.deepEqual(result,{collisions:[],overflow:0,reachable:true})
  await page.locator('.launcher').click()
  await page.locator('dialog').waitFor()
  await page.keyboard.press('Escape')
  await page.close()
  console.log('PASS launcher',w,h,scale*100+'% equivalent')
}

try {
  for (const size of [[360,800],[390,844]]) await keyboard(...size)
  for (const h of [768,574]) for (const zoom of [1,2,4]) await layout(1024,h,zoom)
  for (const size of [[360,800],[390,844],[768,1024],[1440,940],[1920,1080]]) await layout(...size,1)
  assert.deepEqual(errors,[])
} finally {
  await browser.close()
}
