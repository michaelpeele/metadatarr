'use strict';

// Local copy of the Looparr handoff validators (isMetaPromptHandoff +
// checkHandoffPaths) so scripts/validate-handoff.js reproduces engine
// rejects locally. Keep in sync with looparr/src/engine.js.
const fs = require('node:fs');
const path = require('node:path');

const META_HANDOFF_PATTERNS = [
  { reason: 'do not implement code yet', pattern: /\bdo\s+not\s+implement\s+code\s+yet\b/i },
  { reason: 'do not implement code', pattern: /\bdo\s+not\s+implement\s+(?:any\s+)?code\b/i },
  { reason: 'do not implement', pattern: /\bdo\s+not\s+implement\b/i },
  { reason: 'stop before coding', pattern: /\bstop\s+before\s+coding\b/i },
  { reason: 'produce the prompt only', pattern: /\bproduce\s+(?:the\s+)?prompt\s+only\b/i },
  { reason: 'write only prompt', pattern: /\bwrite\s+only\s+(?:a|the)\s+(?:implementation\s+)?prompt\b/i },
  { reason: 'write a detailed implementation prompt', pattern: /\b(?:write|produce|create|generate)\s+(?:a\s+)?detailed\s+implementation\s+prompt\b/i },
  { reason: 'implementation prompt for next agent', pattern: /\b(?:write|produce|create|generate)\s+(?:a\s+)?(?:detailed\s+)?implementation\s+prompt\s+for\s+the\s+next\s+(?:fresh\s+)?(?:ai\s+)?agent\b/i }
];

function isMetaPromptHandoff(text) {
  const content = String(text ?? '');
  for (const entry of META_HANDOFF_PATTERNS) {
    if (entry.pattern.test(content)) return { poisoned: true, reason: entry.reason };
  }
  return { poisoned: false };
}

// Sync of looparr/src/engine.js findMissingHandoffPaths/checkHandoffPaths:
// absolute outside-tree paths, negated absent mentions, and bare basenames
// covered by an existing longer path in the same text are exempt.
const HANDOFF_PATH_TOKEN = /\.?(?:[A-Za-z0-9_-]+\/)+[A-Za-z0-9_-]+\.[A-Za-z0-9]+|[A-Za-z0-9_-]+\.(?:js|ts|tsx|jsx|css|scss|html|json|py|md|toml|yml|yaml|sh)(?![A-Za-z0-9])/g;
const HANDOFF_NEGATION_BEFORE = /\b(?:has no|have no|does not have|do not have|there is no|is no|no|not|never|without|missing|absent|nonexistent)\b[`'")\s]*$/i;
const HANDOFF_NEGATION_AFTER = /^[\s`'")]*(?:does not exist|do not exist|not exist|is missing|is absent|is nonexistent)\b/i;

function findMissingHandoffPaths(text, projectPath) {
  const content = String(text ?? '');
  const root = path.resolve(projectPath || '.');
  const matches = [...content.matchAll(HANDOFF_PATH_TOKEN)];
  const existingPathTokens = new Set();
  for (const match of matches) {
    const token = match[0];
    if (token.includes('/') && fs.existsSync(path.resolve(root, token))) existingPathTokens.add(token);
  }
  const missing = [];
  for (const match of matches) {
    const token = match[0];
    if (token.startsWith('.looparr/')) continue;
    if (match.index > 0 && content[match.index - 1] === '/') continue;
    const before = content.slice(Math.max(0, match.index - 48), match.index);
    if (/\bcreate\s+(?:the\s+)?(?:new\s+)?(?:file\s+)?$/i.test(before.slice(-12))) continue;
    if (HANDOFF_NEGATION_BEFORE.test(before)) continue;
    const after = content.slice(match.index + token.length, match.index + token.length + 32);
    if (HANDOFF_NEGATION_AFTER.test(after)) continue;
    if (!token.includes('/') && [...existingPathTokens].some((longer) => longer.endsWith(`/${token}`))) continue;
    const resolved = path.resolve(root, token);
    if (resolved !== root && !resolved.startsWith(root + path.sep)) continue;
    if (!fs.existsSync(resolved) && !missing.includes(token)) missing.push(token);
  }
  return missing;
}

function checkHandoffPaths(text, projectPath) {
  const missing = findMissingHandoffPaths(text, projectPath);
  if (missing.length) {
    return { poisoned: true, reason: `names missing file(s): ${missing.join(', ')} (name only files that exist here, or write "create <path>" for new files)` };
  }
  return { poisoned: false };
}

module.exports = { isMetaPromptHandoff, findMissingHandoffPaths, checkHandoffPaths };
