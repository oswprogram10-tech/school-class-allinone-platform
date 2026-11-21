'use strict';
/* market-confirm.js와 같은 동작을 하는 교사·학생 앱용 확인/알림/입력 창.
   The dialog is created lazily on first use because these pages do not ship
   the dialog markup in their HTML. */
function createAppDialog(parts) {
  const { dialog, title, message, field, input, ok, cancel } = parts;
  return function ask(text, options = {}) {
    const { title: heading = '확인', okLabel = '확인', danger = false, alertOnly = false } = options;
    const prompt = options.prompt && field && input ? options.prompt : null;
    if (dialog.open) return Promise.resolve(prompt ? null : false);
    const previousFocus = document.activeElement;
    title.textContent = heading;
    message.textContent = text;
    ok.textContent = okLabel;
    if (danger) ok.classList.add('is-danger');
    else ok.classList.remove('is-danger');
    cancel.hidden = alertOnly;
    if (field) field.hidden = !prompt;
    if (prompt) input.value = prompt.value || '';
    return new Promise(resolve => {
      function finish(value) {
        dialog.removeEventListener('cancel', onDialogCancel);
        dialog.removeEventListener('close', onDialogClose);
        ok.removeEventListener('click', onOk);
        cancel.removeEventListener('click', onCancel);
        try { dialog.close(); } catch { /* already closed */ }
        if (previousFocus && typeof previousFocus.focus === 'function') previousFocus.focus();
        resolve(value);
      }
      const no = prompt ? null : false;
      function onOk() { finish(prompt ? input.value : true); }
      function onCancel() { finish(no); }
      function onDialogCancel(event) { event?.preventDefault?.(); finish(no); }
      function onDialogClose() { finish(no); }
      ok.addEventListener('click', onOk);
      cancel.addEventListener('click', onCancel);
      dialog.addEventListener('cancel', onDialogCancel);
      dialog.addEventListener('close', onDialogClose);
      dialog.showModal();
      (prompt ? input : (danger && !alertOnly ? cancel : ok)).focus();
    });
  };
}

function buildAppDialog() {
  const dialog = document.createElement('dialog');
  dialog.id = 'app-dialog';
  dialog.className = 'app-dialog';
  dialog.setAttribute('aria-labelledby', 'app-dialog-title');
  dialog.setAttribute('aria-describedby', 'app-dialog-message');
  const title = document.createElement('h2');
  title.id = 'app-dialog-title';
  title.textContent = '확인';
  const message = document.createElement('p');
  message.id = 'app-dialog-message';
  const field = document.createElement('label');
  field.id = 'app-dialog-field';
  field.className = 'app-dialog-field';
  field.hidden = true;
  const input = document.createElement('textarea');
  input.id = 'app-dialog-input';
  input.rows = 3;
  input.maxLength = 500;
  input.setAttribute('aria-label', '입력');
  field.append(input);
  const actions = document.createElement('div');
  actions.className = 'app-dialog-actions';
  const cancel = document.createElement('button');
  cancel.id = 'app-dialog-cancel';
  cancel.className = 'app-dialog-cancel';
  cancel.type = 'button';
  cancel.textContent = '취소';
  const ok = document.createElement('button');
  ok.id = 'app-dialog-ok';
  ok.className = 'app-dialog-ok';
  ok.type = 'button';
  ok.textContent = '확인';
  actions.append(cancel, ok);
  dialog.append(title, message, field, actions);
  document.body.append(dialog);
  return { dialog, title, message, field, input, ok, cancel };
}

let appAsk = null;
function appDialog() {
  if (!appAsk) appAsk = createAppDialog(buildAppDialog());
  return appAsk;
}
window.createAppDialog = createAppDialog;
window.appConfirm = (text, options = {}) => appDialog()(text, options);
window.appAlert = text => appDialog()(text, { alertOnly: true, title: '알림', okLabel: '확인' });
window.appPrompt = (text, { value = '', ...rest } = {}) => appDialog()(text, {
  title: '입력', ...rest, prompt: { value },
});

/* 필수 칸이 비었을 때 알림창 대신 칸 아래에 안내를 달고 그 칸으로 초점을 옮긴다.
   칸이 없거나 화면에 없으면 false를 돌려주니 부르는 쪽이 appAlert로 대신한다. */
const fieldErrors = new WeakMap();
let fieldErrorSeq = 0;
function describedByIds(input) {
  return (input.getAttribute('aria-describedby') || '').split(/\s+/).filter(Boolean);
}
function appFieldErrorClear(input) {
  const state = input && fieldErrors.get(input);
  if (!state) return;
  if (state.node.parentNode) state.node.parentNode.removeChild(state.node);
  input.removeAttribute('aria-invalid');
  const rest = describedByIds(input).filter(id => id !== state.id);
  if (rest.length) input.setAttribute('aria-describedby', rest.join(' '));
  else input.removeAttribute('aria-describedby');
  fieldErrors.delete(input);
}
function appFieldError(input, message) {
  if (!input || typeof input.setAttribute !== 'function' || input.isConnected === false) return false;
  const anchor = (typeof input.closest === 'function' && input.closest('label')) || input;
  if (!anchor.parentNode) return false;
  let state = fieldErrors.get(input);
  if (!state) {
    const node = document.createElement('p');
    node.className = 'app-field-error';
    node.setAttribute('role', 'alert');
    fieldErrorSeq += 1;
    const id = 'app-field-error-' + fieldErrorSeq;
    node.id = id;
    state = { node, id };
    fieldErrors.set(input, state);
    const ids = describedByIds(input);
    if (!ids.includes(id)) ids.push(id);
    input.setAttribute('aria-describedby', ids.join(' '));
    const clear = () => { appFieldErrorClear(input); };
    input.addEventListener('input', clear, { once: true });
    input.addEventListener('change', clear, { once: true });
  }
  state.node.textContent = message;
  if (state.node.parentNode !== anchor.parentNode || anchor.nextSibling !== state.node) {
    anchor.parentNode.insertBefore(state.node, anchor.nextSibling);
  }
  input.setAttribute('aria-invalid', 'true');
  input.focus();
  return true;
}
window.appFieldError = appFieldError;
window.appFieldErrorClear = appFieldErrorClear;
