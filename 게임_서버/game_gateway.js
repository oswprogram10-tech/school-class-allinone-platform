'use strict';
// Only injected into registered game pages served below /play/<game>/.
// Preserve direct-port pages, external dependencies and native constructor constants.
(()=>{
  const match=location.pathname.match(/^\/play\/([a-z0-9][a-z0-9_-]*)(?:\/|$)/);
  if(!match)return;
  const id=match[1],prefix='/play/'+id,ports={alley8:'8080',donut:'3000',pico:'5000'};
  const modPort=window.ClassroomGameModulePort?String(window.ClassroomGameModulePort):ports[id];
  function rewrite(value){
    const url=new URL(value,location.href);
    if(!['http:','https:','ws:','wss:'].includes(url.protocol))return url.href;
    if(url.hostname!==location.hostname)return url.href;
    if(url.port!==location.port&&(!modPort||url.port!==modPort))return url.href;
    url.host=location.host;
    if(!url.pathname.startsWith(prefix+'/'))url.pathname=prefix+url.pathname;
    return url.href;
  }
  window.ClassroomGameURL=value=>{const url=new URL(rewrite(new URL(value,location.origin).href));if(window.ClassroomGamePublicOrigin){const origin=new URL(window.ClassroomGamePublicOrigin);url.host=origin.host;url.protocol=origin.protocol;}return url.href;};
  const nativeFetch=window.fetch.bind(window);
  window.fetch=(input,options)=>nativeFetch(input instanceof Request?new Request(rewrite(input.url),input):rewrite(input),options);
  for(const name of ['WebSocket','EventSource']){
    const Native=window[name];
    window[name]=class extends Native{constructor(url,...options){super(rewrite(url),...options);}};
  }
})();

