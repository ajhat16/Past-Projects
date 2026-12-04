// Extra widgets for ccstatusline custom-command entries.
// Usage: node sl-extra.js ctx|limits
// Reads the Claude Code status line JSON on stdin and prints one ANSI-colored segment.
'use strict';
const fs = require('fs');

const CTX_RED_TOKENS = 200000;
const BAR_WIDTH = 16;
const ORANGE_AT = 50;
const RED_AT = 80;

const ESC = '\x1b[';
const RESET = ESC + '0m';
const DIM = ESC + '90m';
const CTX_NORMAL = ESC + '1;97m';
const CTX_ALERT = ESC + '1;91m';
const YELLOW = ESC + '93m';
const ORANGE = ESC + '38;5;208m';
const RED = ESC + '91m';

function paint(color, text) {
  return color + text + RESET;
}

function fmtTokens(n) {
  if (n >= 999500) return (n / 1e6).toFixed(1).replace(/\.0$/, '') + 'M';
  if (n >= 1000) return Math.round(n / 1000) + 'k';
  return String(Math.round(n));
}

function contextTokens(cw) {
  const u = cw.current_usage;
  if (typeof u === 'number') return u;
  if (u && typeof u === 'object') {
    return (u.input_tokens || 0) + (u.cache_creation_input_tokens || 0) + (u.cache_read_input_tokens || 0);
  }
  const size = Number(cw.context_window_size) || 0;
  if (typeof cw.used_percentage === 'number' && size > 0) return cw.used_percentage / 100 * size;
  return null;
}

function renderCtx(d) {
  const cw = d.context_window || {};
  const size = Number(cw.context_window_size) || 0;
  const tokens = contextTokens(cw);
  if (tokens === null || size <= 0) return '';
  const pct = Math.max(0, Math.min(100, tokens / size * 100));
  const filled = Math.round(pct / 100 * BAR_WIDTH);
  const bar = '\u2588'.repeat(filled) + '\u2591'.repeat(BAR_WIDTH - filled);
  const color = tokens > CTX_RED_TOKENS ? CTX_ALERT : CTX_NORMAL;
  return paint(color, 'Context: [' + bar + '] ' + fmtTokens(tokens) + '/' + fmtTokens(size) + ' (' + Math.round(pct) + '%)');
}

function grade(pct) {
  if (pct >= RED_AT) return RED;
  if (pct >= ORANGE_AT) return ORANGE;
  return YELLOW;
}

function fmtDuration(ms) {
  const totalHours = Math.floor(ms / 3600000);
  const m = Math.floor(ms % 3600000 / 60000);
  const d = Math.floor(totalHours / 24);
  const h = totalHours % 24;
  const parts = [];
  if (d > 0) parts.push(d + 'd');
  if (h > 0) parts.push(h + 'hr');
  if (m > 0) parts.push(m + 'm');
  return parts.length > 0 ? parts.join(' ') : '0m';
}

function renderWindow(label, resetLabel, w, now) {
  if (!w || typeof w.used_percentage !== 'number') return [];
  const resetMs = typeof w.resets_at === 'number' ? w.resets_at * 1000 : NaN;
  const expired = !Number.isNaN(resetMs) && resetMs <= now;
  const pct = expired ? 0 : Math.round(Math.max(0, Math.min(100, w.used_percentage)));
  const parts = [paint(grade(pct), label + ': ' + pct + '%')];
  if (!Number.isNaN(resetMs) && !expired) {
    parts.push(paint(DIM, resetLabel + ': ' + fmtDuration(resetMs - now)));
  }
  return parts;
}

function renderLimits(d) {
  const rl = d.rate_limits || {};
  const now = Date.now();
  const parts = renderWindow('5h', 'Block Rst', rl.five_hour, now)
    .concat(renderWindow('Weekly', 'Weekly Rst', rl.seven_day, now));
  return parts.join(paint(DIM, ' | '));
}

let raw = '';
try {
  raw = fs.readFileSync(0, 'utf8');
} catch (e) {
  raw = '';
}
let data = {};
try {
  data = JSON.parse(raw);
} catch (e) {
  data = {};
}
const mode = process.argv[2];
let out = '';
if (mode === 'ctx') out = renderCtx(data);
else if (mode === 'limits') out = renderLimits(data);
process.stdout.write(out);
