// 每周板块：隐藏空数据、使用安全 DOM，且只接受 HTTP(S) 链接。
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');

const html = fs.readFileSync(path.join(__dirname, '..', 'demo', 'index.html'), 'utf8');
const source = html.match(/\(function renderWeekly\(\) \{[\s\S]*?\n\}\)\(\);/);
assert(source, '找不到 renderWeekly');
assert(!source[0].includes('innerHTML'), '周报不得拼接不可信 HTML');
assert(html.includes('<script src="/weekly/data.js?v=1"></script>'), '首页必须加载周报数据');

class Node {
  constructor(tag) {
    this.tagName = tag;
    this.children = [];
    this.dataset = {};
    this.style = {};
    this.textContent = '';
    this.hidden = true;
  }
  append(...nodes) { this.children.push(...nodes); }
  set text(value) { this.textContent = String(value); }
}

function render(weekly) {
  const nodes = { weekly: new Node('section'), 'weekly-list': new Node('ul') };
  const galleries = [];
  const context = {
    window: { WEEKLY_DATA: weekly },
    URL,
    Number,
    Object,
    Array,
    String,
    Math,
    RegExp,
    document: { createTextNode: (text) => ({ textContent: String(text) }) },
    byId: (id) => nodes[id],
    element: (tag, className = '', text = '') => {
      const node = new Node(tag);
      node.className = className;
      node.textContent = text;
      return node;
    },
    briefObject: (value) => value && typeof value === 'object' && !Array.isArray(value) ? value : null,
    briefText: (value) => typeof value === 'string' ? value : '',
    stateNames: { dispute: '真分歧', consensus: '已共识', verify: '待验证' },
    safeSourceLink(value) {
      try {
        const address = new URL(value);
        return /^https?:$/.test(address.protocol) && !address.username && !address.password && !address.port ? address : null;
      } catch { return null; }
    },
    bindGallery: (list, name) => galleries.push({ list, name }),
  };
  vm.createContext(context);
  vm.runInContext(source[0], context);
  return { nodes, galleries };
}

const empty = render(null);
assert.strictEqual(empty.nodes.weekly.hidden, true);
assert.strictEqual(empty.nodes['weekly-list'].children.length, 0);

const result = render({
  days_count: 2,
  type_counts: { dispute: 2, consensus: 1, verify: 3 },
  top_disputes: [
    { date: '2026-12-04', title: '<img src=x onerror=alert(1)>', url: 'https://www.zhihu.com/question/42' },
    { date: '2026-12-03', title: '不安全链接回退归档', url: 'javascript:alert(1)' },
  ],
});
assert.strictEqual(result.nodes.weekly.hidden, false);
assert.strictEqual(result.nodes['weekly-list'].children.length, 3);
assert.strictEqual(result.galleries[0].name, '每周回顾');
const first = result.nodes['weekly-list'].children[1].children[0];
assert.strictEqual(first.href, 'https://www.zhihu.com/question/42');
assert.strictEqual(first.target, '_blank');
assert.strictEqual(first.rel, 'noopener noreferrer');
assert.strictEqual(first.children[0].textContent, '<img src=x onerror=alert(1)>');
const second = result.nodes['weekly-list'].children[2].children[0];
assert.strictEqual(second.href, '/archive/2026-12-03/');
assert.notStrictEqual(second.target, '_blank');
console.log('PASS 周报空态隐藏、安全 DOM、三态统计与链接白名单');
