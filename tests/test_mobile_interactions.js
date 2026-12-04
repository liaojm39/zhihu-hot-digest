// 手机卡片手势、倾斜权限与归档链接回归测试。
// 运行：node tests/test_mobile_interactions.js
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');

const html = fs.readFileSync(path.join(__dirname, '..', 'demo', 'index.html'), 'utf8');
const start = html.indexOf('const holdPreviewDelay = 400;');
const end = html.indexOf('\nlet wheelDelta', start);
assert(start >= 0 && end > start, '找不到卡片手势与倾斜控制代码');
const interactionSource = html.slice(start, end);
const hintSource = html.match(/function updateHint\(\) \{[\s\S]*?\n\}/);
assert(hintSource, '找不到 updateHint');

class FakeTarget {
  constructor(current = false) {
    this.current = current;
    this.listeners = new Map();
    this.attributes = new Map();
    this.classList = new Set();
    this.classList.remove = this.classList.delete.bind(this.classList);
    this.clientWidth = 375;
    this.hidden = false;
    this.disabled = false;
    this.textContent = '';
    this.bounds = { left: 80, top: 400, width: 206, height: 247, bottom: 647 };
  }
  addEventListener(type, listener) {
    if (!this.listeners.has(type)) this.listeners.set(type, []);
    this.listeners.get(type).push(listener);
  }
  emit(type, properties = {}) {
    const event = { type, target: this, ...properties };
    return (this.listeners.get(type) || []).map((listener) => listener(event));
  }
  setAttribute(name, value = '') { this.attributes.set(name, String(value)); }
  removeAttribute(name) { this.attributes.delete(name); }
  hasAttribute(name) { return this.attributes.has(name); }
  closest(selector) {
    if (selector === '.card') return this;
    if (selector === '.card[aria-current="true"]') return this.current ? this : null;
    return null;
  }
  setPointerCapture(id) { this.captured = id; }
  getBoundingClientRect() { return this.bounds; }
}

function setup(options = {}) {
  const stage = new FakeTarget();
  const document = new FakeTarget();
  const window = new FakeTarget();
  const cards = [new FakeTarget(), new FakeTarget(), new FakeTarget(true), new FakeTarget()];
  const tiltControl = new FakeTarget();
  const tiltFeedback = new FakeTarget();
  const detail = new FakeTarget();
  detail.open = false;
  const coarsePointer = { matches: options.coarse ?? true };
  const finePointer = { matches: options.fine ?? false };
  const reducedMotion = { matches: options.reduced ?? false };
  const timers = new Map();
  const opens = [];
  const targets = [];
  const tilts = [];
  const orientationTilts = [];
  let timerId = 0;
  let resetCount = 0;
  const permission = options.permission;
  function DeviceOrientationEvent() {}
  if (permission) DeviceOrientationEvent.requestPermission = () => permission();
  window.DeviceOrientationEvent = options.api === false ? undefined : DeviceOrientationEvent;
  window.isSecureContext = options.secure ?? true;
  window.orientation = 0;
  document.hidden = false;

  const context = {
    stage, cards, document, window, tiltControl, tiltFeedback,
    byId: (id) => ({ 'enable-card-tilt': tiltControl, 'tilt-feedback': tiltFeedback,
      'gesture-hint': new FakeTarget() })[id],
    detail,
    reducedMotion, finePointer,
    matchMedia: (query) => query === '(pointer: coarse)' ? coarsePointer : { matches: false },
    navigator: { maxTouchPoints: options.touchPoints ?? 5 },
    screen: { orientation: { angle: 0 } },
    innerHeight: 812,
    pointer: null,
    active: 2,
    target: 2,
    draggedClick: false,
    setTarget(next) { targets.push(next); context.target = next; },
    openStoryCard(index) { opens.push(index); },
    resetCardTilt() { resetCount += 1; },
    tiltCardAt(event) { tilts.push(event); },
    setCardTilt(card, x, y) { orientationTilts.push({ card, x, y }); },
    setTimeout(callback, delay) { timers.set(++timerId, { callback, delay }); return timerId; },
    clearTimeout(id) { timers.delete(id); },
    console,
  };
  vm.createContext(context);
  vm.runInContext(interactionSource + '\n' + hintSource[0], context);
  context.updateHint();
  const event = (target, type, properties = {}) => ({
    type, target, pointerId: 7, isPrimary: true, pointerType: 'touch', button: 0,
    clientX: 180, clientY: 500, timeStamp: 100, ...properties,
  });
  return {
    context, stage, document, window, cards, detail, tiltControl, tiltFeedback, timers, opens,
    targets, tilts, orientationTilts, event,
    state: () => vm.runInContext('({ pointer, draggedClick, tiltEnabled, tiltBaseline })', context),
    runTimer(delay) {
      const entry = [...timers.entries()].find(([, timer]) => timer.delay === delay);
      if (!entry) return false;
      timers.delete(entry[0]);
      entry[1].callback();
      return true;
    },
    resets: () => resetCount,
  };
}

