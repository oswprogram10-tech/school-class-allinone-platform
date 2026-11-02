'use strict';
// Hooks belong to trusted bundled engines. Live sockets are never serialized.
let hooks = null;
function attach(getState, restore) {
  hooks = {getState, restore};
  if (process.env.THINKGROW_CLOUD_RUNTIME !== '1') return;
  process.on('message', async message => {
    try {
      if (message?.type === 'thinkgrow-snapshot') {
        const state = await getState();
        process.send?.({type:'thinkgrow-state', request:message.request, state});
      } else if (message?.type === 'thinkgrow-restore') {
        await restore(message.state);
        process.send?.({type:'thinkgrow-restored', request:message.request});
      }
    } catch {
      process.send?.({type:'thinkgrow-state', request:message?.request, error:true});
    }
  });
}
async function snapshot() {
  if (!hooks) throw Error('CHECKPOINT_UNSUPPORTED');
  return hooks.getState();
}
async function restore(state) {
  if (!hooks) throw Error('CHECKPOINT_UNSUPPORTED');
  return hooks.restore(state);
}
module.exports = {attach, snapshot, restore};
