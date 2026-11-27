'use strict';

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

module.exports = { isMetaPromptHandoff };
