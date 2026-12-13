#!/usr/bin/env node

import { readFile } from 'node:fs/promises';
import { resolve } from 'node:path';

const path = resolve(process.argv[2] || '/tmp/nmc-restart-environment-audit.json');
const audit = JSON.parse(await readFile(path, 'utf8'));
const latest = audit.events?.at(-1) || null;
console.log(JSON.stringify({
    scope: audit.scope,
    result: audit.result || 'running',
    startedAt: audit.startedAt,
    updatedAt: audit.updatedAt,
    completedAt: audit.completedAt || null,
    latest,
    final: audit.final || null,
    error: audit.error || null,
}, null, 2));
