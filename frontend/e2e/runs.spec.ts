import { randomUUID } from 'node:crypto'
import { expect, test, type Page } from '@playwright/test'

async function startRun(page: Page): Promise<string> {
  await page.goto('/register')
  await page.getByLabel('Email').fill(`e2e-${randomUUID()}@example.com`)
  await page.getByLabel('Password', { exact: true }).fill('correct horse battery')
  await page.getByRole('button', { name: 'Create account' }).click()
  await page.getByRole('link', { name: 'Test runs' }).click()
  await page.getByRole('button', { name: 'Start a test run' }).click()
  await page.waitForURL(/\/runs\/.+/)
  return page.url()
}

const step = (page: Page, name: string) => page.getByRole('listitem').filter({ hasText: name })

test('refreshing or reopening the page continues the same run', async ({ page, context }) => {
  const url = await startRun(page)
  await expect(step(page, 'Read the patient note').getByRole('img', { name: 'Done' })).toBeVisible()

  await page.reload()
  expect(page.url()).toBe(url)
  await expect(step(page, 'Read the patient note').getByRole('img', { name: 'Done' })).toBeVisible()
  await expect(step(page, 'Find trials').getByRole('img', { name: 'In progress' })).toBeVisible()

  // Close the page. The run goes on without it, up to the question.
  await page.close()
  const reopened = await context.newPage()
  await reopened.goto(url)
  await reopened.getByLabel('Not sure').check()
  await reopened.getByRole('button', { name: 'Continue' }).click()
  await expect(reopened.getByText('Finished')).toBeVisible()

  // One run, started once, with the first two steps done once.
  const events = await (await reopened.request.get(`/api/v1${new URL(url).pathname}/events`)).text()
  const count = (text: string) => events.split(text).length - 1
  expect(count('"type": "started"')).toBe(1)
  expect(count('"type": "step_started", "payload": {"step": "read_note"}')).toBe(1)
  expect(count('"type": "step_started", "payload": {"step": "find_trials"}')).toBe(1)
  await reopened.goto('/runs')
  await expect(reopened.getByRole('listitem')).toHaveCount(1)
})

test('a cancelled run stops and stays cancelled', async ({ page }) => {
  await startRun(page)
  await expect(step(page, 'Read the patient note').getByRole('img', { name: 'In progress' })).toBeVisible()
  await page.getByRole('button', { name: 'Cancel run' }).click()
  await expect(page.getByText('Cancelled')).toBeVisible()

  await page.waitForTimeout(4000) // longer than the step that was running
  await page.reload()
  await expect(page.getByText('Cancelled')).toBeVisible()
  await expect(step(page, 'Read the patient note').getByRole('img', { name: 'Stopped' })).toBeVisible()
})