const tests = [];
function test(name, run) { tests.push({ name, run }); }

test('短按打开；当前卡片长按后才预览，松开不再打开', () => {
  let h = setup();
  h.stage.emit('pointerdown', h.event(h.cards[2], 'pointerdown'));
  assert.strictEqual(h.cards[2].hasAttribute('data-card-held'), false, '按下不能立即预览');
  assert.strictEqual(h.tilts.length, 0, '按下不能立即倾斜');
  h.stage.emit('pointerup', h.event(h.cards[2], 'pointerup'));
  assert.deepStrictEqual(h.opens, [2]);

  h = setup();
  h.stage.emit('pointerdown', h.event(h.cards[2], 'pointerdown'));
  assert.strictEqual(h.runTimer(399), false);
  assert.strictEqual(h.runTimer(400), true, '长按应有明确计时器');
  assert.strictEqual(h.cards[2].hasAttribute('data-card-held'), true);
  assert.strictEqual(h.tilts.length, 1);
  h.stage.emit('pointerup', h.event(h.cards[2], 'pointerup', { timeStamp: 600 }));
  assert.deepStrictEqual(h.opens, [], '长按松开不能打开深读');
  assert.strictEqual(h.cards[2].hasAttribute('data-card-held'), false);
  assert.strictEqual(h.state().draggedClick, true, '必须吞掉长按后的兼容 click');
  assert.strictEqual(h.state().pointer, null);
});

test('纵向滚动、横向换卡、取消和丢失捕获都会清理长按', () => {
  for (const action of ['scroll', 'drag', 'pointercancel', 'lostpointercapture']) {
    const h = setup();
    h.stage.emit('pointerdown', h.event(h.cards[2], 'pointerdown'));
    if (action === 'scroll') {
      h.stage.emit('pointermove', h.event(h.cards[2], 'pointermove', { clientY: 540, timeStamp: 140 }));
      assert.strictEqual(h.state().pointer.scrolling, true);
    } else if (action === 'drag') {
      h.stage.emit('pointermove', h.event(h.cards[2], 'pointermove', { clientX: 250, timeStamp: 140 }));
      assert.strictEqual(h.state().pointer.dragging, true);
      assert(h.targets.length > 0, '横向手势仍需换卡');
    }
    const finishing = action === 'scroll' || action === 'drag';
    if (!finishing) {
      h.stage.emit(action, h.event(action === 'lostpointercapture' ? h.stage : h.cards[2], action, { timeStamp: 600 }));
    }
    h.runTimer(400);
    assert.strictEqual(h.cards[2].hasAttribute('data-card-held'), false, action + ' 不能保留预览');
    if (finishing) h.stage.emit('pointerup', h.event(h.cards[2], 'pointerup', { timeStamp: 600 }));
    assert.deepStrictEqual(h.opens, [], action + ' 后不能打开深读');
    assert.strictEqual(h.state().pointer, null, action + ' 后不能残留 pointer');
    assert.strictEqual(h.stage.classList.has('is-dragging'), false);
  }
});

test('非当前卡片不进入长按预览；非主触点被忽略', () => {
  const h = setup();
  h.stage.emit('pointerdown', h.event(h.cards[1], 'pointerdown'));
  assert.strictEqual(h.state().pointer.heldCard, null);
  assert.strictEqual(h.timers.size, 0);
  h.runTimer(400);
  assert.strictEqual(h.cards[1].hasAttribute('data-card-held'), false);
  h.stage.emit('pointerdown', h.event(h.cards[2], 'pointerdown', { isPrimary: false, pointerId: 9 }));
  assert.strictEqual(h.state().pointer.id, 7, '第二根手指不能覆盖当前手势');
});

test('页面隐藏会取消手势并重置倾斜', () => {
  const h = setup();
  h.stage.emit('pointerdown', h.event(h.cards[2], 'pointerdown'));
  h.document.hidden = true;
  h.document.emit('visibilitychange');
  h.runTimer(400);
  assert.strictEqual(h.state().pointer, null);
  assert.strictEqual(h.cards[2].hasAttribute('data-card-held'), false);
  assert(h.resets() > 0);
});

