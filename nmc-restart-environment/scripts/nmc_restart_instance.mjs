#!/usr/bin/env node

import { createRequire } from 'node:module';
import { homedir } from 'node:os';
import { join, resolve } from 'node:path';
import { writeFile } from 'node:fs/promises';

const require = createRequire(join(homedir(), '.codex', 'skill-runtimes', 'nmc-restart-environment', 'package.json'));
const { chromium } = require('playwright');

const target = process.argv[process.argv.indexOf('--target') + 1];
const confirmed = process.argv[process.argv.indexOf('--confirmed-target') + 1];
const outputArg = process.argv.indexOf('--output');
const output = resolve(outputArg >= 0 ? process.argv[outputArg + 1] : '/tmp/nmc-restart-instance.json');
const headed = !process.argv.includes('--headless');
const startIfDown = process.argv.includes('--start-if-down');
if (!target || target !== confirmed) throw new Error('Target must exactly match --confirmed-target');
const username = process.env.NMC_USERNAME?.trim();
const password = process.env.NMC_PASSWORD?.trim();
if (!username || !password) throw new Error('NMC credentials are missing');
const nmcUrl = process.env.NMC_URL?.trim() || 'http://192.168.116.150:9999/nmc/rest/login';

const audit = {
    schemaVersion: 1,
    mode: startIfDown ? 'start-if-down' : 'restart',
    target,
    startedAt: new Date().toISOString(),
    events: [],
};
const record = (event, details = {}) => {
    audit.events.push({ at: new Date().toISOString(), event, ...details });
    console.log(JSON.stringify({ event, ...details }));
};
const sleep = (ms) => new Promise((resolvePromise) => setTimeout(resolvePromise, ms));

async function visible(locator) {
    const result = [];
    for (const candidate of await locator.all()) if (await candidate.isVisible()) result.push(candidate);
    return result;
}

async function clickOne(locator, label) {
    const matches = await visible(locator);
    if (matches.length !== 1) throw new Error(`${label}: expected one visible element, found ${matches.length}`);
    await matches[0].click();
}

async function login(page) {
    await page.goto(nmcUrl, { waitUntil: 'domcontentloaded', timeout: 30_000 });
    const passwordInputs = await visible(page.locator('input[type="password"]'));
    if (passwordInputs.length) {
        const usernameInputs = await visible(page.locator('input[type="text"], input:not([type])'));
        if (passwordInputs.length !== 1 || usernameInputs.length !== 1) throw new Error('Login inputs are ambiguous');
        await usernameInputs[0].fill(username);
        await passwordInputs[0].fill(password);
        await clickOne(page.getByRole('button', { name: '登录', exact: true }), 'login');
        await page.waitForLoadState('networkidle', { timeout: 30_000 }).catch(() => {});
    }
    if (!/NMC/i.test(await page.locator('body').innerText())) throw new Error('NMC branding not found');
    await clickOne(page.locator('a#appDetail[href="javascript:nPart();"]'), 'nPart menu');
    await sleep(700);
    await clickOne(page.locator('a[href="#ins"]').filter({ hasText: /^\s*实例\s*$/ }), 'instance tab');
    await sleep(700);
}

async function numericPages(page) {
    const texts = await page.locator('#ins .pagination a.page-link:visible').allTextContents();
    const values = texts.map((text) => Number(text.trim())).filter((value) => Number.isInteger(value) && value > 0);
    return [...new Set(values)].sort((a, b) => a - b);
}

async function exactTargetRow(page) {
    const pages = await numericPages(page);
    for (const pageNumber of pages.length ? pages : [1]) {
        if (pages.length > 1) {
            const links = await visible(page.locator('#ins .pagination a.page-link').filter({ hasText: new RegExp(`^\\s*${pageNumber}\\s*$`) }));
            if (links.length !== 1) throw new Error(`Page ${pageNumber} link is ambiguous`);
            await links[0].click();
            await sleep(400);
        }
        const rows = await visible(page.locator('#ins table tbody tr'));
        const matches = [];
        for (const row of rows) {
            const cells = (await row.locator('td').allTextContents()).map((text) => text.trim().replace(/\s+/g, ' '));
            if (cells[1] === target) matches.push({ row, cells });
        }
        if (matches.length > 1) throw new Error(`Duplicate target rows found for ${target}`);
        if (matches.length === 1) return matches[0];
    }
    throw new Error(`Target ${target} not found across pagination`);
}

async function targetState(page) {
    const { cells } = await exactTargetRow(page);
    if (cells.length < 8) throw new Error('Target row columns are incomplete');
    return { name: cells[1], partition: cells[2], ip: cells[3], port: cells[4], management: cells[5], state: cells[6] };
}

