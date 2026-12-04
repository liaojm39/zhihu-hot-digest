// 平台引证：链接安全、跨平台来源去重、平台筛选与不可信文本的安全 DOM 渲染。
// 运行：node tests/test_crosscheck_panel.js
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
  this.attrs = {};
  this.dataset = {};
  this.hidden = false;
  this.listeners = {};
  this.append = (...nodes) => this.children.push(...nodes);
  this.replaceChildren = (...nodes) => { this.children = nodes; };
  this.setAttribute = (key, value) => { this.attrs[key] = String(value); };
  this.addEventListener = (type, handler) => { this.listeners[type] = handler; };
  this.cloneNode = () => new Node(this.tagName);
}
const document = {
  createElement: tag => new Node(tag),
  createDocumentFragment: () => new Node('#fragment'),
};
const article = new Node('article');
const context = {
  URL,
  document,
  article,
  isDemo: false,
  citationHighlight: null,
  byId: () => ({ content: { cloneNode: () => new Node('svg') } }),
};
vm.createContext(context);
vm.runInContext([
  'element', 'safeSourceLink', 'citationPlatform', 'highlightedText', 'section',
  'readingButton', 'sourceCard', 'platformSources', 'renderPlatformCitations',
].map(extract).join('\n') + '\nthis.sources = platformSources; this.render = renderPlatformCitations;', context);

const zhihu = 'https://www.zhihu.com/question/1/answer/2?utm_source=test#answer';
const duplicate = 'https://www.zhihu.com/question/1/answer/2?utm_medium=email';
const story = {
  title: '原始问题',
  highlights: { title: ['原始'] },
  sides: [{ evidence: [
    { title: '原回答 - 知乎', url: zhihu, excerpt: '知乎摘录' },
    { title: '重复链接', url: duplicate },
    { title: '危险协议', url: 'javascript:alert(1)' },
    { title: '带凭据', url: 'https://user:pass@example.com/a' },
    { title: '非标端口', url: 'https://example.com:8443/a' },
  ] }],
  cross_platform: { evidence: [
    { title: '', url: 'https://weibo.com/1/2', excerpt: '第一句。第二句' },
    { title: '<img src=x onerror=alert(1)>', url: 'https://news.example.com/a', platform: '示例媒体' },
    { title: '空白', url: '   ' },
  ] },
};

const sources = context.sources(story, 'https://www.zhihu.com/question/1');
assert.strictEqual(sources.length, 3, '无效链接应丢弃，规范化后的重复链接只保留一次');
assert.deepStrictEqual(Array.from(sources, source => source.platform), ['知乎', '微博', '示例媒体']);
assert.strictEqual(sources[0].title, '原回答', '知乎标题后缀应移除');
assert.strictEqual(sources[1].title, '第一句', '缺标题时使用摘录首句');
assert.strictEqual(sources[2].title, '<img src=x onerror=alert(1)>', '恶意标题只能作为普通文本保留');
assert.deepStrictEqual(Array.from(context.sources({}, null)), [], '空数据不生成引证');
assert.deepStrictEqual(
  Array.from(context.sources({ title: '只有原问题' }, 'https://www.zhihu.com/question/9'), source => source.platform),
  ['知乎'], '没有知乎引证时补原问题入口');
assert.strictEqual(context.sources({
  title: '已有知乎', sides: [{ evidence: [{ title: '原回答', url: zhihu }] }],
}, 'https://www.zhihu.com/question/9').length, 1, '已有知乎引证时不重复补原问题');

article.children = [];
context.render(story, 'https://www.zhihu.com/question/1');
assert.strictEqual(article.children.length, 1);
const panel = article.children[0];
assert.strictEqual(panel.className, 'platform-citations');
assert.strictEqual(panel.children[0].textContent, '平台引证');
const content = panel.children[1];
const controls = content.children[0];
const list = content.children[1];
const empty = content.children[2];
const status = content.children[3];
assert.deepStrictEqual(Array.from(controls.children, button => button.textContent), ['全部', '知乎', '微博', '示例媒体']);
assert.strictEqual(list.children.length, 3);
assert.strictEqual(status.textContent, '3 条平台引证');
controls.children[2].listeners.click();
assert.deepStrictEqual(Array.from(list.children, row => row.hidden), [true, false, true]);
assert.strictEqual(status.textContent, '1 条平台引证');
assert.strictEqual(empty.hidden, true);
assert.strictEqual(controls.children[2].attrs['aria-pressed'], 'true');
assert.strictEqual(controls.children[1].attrs['aria-pressed'], 'false');
assert(!html.includes('innerHTML'), '不可信数据不得通过 innerHTML 渲染');
assert(html.includes('renderPlatformCitations(story, original)'), '深读文章必须接入平台引证');

console.log('PASS 平台引证链接过滤、规范化去重、平台筛选与安全 DOM 渲染');
