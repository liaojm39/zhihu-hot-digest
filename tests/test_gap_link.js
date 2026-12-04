// 证据缺口：保留原始待核实语义，高亮使用安全 DOM；站内候选筛选由 test_gap_link.py 覆盖。
// 运行：node tests/test_gap_link.js
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');

const html = fs.readFileSync(path.join(__dirname, '..', 'demo', 'index.html'), 'utf8');
function extract(name) {
  const m = html.match(new RegExp('function ' + name + '\\([^)]*\\) \\{[\\s\\S]*?\\n\\}'));
  assert(m, '找不到 ' + name);
  return m[0];
}
function Node(tag) {
  this.tagName = tag;
  this.children = [];
  this.className = '';
  this.textContent = '';
  this.append = (...nodes) => this.children.push(...nodes);
  this.replaceChildren = (...nodes) => { this.children = nodes; };
}
const context = { document: {
  createElement: tag => new Node(tag),
  createDocumentFragment: () => new Node('#fragment'),
} };
vm.createContext(context);
vm.runInContext(extract('element') + '\n' + extract('highlightedText') + '\nthis.highlight = highlightedText;', context);

const gap = '需要核对 <img src=x onerror=alert(1)> 对应的正式文件，目前尚未取得原文。';
const node = context.highlight(new Node('p'), gap, ['正式文件']);
const allText = value => typeof value === 'string' ? value : (value.textContent || '') + value.children.map(allText).join('');
assert.strictEqual(allText(node), gap, '高亮不得改写证据缺口文本');
const hasHighlight = value => typeof value !== 'string' && (value.tagName === 'mark' && value.textContent === '正式文件' || value.children.some(hasHighlight));
assert(hasHighlight(node));
assert(!html.includes('innerHTML'), '缺口与引证不得使用 innerHTML 拼接');
assert(html.includes("section('还缺什么证据', highlightedText(element('p'), story.gap, highlights.gap), 'evidence-gap')"),
  '深读文章必须保留证据缺口板块');
assert(html.includes("['.evidence-gap', '证据缺口'"), '阅读进度必须能定位证据缺口');
assert(!html.includes('renderGapLink'), '不得回退到已移除的旧缺口链接卡片');
assert(!html.includes('已补上这块拼图'), '不得把候选材料自动宣称为已补齐证据');
assert(!html.includes('gap-ask'), '追问按钮已撤掉');

console.log('PASS 证据缺口原文与安全高亮保留，不自动宣称候选材料已补齐');
