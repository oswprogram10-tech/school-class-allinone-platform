'use strict';
/* In-page confirm/alert dialog shared by the marketplace and the app converter.
   createMarketConfirm is separated from the element lookup so the promise
   behavior can be exercised without a browser. */
function createMarketConfirm(parts) {
  const { dialog, title, message, ok, cancel } = parts;
  return function ask(text, options = {}) {
    const { title: heading = '확인', okLabel = '확인', danger = false, alertOnly = false } = options;
    if (dialog.open) return Promise.resolve(false);
    const previousFocus = document.activeElement;
    title.textContent = heading;
    message.textContent = text;
    ok.textContent = okLabel;
    if (danger) ok.classList.add('pill-danger');
    else ok.classList.remove('pill-danger');
    cancel.hidden = alertOnly;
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
      function onOk() { finish(true); }
      function onCancel() { finish(false); }
      function onDialogCancel(event) { event?.preventDefault?.(); finish(false); }
      function onDialogClose() { finish(false); }
      ok.addEventListener('click', onOk);
      cancel.addEventListener('click', onCancel);
      dialog.addEventListener('cancel', onDialogCancel);
      dialog.addEventListener('close', onDialogClose);
      dialog.showModal();
      (danger && !alertOnly ? cancel : ok).focus();
    });
  };
}

window.createMarketConfirm = createMarketConfirm;
const confirmDialog = document.getElementById('confirm-dialog');
const confirmTitle = document.getElementById('confirm-title');
const confirmMessage = document.getElementById('confirm-message');
const confirmOk = document.getElementById('confirm-ok');
const confirmCancel = document.getElementById('confirm-cancel');
if (confirmDialog && confirmTitle && confirmMessage && confirmOk && confirmCancel) {
  window.marketConfirm = createMarketConfirm({
    dialog: confirmDialog, title: confirmTitle, message: confirmMessage,
    ok: confirmOk, cancel: confirmCancel,
  });
  window.marketAlert = message => window.marketConfirm(message, {
    alertOnly: true, title: '알림', okLabel: '확인',
  });
}
