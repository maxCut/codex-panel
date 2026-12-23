// This check only runs inside a fresh test profile. Keep the fixture in a
// shadow root, with fake shell requests and in-memory resize preferences.
const host = document.createElement('div');
host.style.cssText = 'position:fixed;inset:0;display:block;z-index:10';
document.body.append(host);
const root = host.attachShadow({mode: 'closed'});
function element(parent, tag, attrs, style = '') {
  const result = document.createElement(tag);
  for (const [name, value] of Object.entries(attrs)) result.setAttribute(name, value);
  result.style.cssText = style;
  parent.append(result);
  return result;
}
function check(ok, description) {
  if (!ok) throw new Error('Failed: ' + description);
}
const shell = element(root, 'main', {'data-app-shell-main-surface': 'default'});
const nav = element(shell, 'div', {
  'data-app-action-sidebar-thread-active': 'true',
  'data-app-action-sidebar-thread-kind': 'local',
  'data-app-action-sidebar-thread-id': 'A',
});
const row = element(shell, 'div', {}, 'display:flex; width:1000px; height:720px');
const main = element(row, 'div', {'data-app-shell-main-pane': ''}, 'flex:1;min-width:0');
const frame = element(main, 'div', {}, 'width:600px;height:100%');
const editor = element(frame, 'div', {
  'data-codex-composer-root': '', 'data-composer-placement': 'thread',
}, 'height:40px');
const pane = element(row, 'aside', {'data-app-shell-focus-area': 'right-panel'},
  'position:relative;width:400px');
const box = element(pane, 'div', {class: 'absolute'}, 'position:absolute;inset:0');
const clip = element(box, 'div', {class: 'absolute inset-0 overflow-hidden'},
  'position:absolute;inset:0;clip-path:inset(0 10% 0 0)');
const content = element(clip, 'div', {}, 'width:400px;height:100%');
const tab = element(content, 'div', {
  'data-app-shell-tab-panel-controller':'right', role: 'tabpanel', 'data-tab-id':'terminal:test',
}, 'height:100%');
const rect = el => el.getBoundingClientRect();
// Windows display scaling rounds edges to physical pixels.
const near = (actual, expected) => Math.abs(actual - expected) < 1;
const values = new Map();
const storage = {
  getItem: k => values.get(k), setItem: (k,v) => values.set(k,v), removeItem: k => values.delete(k),
};
let requests = 0;
const options = { test: true, request: () => ++requests, storage };
pane.hidden = true;
let dock = installDock(root, css, true, options);
try {
  dock.inspect(0);
  dock.inspect(450);
  check(requests === 1, 'first local chat opens once');
  pane.hidden = false;
  dock.inspect(650);
  check(rect(tab).top >= rect(main).bottom && rect(tab).height > 150, 'terminal below chat');
  check(near(rect(tab).width, 1000) && near(rect(frame).width, 1000), 'both full width');
  const height = rect(pane).height;
  const grip = root.querySelector('[data-cp-grip]');
  grip.dispatchEvent(new KeyboardEvent('keydown', {key:'ArrowUp'}));
  check(near(rect(pane).height, height + 12) && values.size === 1,
    'resize and remember ' + JSON.stringify({ height, after: rect(pane).height,
      size: grip.getAttribute('aria-valuenow'), saved: values.size }));
  tab.dataset.tabId = 'file:sample';
  dock.inspect(800);
  dock.inspect(4200);
  check(near(rect(pane).width, 400) && near(rect(frame).width, 600) && requests === 1,
    'file tab gets the original layout');
  tab.dataset.tabId = 'terminal:test';
  dock.inspect(4400);
  check(near(rect(pane).height, height + 12), 'height restored');
  root.querySelector('[data-cp-grip]').dispatchEvent(new MouseEvent('dblclick'));
  check(near(rect(pane).height, height) && values.size === 0, 'height reset');
  pane.hidden = true;
  dock.inspect(5000);
  dock.inspect(9000);
  check(requests === 1 && !root.querySelector('[data-cp-grip]'), 'manual close respected');
  nav.dataset.appActionSidebarThreadId = 'B';
  pane.hidden = false; // previous tab is still mounted during the switch
  dock.inspect(9200);
  pane.hidden = true;
  dock.inspect(9700);
  check(requests === 2, 'second local chat opens');
  dock.inspect(12000);
  dock.inspect(15000);
  dock.inspect(30000);
  check(requests === 4, 'bounded retry when chat is not ready');
  nav.dataset.appActionSidebarThreadId = 'A';
  dock.inspect(31000);
  dock.inspect(31500);
  check(requests === 5, 'returning to an earlier chat');
  nav.dataset.appActionSidebarThreadKind = 'remote';
  nav.dataset.appActionSidebarThreadId = 'C';
  dock.inspect(32000);
  dock.inspect(34000);
  check(requests === 5, 'skip non-local chat');
  nav.remove();
  editor.dataset.composerPlacement = 'home';
  dock.inspect(35500);
  dock.inspect(36000);
  check(requests === 6, 'new chat before its first message');
  dock.dispose();
  dock = installDock(root, css, false, options);
  dock.inspect(37000);
  dock.inspect(38000);
  check(requests === 6, 'manual mode sends no requests');
  row.style.height = '300px';
  row.style.width = '580px';
  pane.hidden = false;
  dock.inspect(39000);
  check(near(rect(tab).width, 580) && rect(main).height > 130,
    'compact layout ' + JSON.stringify({ width: rect(tab).width, height: rect(main).height }));
  dock.dispose();
  check(near(rect(pane).width, 400) && !row.hasAttribute('data-cp-stack'), 'cleanup');
  // Confirm same-window message delivery in the actual app origin. This
  // test message has no corresponding app action and cannot start a shell.
  await new Promise((resolve, reject) => {
    const timeout = setTimeout(() => reject(new Error('Shell message timed out')), 2500);
    function receive(event) {
      if (event.data?.type !== 'codex-panel-test' || event.source !== window ||
          event.origin !== location.origin) return;
      window.removeEventListener('message', receive);
      clearTimeout(timeout);
      resolve();
    }
    window.addEventListener('message', receive);
    window.postMessage({type: 'codex-panel-test'}, location.origin);
  });
  return 'Same-window messaging, dock, full width, resize, reset, tab changes, manual close, chat switching, retries, new chat, manual mode, compact layout and cleanup.';
} finally {
  dock.dispose();
  host.remove();
}
