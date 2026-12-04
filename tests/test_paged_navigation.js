// 当前卡片阅读架构的导航静态契约；手机拖动与长按由 test_mobile_interactions.js 覆盖。
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');

const html = fs.readFileSync(path.join(__dirname, '..', 'demo', 'index.html'), 'utf8');

[
  'id="brief"',
  'id="directory"',
  'id="directory-cards"',
  'id="previous"',
  'id="next"',
  'id="detail"',
  'id="close-reading"',
  'id="archive-list"',
  'id="weekly-list"',
  'function openReading(',
  'function openStoryCard(',
  'function bindGallery(',
  'ArrowLeft',
  'ArrowRight',
  "stage.addEventListener('pointerdown'",
  "stage.addEventListener('pointerup'",
  'prefers-reduced-motion',
  "const isDemo = serviceBrief?.source === 'demo'",
  'function safeSourceLink(',
].forEach(marker => assert(html.includes(marker), `缺少当前卡片导航契约：${marker}`));

assert(!html.includes('id="reader-pages"'), '当前卡片架构不应回退到旧分页阅读器');
assert(!html.includes('独立分页测试版'), '正式版本不得保留测试版提示');
assert(!html.includes('>守卫</'), '导航不得继续使用难懂的“守卫”名称');
assert(html.includes('function updateIssueContext()'), '归档上下文修复不得丢失');

const oneCard = html.match(/function oneCard\(direction\) \{[\s\S]*?\n\}/);
assert(oneCard, '找不到单卡切换函数');
const calls = [];
const context = {
  target: 1.4,
  setTarget: value => calls.push(value),
};
vm.createContext(context);
vm.runInContext(oneCard[0] + '\noneCard(1); oneCard(-1);', context);
assert.deepStrictEqual(calls, [2, 0], '下一张与上一张必须基于当前整数位置步进');

console.log('PASS 当前卡片、目录、深读弹窗、归档与周报导航契约');
console.log('PASS 上一张/下一张步进；键盘与手机手势入口保留');
