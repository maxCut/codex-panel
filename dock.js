// This runs in the desktop shell only. The app retains ownership of the terminal.
function installDock(root, css, automatic, options = {}) {
  const doc = root.ownerDocument || root;
  const win = doc.defaultView;
  const styleHost = root.nodeType === 9 ? doc : root.getRootNode();
  const sheet = new win.CSSStyleSheet();
  sheet.replaceSync(css);
  styleHost.adoptedStyleSheets.push(sheet);

  const request = options.request || (() => {
    win.postMessage({ type: 'toggle-terminal' }, win.location.origin);
  });
  const key = 'codex-panel.height';
  let preferred = 0;
  try { preferred = Number((options.storage || win.localStorage).getItem(key)) || 0; } catch {}
  let current = null;
  let visit = null;
  let restoreFocus = null;

  const hidden = '[hidden],[inert],[aria-hidden="true"],[data-app-shell-active-page="false"],[data-codex-inactive-chat-pane]:not([data-codex-inactive-chat-pane="false"])';
  const visible = el => !el.closest(hidden) && el.getClientRects().length > 0;
  const firstVisible = (container, selector) => [...container.querySelectorAll(selector)].find(visible);

  function setHeight(row, grip, pixels, save) {
    const total = row.clientHeight;
    if (!total) return;
    const high = Math.max(60, Math.floor(Math.min(total * .70, total - 155)));
    const low = Math.min(120, high);
    const height = Math.max(low, Math.min(high, Math.round(pixels || Math.min(300, total * .33))));
    row.style.setProperty('--cp-size', height + 'px');
    grip.setAttribute('aria-valuemin', low);
    grip.setAttribute('aria-valuemax', high);
    grip.setAttribute('aria-valuenow', height);
    if (save) {
      preferred = pixels ? height : 0;
      try {
        const storage = options.storage || win.localStorage;
        if (pixels) storage.setItem(key, String(height));
        else storage.removeItem(key);
      } catch {}
    }
  }

  function unmount() {
    if (!current) return;
    const { row, pane, bar, resize } = current;
    resize.disconnect();
    bar.remove();
    pane.removeAttribute('data-cp-terminal');
    row.removeAttribute('data-cp-stack');
    row.style.removeProperty('--cp-size');
    current = null;
  }

  function mount(row, pane, tabId) {
    if (current?.pane === pane && current.row === row &&
        current.tabId === tabId && current.bar.isConnected) return;
    unmount();
    const bar = doc.createElement('div');
    bar.setAttribute('data-cp-bar', '');
    const caption = doc.createElement('span');
    caption.textContent = 'Terminal';
    const grip = doc.createElement('div');
    grip.setAttribute('data-cp-grip', '');
    grip.setAttribute('role', 'separator');
    grip.setAttribute('aria-orientation', 'horizontal');
    grip.setAttribute('aria-label', 'Terminal height');
    grip.title = 'Drag to resize terminal · Double-click to reset';
    grip.tabIndex = 0;
    pane.setAttribute('data-cp-terminal', '');

    function control(mode) {
      const button = doc.createElement('button');
      button.type = 'button';
      button.dataset.cpControl = mode;
      button.onclick = () => setMode(row.dataset.cpStack === mode ? 'normal' : mode);
      return button;
    }
    const minimize = control('minimize');
    const maximize = control('maximize');
    function setMode(mode) {
      row.dataset.cpStack = mode;
      grip.hidden = mode !== 'normal';
      caption.hidden = !grip.hidden;
      for (const button of [minimize, maximize]) {
        const action = button.dataset.cpControl === mode ? 'restore' : button.dataset.cpControl;
        const label = action[0].toUpperCase() + action.slice(1) + ' terminal';
        button.dataset.cpIcon = action;
        button.title = label;
        button.setAttribute('aria-label', label);
      }
    }
    setMode('normal');
    bar.append(grip, caption, minimize, maximize);
    row.append(bar);
    const size = () => Number(grip.getAttribute('aria-valuenow'));
    const change = (height, save = false) => setHeight(row, grip, height, save);
    let drag = null;
    grip.onpointerdown = event => {
      if (!event.isPrimary || event.button !== 0) return;
      grip.setPointerCapture(event.pointerId);
      drag = { id: event.pointerId, start: event.clientY, height: size() };
      event.preventDefault();
    };
    grip.onpointermove = event => {
      if (drag?.id === event.pointerId) change(drag.height + drag.start - event.clientY);
    };
    grip.onpointerup = event => {
      if (drag?.id !== event.pointerId) return;
      drag = null;
      change(size(), true);
    };
    grip.onlostpointercapture = () => { drag = null; change(preferred); };
    grip.ondblclick = () => change(0, true);
    grip.onkeydown = event => {
      const delta = event.shiftKey ? 48 : 12;
      const sizes = { ArrowUp: size() + delta, ArrowDown: size() - delta, Enter: 0 };
      if (!Object.hasOwn(sizes, event.key)) return;
      event.preventDefault();
      event.stopPropagation();
      change(sizes[event.key], true);
    };
    const resize = new win.ResizeObserver(() => { if (!drag) change(preferred); });
    current = { row, pane, bar, tabId, resize };
    resize.observe(row);
    change(preferred);
  }

  function inspect(now) {
    if (doc.hidden && !options.test) return;
    const main = firstVisible(root, '[data-app-shell-main-surface="default"] [data-app-shell-main-pane]');
    if (!main) {
      unmount();
      visit = null;
      restoreFocus = null;
      return;
    }
    const row = main.parentElement;
    const pane = firstVisible(row, 'aside[data-app-shell-focus-area="right-panel"]');
    const terminal = pane && firstVisible(pane, '[role="tabpanel"][data-tab-id^="terminal:"]');
    if (terminal) mount(row, pane, terminal.dataset.tabId);
    else unmount();
    if (!automatic) return;

    const editor = firstVisible(main, '[data-codex-composer-root]:not([data-dot-composer="true"])');
    if (!editor || main.querySelector('[data-thread-opening-pending]')) return;
    const active = root.querySelector('[data-app-action-sidebar-thread-active="true"]');
    const home = editor.dataset.composerPlacement === 'home';
    const local = active?.dataset.appActionSidebarThreadKind === 'local' ||
      main.closest('[data-app-shell-shared-local-frame]') ||
      main.querySelector('[data-local-conversation-user-anchor]');
    if (!local && !home) {
      visit = null;
      restoreFocus = null;
      return;
    }

    // A retained workspace can replace its chat without replacing the page.
    // Use the sidebar key if mounted and the composer identity otherwise.
    const id = home ? null : active?.dataset.appActionSidebarThreadId;
    if (!visit || visit.home !== home ||
        (id && visit.id ? id !== visit.id : visit.editor !== editor)) {
      visit = { id, home, editor, attempts: 0, due: now + 350, done: false };
      restoreFocus = null;
    }
    visit.editor = editor;
    if (id) visit.id = id;
    if (terminal) {
      // During a switch the old tab can stay visible briefly in the shared frame.
      if (visit.attempts || now >= visit.due) visit.done = true;
      if (restoreFocus && now < restoreFocus.until &&
          pane.contains(doc.activeElement) && editor.contains(restoreFocus.element)) {
        restoreFocus.element.focus({ preventScroll: true });
      }
      restoreFocus = null;
      return;
    }
    if (visit.done || now < visit.due ||
        root.querySelector('[role="dialog"][aria-modal="true"]')) return;

    // The native handler can still be loading. Retry twice, then leave control
    // with the user. Closing a terminal or picking a file never starts a loop.
    if (editor.contains(doc.activeElement)) {
      restoreFocus = { element: doc.activeElement, until: now + 1600 };
    }
    visit.attempts++;
    visit.due = now + visit.attempts * 1300;
    visit.done = visit.attempts >= 3;
    request();
  }

  const cancelRestore = () => { restoreFocus = null; };
  doc.addEventListener('pointerdown', cancelRestore, true);
  doc.addEventListener('keydown', cancelRestore, true);
  const tick = () => inspect(win.performance.now());
  const timer = options.test ? null : win.setInterval(tick, 250);
  if (!options.test) tick();
  return {
    inspect,
    dispose() {
      win.clearInterval(timer);
      doc.removeEventListener('pointerdown', cancelRestore, true);
      doc.removeEventListener('keydown', cancelRestore, true);
      unmount();
      styleHost.adoptedStyleSheets = styleHost.adoptedStyleSheets.filter(s => s !== sheet);
    },
  };
}
