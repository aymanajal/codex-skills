#!/usr/bin/env node

import { createRequire } from 'node:module';
import { homedir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { mkdir, writeFile } from 'node:fs/promises';

const runtimePackage = join(
    homedir(),
    '.codex',
    'skill-runtimes',
    'nmc-restart-environment',
    'package.json',
);
const require = createRequire(runtimePackage);
const { chromium } = require('playwright');

const DEFAULT_NMC_URL = 'http://192.168.116.150:9999/nmc/rest/login';
const DEFAULT_OUTPUT = resolve('/tmp/nmc-inventory.json');

function parseArgs(argv) {
    const result = { headed: true, output: DEFAULT_OUTPUT, discovery: false };
    for (let index = 0; index < argv.length; index += 1) {
        const value = argv[index];
        if (value === '--headed') result.headed = true;
        else if (value === '--headless') result.headed = false;
        else if (value === '--discovery') result.discovery = true;
        else if (value === '--output') result.output = resolve(argv[++index]);
        else throw new Error(`Unknown argument: ${value}`);
    }
    return result;
}

function requiredEnvironment(name) {
    const value = process.env[name]?.trim();
    if (!value) throw new Error(`Required environment variable ${name} is missing`);
    return value;
}

async function visibleMatches(locator) {
    const matches = [];
    for (const candidate of await locator.all()) {
        if (await candidate.isVisible()) matches.push(candidate);
    }
    return matches;
}

async function clickUniqueVisible(locator, description) {
    const matches = await visibleMatches(locator);
    if (matches.length !== 1) {
        throw new Error(`${description} must resolve to exactly one visible element; found ${matches.length}`);
    }
    await matches[0].click();
}

async function loginIfRequired(page, username, password) {
    const passwordInput = page.locator('input[type="password"]:visible');
    if (await passwordInput.count() === 0) return false;
    if (await passwordInput.count() !== 1) {
        throw new Error('Password input is ambiguous');
    }

    const usernameCandidates = page.locator(
        'input[type="text"]:visible, input:not([type]):visible',
    );
    if (await usernameCandidates.count() !== 1) {
        throw new Error(
            `Username input must resolve to exactly one element; found ${await usernameCandidates.count()}`,
        );
    }

    await usernameCandidates.fill(username);
    await passwordInput.fill(password);
    const loginButton = page.getByRole('button', { name: '登录', exact: true });
    await clickUniqueVisible(loginButton, 'Login button');
    await page.waitForLoadState('networkidle', { timeout: 30_000 }).catch(() => {});
    await page.waitForTimeout(1_000);
    return true;
}

async function visibleControls(page) {
    return page.locator('button:visible, a:visible, [role="tab"]:visible').evaluateAll(
        (nodes) => nodes.map((node) => ({
            tag: node.tagName.toLowerCase(),
            id: node.id || null,
            className: typeof node.className === 'string' ? node.className : null,
            href: node.getAttribute('href'),
            role: node.getAttribute('role'),
            text: (node.innerText || node.textContent || '').trim().replace(/\s+/g, ' '),
            title: node.getAttribute('title'),
        })).filter((item) => item.text || item.title),
    );
}

async function pageSnapshot(page) {
    return {
        url: page.url(),
        title: await page.title(),
        controls: await visibleControls(page),
        selects: await page.locator('select:visible').evaluateAll((nodes) => nodes.map((node) => ({
            id: node.id || null,
            className: node.className || null,
            value: node.value,
            options: [...node.options].map((option) => ({
                text: option.textContent.trim(),
                value: option.value,
            })),
        }))),
        pagination: await page.locator(
            '.pagination:visible, [class*="pagination"]:visible, [class*="paginate"]:visible',
        ).evaluateAll((nodes) => nodes.map((node) => ({
            tag: node.tagName.toLowerCase(),
            id: node.id || null,
            className: node.className || null,
            text: (node.innerText || node.textContent || '').trim().replace(/\s+/g, ' '),
        }))),
        tables: await tableSnapshot(page),
    };
}

async function discoverSections(page) {
    const snapshots = {};
    for (const label of ['实例', '管理中间件', '专属服务器']) {
        await clickUniqueVisible(page.getByText(label, { exact: true }), `${label} navigation`);
        await page.waitForLoadState('networkidle', { timeout: 15_000 }).catch(() => {});
        await page.waitForTimeout(750);
        snapshots[label] = await pageSnapshot(page);
    }
    return snapshots;
}

async function currentTableData(page) {
    const table = page.locator('table:visible');
    const tables = await tableSnapshot(page);
    if (await table.count() !== 1 || tables.length !== 1 || tables[0].length === 0) {
        throw new Error(`Expected exactly one non-empty visible table; found ${tables.length}`);
    }
    const [header, ...rows] = tables[0];
    return {
        header,
        rows: rows.filter((row) => !(row.length === 1 && row[0] === '暂无数据')),
    };
}

async function collectPaginatedTable(page, label) {
    const info = (await page.locator('.pagination-info:visible').allTextContents())[0] || '';
    const totalMatch = info.match(/总共\s*(\d+)\s*条/);
    const expectedTotal = totalMatch ? Number(totalMatch[1]) : null;
    const numericLinks = await page.locator('.pagination a.page-link:visible').allTextContents();
    const pageNumbers = [...new Set(numericLinks
        .map((text) => Number(text.trim()))
        .filter((value) => Number.isInteger(value) && value > 0))];
    const pages = pageNumbers.length ? pageNumbers : [1];
    const allRows = [];
    let header = null;

    for (const pageNumber of pages) {
        const link = page.locator('.pagination a.page-link:visible', { hasText: String(pageNumber) });
        const exactLinks = await visibleMatches(link.filter({ hasText: new RegExp(`^\\s*${pageNumber}\\s*$`) }));
        if (exactLinks.length === 1) {
            await exactLinks[0].click();
            await page.waitForTimeout(500);
        } else if (pages.length > 1) {
            throw new Error(`${label} page ${pageNumber} link is ambiguous; found ${exactLinks.length}`);
        }
        const data = await currentTableData(page);
        header ||= data.header;
        if (JSON.stringify(header) !== JSON.stringify(data.header)) {
            throw new Error(`${label} table header changed while paginating`);
        }
        allRows.push(...data.rows);
    }

    if (expectedTotal !== null && allRows.length !== expectedTotal) {
        throw new Error(`${label} inventory incomplete: expected ${expectedTotal}, collected ${allRows.length}`);
    }
    return { header, rows: allRows, expectedTotal, collectedTotal: allRows.length, complete: true };
}

async function inventorySections(page) {
    const result = {};
    for (const label of ['实例', '管理中间件', '专属服务器']) {
        await clickUniqueVisible(page.getByText(label, { exact: true }), `${label} navigation`);
        await page.waitForTimeout(750);
        result[label] = await collectPaginatedTable(page, label);
    }
    return result;
}

async function tableSnapshot(page) {
    return page.locator('table:visible').evaluateAll((tables) => tables.map((table) => {
        const rows = [...table.querySelectorAll('tr')];
        return rows.map((row) => [...row.querySelectorAll('th,td')].map(
            (cell) => (cell.innerText || cell.textContent || '').trim().replace(/\s+/g, ' '),
        ));
    }));
}

async function elementMetadata(locator) {
    return locator.evaluate((node) => ({
        tag: node.tagName.toLowerCase(),
        id: node.id || null,
        className: typeof node.className === 'string' ? node.className : null,
        href: node.getAttribute('href'),
        role: node.getAttribute('role'),
        text: (node.innerText || node.textContent || '').trim().replace(/\s+/g, ' '),
        parentTag: node.parentElement?.tagName.toLowerCase() || null,
        parentClassName: typeof node.parentElement?.className === 'string'
            ? node.parentElement.className
            : null,
    }));
}

async function main() {
    const args = parseArgs(process.argv.slice(2));
    const username = requiredEnvironment('NMC_USERNAME');
    const password = requiredEnvironment('NMC_PASSWORD');
    const nmcUrl = process.env.NMC_URL?.trim() || DEFAULT_NMC_URL;

    const browser = await chromium.launch({
        channel: 'chrome',
        headless: !args.headed,
    });
    const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
    const page = await context.newPage();
    const startedAt = new Date().toISOString();

    try {
        await page.goto(nmcUrl, { waitUntil: 'domcontentloaded', timeout: 30_000 });
        const loggedIn = await loginIfRequired(page, username, password);
        const bodyText = await page.locator('body').innerText();
        if (!/NMC/i.test(bodyText)) throw new Error('Visible NMC branding was not found');

        const nPartLinks = await visibleMatches(page.getByText('nPart', { exact: true }));
        const nPartCandidates = await Promise.all(nPartLinks.map(elementMetadata));
        const nPartMenu = page.locator('a#appDetail[href="javascript:nPart();"]');
        await clickUniqueVisible(nPartMenu, 'nPart menu');
        await page.waitForTimeout(1_000);

        const sections = args.discovery
            ? await discoverSections(page)
            : await inventorySections(page);
        const result = {
            schemaVersion: 1,
            mode: args.discovery ? 'discovery' : 'inventory',
            readOnly: true,
            startedAt,
            finishedAt: new Date().toISOString(),
            url: page.url(),
            title: await page.title(),
            loggedIn,
            sections,
            ...(args.discovery ? {
                nPartCandidates,
                controls: await visibleControls(page),
                tables: await tableSnapshot(page),
            } : {}),
        };

        await mkdir(dirname(args.output), { recursive: true });
        await writeFile(args.output, `${JSON.stringify(result, null, 2)}\n`, { mode: 0o600 });
        console.log(JSON.stringify({
            ok: true,
            readOnly: true,
            output: args.output,
            url: result.url,
            sectionCount: Object.keys(result.sections).length,
        }));
    } finally {
        await context.close();
        await browser.close();
    }
}

main().catch((error) => {
    console.error(JSON.stringify({ ok: false, readOnly: true, error: error.message }));
    process.exitCode = 1;
});
