#!/usr/bin/env node

import { createRequire } from 'node:module';
import { homedir } from 'node:os';
import { join, resolve } from 'node:path';
import { readFile } from 'node:fs/promises';
import { chmodSync, renameSync, writeFileSync } from 'node:fs';

const require = createRequire(join(homedir(), '.codex', 'skill-runtimes', 'nmc-restart-environment', 'package.json'));
const { chromium } = require('playwright');

const arg = (name) => {
    const index = process.argv.indexOf(name);
    return index >= 0 ? process.argv[index + 1] : null;
};
const planPath = resolve(arg('--plan'));
const outputPath = resolve(arg('--output') || '/tmp/nmc-restart-environment-audit.json');
if (arg('--confirmed-scope') !== 'whole-environment') throw new Error('Whole-environment confirmation token is missing');
const username = process.env.NMC_USERNAME?.trim();
const password = process.env.NMC_PASSWORD?.trim();
const nmcUrl = process.env.NMC_URL?.trim() || 'http://192.168.116.150:9999/nmc/rest/login';
if (!username || !password) throw new Error('NMC credentials are missing');

const inventory = JSON.parse(await readFile(planPath, 'utf8'));
if (!inventory.readOnly || !inventory.sections?.['实例']?.complete) throw new Error('Inventory plan is incomplete or not read-only');
const instanceRows = inventory.sections['实例'].rows;
const managementRows = inventory.sections['管理中间件'].rows;
const dedicatedRows = inventory.sections['专属服务器'].rows;
const instances = instanceRows.filter((row) => row[6] === 'running').map((row) => row[1]);
const management = managementRows.filter((row) => row[4] === 'running').map((row) => row[1]);
const pkLockRows = dedicatedRows.filter((row) => row[1] === 'PKLockServer' && row[5] === 'running');
if (!instances.length || new Set(instances).size !== instances.length) throw new Error(`Expected a non-empty unique instance plan; found ${instances.length}`);
if (JSON.stringify([...management].sort()) !== JSON.stringify(['master', 'master_bak'])) throw new Error('Management middleware plan does not match master/master_bak');
if (pkLockRows.length !== 1) throw new Error('Expected exactly one running PKLockServer');
if (dedicatedRows.some((row) => row[1] === 'SearchServer') === false) throw new Error('SearchServer exclusion cannot be reconciled');

const audit = {
    schemaVersion: 1,
    scope: 'whole-environment',
    planFinishedAt: inventory.finishedAt,
    startedAt: new Date().toISOString(),
    targets: { instances, management, dedicated: ['PKLockServer'], excluded: ['SearchServer'] },
    events: [],
};
const persistAudit = () => {
    const temporaryPath = `${outputPath}.tmp`;
    writeFileSync(temporaryPath, `${JSON.stringify(audit, null, 2)}\n`, { mode: 0o600 });
    chmodSync(temporaryPath, 0o600);
    renameSync(temporaryPath, outputPath);
};
const record = (event, details = {}) => {
    const item = { at: new Date().toISOString(), event, ...details };
    audit.events.push(item);
    audit.updatedAt = item.at;
    persistAudit();
    console.log(JSON.stringify({ event, ...details }));
};
const sleep = (ms) => new Promise((resolvePromise) => setTimeout(resolvePromise, ms));
const clean = (text) => (text || '').trim().replace(/\s+/g, ' ');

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
    await sleep(800);
}

const groupConfig = {
    instances: { tab: '#ins', tabLink: 'a[href="#ins"]', table: '#ins table tbody tr', start: '#startSelectIns', stop: '#stopSelectIns', nameIndex: 1, stateIndex: 6 },
    management: { tab: '#master', tabLink: 'a[href="#master"]', table: '#master table tbody tr', start: '#startSelectMaster', stop: '#stopSelectMaster', nameIndex: 1, stateIndex: 4 },
    dedicated: { tab: '#middleware', tabLink: 'a[href="#middleware"]', table: '#middleware table tbody tr', start: '#startSelectMw', stop: '#stopSelectMw', nameIndex: 1, stateIndex: 5 },
};

async function openGroup(page, group) {
    const config = groupConfig[group];
    await clickOne(page.locator(config.tabLink), `${group} tab`);
    await sleep(700);
}

