const fs = require('node:fs')
const path = require('node:path')
const { parseEnv } = require('node:util')
const { chromium } = require('../frontend/node_modules/playwright')

const repo = path.resolve(__dirname, '..')
const origin = 'http://127.0.0.1:5173'
const demoEmails = ['demo-school@example.test', 'demo-transport@example.test']

function readPresentationUsers() {
  const envFile = path.join(repo, '.env')
  const configured = process.env.PG_DATA_DIR ?? (fs.existsSync(envFile) && parseEnv(fs.readFileSync(envFile, 'utf8')).PG_DATA_DIR)
  const directory = path.resolve(repo, configured || '.runtime-v3')
  for (const filename of ['demo-accounts.json', 'development.json']) {
    const target = path.join(directory, filename)
    if (!fs.existsSync(target)) continue
    const { users } = JSON.parse(fs.readFileSync(target, 'utf8'))
    if (demoEmails.every(email => typeof users?.[email] === 'string' && users[email].length)) {
      return Object.fromEntries(demoEmails.map(email => [email, users[email]]))
    }
  }
  throw new Error('Missing school or transport demo account')
}

async function openPresentationPage(page) {
  const users = readPresentationUsers()
  await page.addInitScript(({ users, origin }) => {
    if (window.top === window && location.origin === origin) {
      Object.defineProperty(window, 'policyGuardPresentationUsers', {value: users})
    }
  }, { users, origin })
  await page.goto(origin)
  await page.getByRole('region', { name: 'Demo logins' }).waitFor({timeout: 30000})
}

async function launchPresentationChrome() {
  const context = await chromium.launchPersistentContext('', {
    channel: 'chrome', headless: false, viewport: null, args: ['--start-maximized'],
  })
  try {
    const page = context.pages()[0] ?? await context.newPage()
    const session = await context.newCDPSession(page)
    // Hand file naming, the Downloads folder and duplicate names back to Chrome.
    await session.send('Browser.setDownloadBehavior', {behavior: 'default'})
    await session.detach()
    return page
  } catch (error) {
    await context.close()
    throw error
  }
}

async function present() {
  const page = await launchPresentationChrome()
  try {
    await openPresentationPage(page)
    console.log('School and Bus sign-in cards are ready in Chrome. Close the presentation window to end the demo.')
    await page.waitForEvent('close', {timeout: 0}).catch(() => {})
  } finally {
    await page.context().close()
  }
}

module.exports = { openPresentationPage, launchPresentationChrome }
if (require.main === module) present().catch(() => {
  console.error('Could not open the presentation. Check that Chrome is installed and the active workspace has both demo accounts.')
  process.exitCode = 1
})