test('倾斜权限允许后启用并校准；拒绝和异常均保留重试入口', async () => {
  let permissionCalls = 0;
  const h = setup({ permission: async () => { permissionCalls += 1; return 'denied'; } });
  assert.strictEqual(h.tiltControl.hidden, false);
  await Promise.all(h.tiltControl.emit('click'));
  assert.strictEqual(h.state().tiltEnabled, false);
  assert.strictEqual(h.tiltControl.hidden, false, '拒绝后不能静默隐藏');
  assert.match(h.tiltControl.textContent, /重试/);
  assert.match(h.tiltFeedback.textContent, /权限/);
  assert.strictEqual(h.tiltFeedback.hidden, false);

  h.context.window.DeviceOrientationEvent.requestPermission = async () => 'granted';
  await Promise.all(h.tiltControl.emit('click'));
  assert.strictEqual(h.state().tiltEnabled, true);
  assert.strictEqual(h.tiltControl.hidden, true);
  assert.match(h.tiltFeedback.textContent, /开启/);
  assert.strictEqual(permissionCalls, 1);

  h.window.emit('deviceorientation', { beta: 30, gamma: 10 });
  h.window.emit('deviceorientation', { beta: 40, gamma: 18 });
  assert.strictEqual(h.orientationTilts.length, 2);
  assert.strictEqual(h.orientationTilts[0].x, 0);
  assert.strictEqual(h.orientationTilts[0].y, 0);
  assert.notStrictEqual(h.orientationTilts[1].x, 0);

  h.window.emit('orientationchange');
  assert.strictEqual(h.state().tiltBaseline, undefined, '转屏后必须重新校准');
  h.window.emit('deviceorientation', { beta: 55, gamma: -8 });
  const last = h.orientationTilts.at(-1);
  assert.strictEqual(last.x, 0);
  assert.strictEqual(last.y, 0);

  const failed = setup({ permission: async () => { throw new Error('denied'); } });
  await Promise.all(failed.tiltControl.emit('click'));
  assert.strictEqual(failed.tiltControl.hidden, false);
  assert.strictEqual(failed.tiltControl.disabled, false);
  assert.match(failed.tiltFeedback.textContent, /重试/);
});

test('无 API、非触摸、非安全上下文或减少动态效果时不展示倾斜控制', () => {
  for (const options of [{ api: false }, { touchPoints: 0, coarse: false },
    { secure: false }, { reduced: true }, { fine: true }]) {
    const h = setup({ permission: async () => 'granted', ...options });
    assert.strictEqual(h.tiltControl.hidden, true, JSON.stringify(options));
  }
});

test('非法陀螺仪读数不驱动卡片，深读和不可见状态下不保留旧倾斜', () => {
  const h = setup();
  h.window.emit('deviceorientation', { beta: NaN, gamma: 10 });
  assert.strictEqual(h.orientationTilts.length, 0);
  h.window.emit('deviceorientation', { beta: 30, gamma: 10 });
  h.detail.open = true;
  h.window.emit('deviceorientation', { beta: 35, gamma: 12 });
  assert.strictEqual(h.orientationTilts.length, 1);
  h.detail.open = false;
  h.stage.bounds = { ...h.stage.bounds, top: 900, bottom: 1147 };
  h.window.emit('deviceorientation', { beta: 36, gamma: 13 });
  assert.strictEqual(h.state().tiltBaseline, undefined);
});

test('历史归档固定跟随 main，不再钉住生成页面时的提交', () => {
  const assignment = html.match(/const archiveRepo = ([^;]+);/);
  assert(assignment, '缺少独立的归档仓库地址');
  const repo = 'https://github.com/youcare7/zhihu-hot-digest/blob/50795d0190379b66cc4a755e534f9cfb168d6865';
  const archiveRepo = vm.runInNewContext(assignment[1], { repo });
  assert.strictEqual(archiveRepo, 'https://github.com/youcare7/zhihu-hot-digest/blob/main');
  assert(!html.includes("anchor.href = current ? '#top' : repo + '/data/archive/'"),
    '归档不能使用内嵌旧提交');
});

(async () => {
  for (const { name, run } of tests) {
    await run();
    console.log('PASS ' + name);
  }
  console.log(tests.length + ' 项手机交互测试通过');
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