async function selectOnlyTarget(page) {
    const { row, cells } = await exactTargetRow(page);
    await page.locator('#ins input[type="checkbox"]:checked').evaluateAll((nodes) => nodes.forEach((node) => node.click()));
    const checkbox = row.locator('input[type="checkbox"]');
    if (await checkbox.count() !== 1) throw new Error(`Target checkbox is ambiguous; found ${await checkbox.count()}`);
    await checkbox.click();
    if (!(await checkbox.isChecked())) throw new Error('Target checkbox did not become checked');
    const checked = await page.locator('#ins tbody input[type="checkbox"]:checked').count();
    if (checked !== 1) throw new Error(`Expected one selected instance, found ${checked}`);
    const reread = (await row.locator('td').allTextContents()).map((text) => text.trim().replace(/\s+/g, ' '));
    if (reread[1] !== target || reread[3] !== cells[3] || reread[4] !== cells[4]) throw new Error('Target row changed after selection');
    return { name: reread[1], partition: reread[2], ip: reread[3], port: reread[4], management: reread[5], state: reread[6] };
}

async function confirmVisibleModal(page, action) {
    await sleep(350);
    const modals = await visible(page.locator('.modal'));
    if (!modals.length) return false;
    if (modals.length !== 1) throw new Error(`${action} confirmation modal is ambiguous`);
    const text = (await modals[0].innerText()).replace(/\s+/g, ' ');
    if (!(text.includes(target) || text.includes(action))) throw new Error(`${action} modal does not reconcile with target/action`);
    const buttons = await visible(modals[0].getByRole('button', { name: /^(确定|确认|是)$/ }));
    if (buttons.length !== 1) throw new Error(`${action} confirmation button is ambiguous`);
    await buttons[0].click();
    return true;
}

async function clickAction(page, action) {
    const selected = await selectOnlyTarget(page);
    record(`${action}-selection-verified`, selected);
    let dialogMessage = null;
    const dialogHandler = async (dialog) => {
        dialogMessage = dialog.message();
        if (!(dialogMessage.includes(target) || dialogMessage.includes(action))) {
            await dialog.dismiss();
            return;
        }
        await dialog.accept();
    };
    page.once('dialog', dialogHandler);
    const buttonId = action === '停止' ? '#stopSelectIns' : '#startSelectIns';
    await clickOne(page.locator(buttonId), action);
    const modalConfirmed = await confirmVisibleModal(page, action);
    await sleep(700);
    page.off('dialog', dialogHandler);
    record(`${action}-submitted`, { dialog: Boolean(dialogMessage), modal: modalConfirmed });
}

async function refresh(page) {
    await clickOne(page.locator('#ins').getByRole('button', { name: '刷新', exact: true }), 'instance refresh');
    await sleep(800);
}

async function waitForState(page, accepted, phase, intervalMs, maxMs) {
    const started = Date.now();
    while (Date.now() - started <= maxMs) {
        await refresh(page);
        const current = await targetState(page);
        record(`${phase}-status`, current);
        if (accepted.has(current.state.toLowerCase())) return current;
        if (/fail|error|异常/i.test(current.state)) throw new Error(`${phase} failed with state ${current.state}`);
        await sleep(intervalMs);
    }
    throw new Error(`${phase} did not reach ${[...accepted].join('/')} within ${Math.round(maxMs / 60000)} minutes`);
}

async function main() {
    const browser = await chromium.launch({ channel: 'chrome', headless: !headed });
    const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
    const page = await context.newPage();
    try {
        await login(page);
        const initial = await targetState(page);
        record('preflight', initial);
        const downStates = new Set(['down', 'stopped']);
        if (startIfDown && !downStates.has(initial.state.toLowerCase())) {
            record('no-action-not-down', initial);
            audit.completedAt = new Date().toISOString();
            audit.result = 'no-action';
            audit.final = initial;
            return;
        }
        if (!startIfDown && !downStates.has(initial.state.toLowerCase())) {
            await clickAction(page, '停止');
            await waitForState(page, downStates, 'stop', 10_000, 5 * 60_000);
        } else if (!startIfDown) record('stop-skipped-already-down', initial);

        await clickAction(page, '启动');
        const running = await waitForState(page, new Set(['running']), 'start', 120_000, 20 * 60_000);
        await sleep(10_000);
        await refresh(page);
        const stable = await targetState(page);
        record('stable-verification', stable);
        if (stable.state.toLowerCase() !== 'running') throw new Error(`Stable verification state is ${stable.state}`);
        audit.completedAt = new Date().toISOString();
        audit.result = 'completed';
        audit.final = running;
    } catch (error) {
        audit.completedAt = new Date().toISOString();
        audit.result = 'failed';
        audit.error = error.message;
        throw error;
    } finally {
        await writeFile(output, `${JSON.stringify(audit, null, 2)}\n`, { mode: 0o600 });
        await context.close();
        await browser.close();
    }
}

main().catch((error) => {
    console.error(JSON.stringify({ event: 'failed', target, error: error.message, audit: output }));
    process.exitCode = 1;
});