async function pageNumbers(page, group) {
    const tab = groupConfig[group].tab;
    const texts = await page.locator(`${tab} .pagination a.page-link:visible`).allTextContents();
    const numbers = [...new Set(texts.map((text) => Number(text.trim())).filter((value) => Number.isInteger(value) && value > 0))];
    return numbers.length ? numbers.sort((a, b) => a - b) : [1];
}

async function goPage(page, group, number) {
    const pages = await pageNumbers(page, group);
    if (pages.length === 1) return;
    await clickOne(page.locator(`${groupConfig[group].tab} .pagination a.page-link`).filter({ hasText: new RegExp(`^\\s*${number}\\s*$`) }), `${group} page ${number}`);
    await sleep(450);
}

async function visibleRows(page, group) {
    const config = groupConfig[group];
    const result = [];
    for (const row of await visible(page.locator(config.table))) {
        const cells = (await row.locator('td').allTextContents()).map(clean);
        if (cells.length > config.stateIndex) result.push({ row, cells, name: cells[config.nameIndex], state: cells[config.stateIndex] });
    }
    return result;
}

async function snapshotGroup(page, group, targets) {
    await openGroup(page, group);
    const found = new Map();
    for (const number of await pageNumbers(page, group)) {
        await goPage(page, group, number);
        for (const item of await visibleRows(page, group)) {
            if (targets.includes(item.name)) {
                if (found.has(item.name)) throw new Error(`${group}: duplicate target ${item.name}`);
                found.set(item.name, item.state);
            }
        }
    }
    const missing = targets.filter((name) => !found.has(name));
    if (missing.length) throw new Error(`${group}: missing targets ${missing.join(', ')}`);
    return Object.fromEntries(found);
}

async function submitPageAction(page, group, targets, action) {
    const config = groupConfig[group];
    const rows = await visibleRows(page, group);
    const selectedNames = [];
    await page.locator(`${config.tab} tbody input[type="checkbox"]:checked`).evaluateAll((nodes) => nodes.forEach((node) => node.click()));
    for (const item of rows) {
        if (!targets.includes(item.name)) continue;
        const checkbox = item.row.locator('input[type="checkbox"]');
        if (await checkbox.count() !== 1) throw new Error(`${group}/${item.name}: checkbox is ambiguous`);
        await checkbox.click();
        if (!(await checkbox.isChecked())) throw new Error(`${group}/${item.name}: checkbox did not select`);
        selectedNames.push(item.name);
    }
    if (!selectedNames.length) return [];
    const checked = await page.locator(`${config.tab} tbody input[type="checkbox"]:checked`).count();
    if (checked !== selectedNames.length) throw new Error(`${group}: selected count mismatch ${checked}/${selectedNames.length}`);
    record(`${group}-${action}-selection-verified`, { count: checked, names: selectedNames });
    await clickOne(page.locator(action === 'stop' ? config.stop : config.start), `${group} ${action}`);
    await sleep(1000);
    record(`${group}-${action}-submitted`, { count: checked, names: selectedNames });
    return selectedNames;
}

async function submitGroupAction(page, group, targets, action) {
    await openGroup(page, group);
    const submitted = [];
    for (const number of await pageNumbers(page, group)) {
        await goPage(page, group, number);
        const names = await submitPageAction(page, group, targets, action);
        submitted.push(...names);
        if (names.length) await sleep(1500);
    }
    const unique = [...new Set(submitted)];
    if (unique.length !== targets.length) {
        const missing = targets.filter((name) => !unique.includes(name));
        throw new Error(`${group} ${action}: not submitted for ${missing.join(', ')}`);
    }
}

async function refreshGroup(page, group) {
    const tab = groupConfig[group].tab;
    await clickOne(page.locator(tab).getByRole('button', { name: '刷新', exact: true }), `${group} refresh`);
    await sleep(1000);
}

async function waitGroup(page, group, targets, accepted, phase, intervalMs, maxMs) {
    const started = Date.now();
    let lastProgressAt = started;
    let previousSignature = null;
    while (true) {
        await openGroup(page, group);
        await refreshGroup(page, group);
        const states = await snapshotGroup(page, group, targets);
        const counts = Object.values(states).reduce((acc, state) => ({ ...acc, [state]: (acc[state] || 0) + 1 }), {});
        const signature = JSON.stringify(counts);
        if (signature !== previousSignature) {
            previousSignature = signature;
            lastProgressAt = Date.now();
        }
        record(`${group}-${phase}-status`, {
            counts,
            elapsedSeconds: Math.round((Date.now() - started) / 1000),
            noProgressSeconds: Math.round((Date.now() - lastProgressAt) / 1000),
        });
        if (Object.values(states).every((state) => accepted.has(state.toLowerCase()))) return states;
        if (Object.values(states).some((state) => /fail|error|异常/i.test(state))) throw new Error(`${group} ${phase}: explicit failure state`);
        if (Date.now() - lastProgressAt > maxMs) {
            throw new Error(`${group} ${phase}: no state-count progress for ${Math.round(maxMs / 60000)} minutes`);
        }
        await sleep(intervalMs);
    }
}

