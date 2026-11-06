'use strict';
/* In-page confirm/alert/prompt dialog shared by the marketplace and the app converter.
   createMarketConfirm is separated from the element lookup so the promise
   behavior can be exercised without a browser. */
function createMarketConfirm(parts) {
  const { dialog, title, message, ok, cancel, field, input } = parts;
  return function ask(text, options = {}) {
    const { title: heading = '확인', okLabel = '확인', danger = false, alertOnly = false } = options;
    // prompt: { value } turns the dialog into a text prompt that resolves to the
    // typed string on OK and null on cancel (window.prompt semantics).
    const prompt = options.prompt && field && input ? options.prompt : null;
    if (dialog.open) return Promise.resolve(prompt ? null : false);
    const previousFocus = document.activeElement;
    title.textContent = heading;
    message.textContent = text;
    ok.textContent = okLabel;
    if (danger) ok.classList.add('pill-danger');
    else ok.classList.remove('pill-danger');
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

window.createMarketConfirm = createMarketConfirm;
const confirmDialog = document.getElementById('confirm-dialog');
const confirmTitle = document.getElementById('confirm-title');
const confirmMessage = document.getElementById('confirm-message');
const confirmOk = document.getElementById('confirm-ok');
const confirmCancel = document.getElementById('confirm-cancel');
const confirmField = document.getElementById('confirm-field');
const confirmInput = document.getElementById('confirm-input');
if (confirmDialog && confirmTitle && confirmMessage && confirmOk && confirmCancel) {
  window.marketConfirm = createMarketConfirm({
    dialog: confirmDialog, title: confirmTitle, message: confirmMessage,
    ok: confirmOk, cancel: confirmCancel, field: confirmField, input: confirmInput,
  });
  window.marketAlert = message => window.marketConfirm(message, {
    alertOnly: true, title: '알림', okLabel: '확인',
  });
  window.marketPrompt = (message, { value = '', ...rest } = {}) => window.marketConfirm(message, {
    title: '입력', ...rest, prompt: { value },
  });
}