async function stableRunning(page, group, targets) {
    await sleep(10_000);
    await openGroup(page, group);
    await refreshGroup(page, group);
    const states = await snapshotGroup(page, group, targets);
    const counts = Object.values(states).reduce((acc, state) => ({ ...acc, [state]: (acc[state] || 0) + 1 }), {});
    record(`${group}-stable-verification`, { counts });
    if (!Object.values(states).every((state) => state.toLowerCase() === 'running')) throw new Error(`${group}: stable verification failed`);
}

async function main() {
    const browser = await chromium.launch({ channel: 'chrome', headless: false });
    const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
    const page = await context.newPage();
    try {
        await login(page);
        const preInstances = await snapshotGroup(page, 'instances', instances);
        const preManagement = await snapshotGroup(page, 'management', management);
        const preDedicated = await snapshotGroup(page, 'dedicated', ['PKLockServer']);
        if (!Object.values(preInstances).every((state) => state === 'running')) throw new Error('Instance state drifted since approved inventory');
        if (!Object.values(preManagement).every((state) => state === 'running')) throw new Error('Management state drifted since approved inventory');
        if (preDedicated.PKLockServer !== 'running') throw new Error('PKLockServer state drifted since approved inventory');
        record('preflight-reconciled', { instances: instances.length, management: management.length, dedicated: 1, excluded: ['SearchServer'] });

        await submitGroupAction(page, 'instances', instances, 'stop');
        await waitGroup(page, 'instances', instances, new Set(['down', 'stopped']), 'stop', 10_000, 10 * 60_000);
        await submitGroupAction(page, 'management', management, 'stop');
        await waitGroup(page, 'management', management, new Set(['down', 'stopped']), 'stop', 10_000, 5 * 60_000);
        await submitGroupAction(page, 'dedicated', ['PKLockServer'], 'stop');
        await waitGroup(page, 'dedicated', ['PKLockServer'], new Set(['down', 'stopped']), 'stop', 10_000, 5 * 60_000);

        await submitGroupAction(page, 'dedicated', ['PKLockServer'], 'start');
        await waitGroup(page, 'dedicated', ['PKLockServer'], new Set(['running']), 'start', 120_000, 20 * 60_000);
        await stableRunning(page, 'dedicated', ['PKLockServer']);
        await submitGroupAction(page, 'management', management, 'start');
        await waitGroup(page, 'management', management, new Set(['running']), 'start', 120_000, 20 * 60_000);
        await stableRunning(page, 'management', management);
        await submitGroupAction(page, 'instances', instances, 'start');
        await waitGroup(page, 'instances', instances, new Set(['running']), 'start', 120_000, 12 * 60_000);
        await stableRunning(page, 'instances', instances);

        const excludedState = await snapshotGroup(page, 'dedicated', ['SearchServer']);
        audit.completedAt = new Date().toISOString();
        audit.result = 'completed';
        audit.final = { instances: { running: instances.length }, management: { running: management.length }, PKLockServer: 'running', SearchServer: excludedState.SearchServer };
        persistAudit();
    } catch (error) {
        audit.completedAt = new Date().toISOString();
        audit.result = 'failed';
        audit.error = error.message;
        persistAudit();
        throw error;
    } finally {
        persistAudit();
        await context.close();
        await browser.close();
    }
}

for (const signal of ['SIGINT', 'SIGTERM', 'SIGHUP']) {
    process.on(signal, () => {
        audit.completedAt = new Date().toISOString();
        audit.result = 'interrupted';
        audit.error = `Received ${signal}`;
        persistAudit();
        process.exit(128);
    });
}

main().catch((error) => {
    console.error(JSON.stringify({ event: 'failed', error: error.message, audit: outputPath }));
    process.exitCode = 1;
});
