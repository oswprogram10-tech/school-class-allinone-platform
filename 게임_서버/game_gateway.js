'use strict';
// Only injected into registered game pages served below /play/<game>/class/<class>/.
// Preserve direct-port pages, external dependencies and native constructor constants.
(()=>{
  const match=location.pathname.match(/^\/play\/([a-z0-9][a-z0-9_-]*)\/class\/([A-Za-z0-9_-]{1,200})(?:\/|$)/)
    ||location.pathname.match(/^\/play\/([a-z0-9][a-z0-9_-]*)(?:\/|$)/);
  if(!match)return;
  const id=match[1],classId=match[2],prefix='/play/'+id+(classId?'/class/'+classId:''),ports={alley8:'8080',donut:'3000',pico:'5000','edu-runner-3d':'3000'};
  const modPort=window.ClassroomGameModulePort?String(window.ClassroomGameModulePort):ports[id];
  function rewrite(value){
    const url=new URL(value,location.href);
    if(!['http:','https:','ws:','wss:'].includes(url.protocol))return url.href;
    if(url.hostname!==location.hostname)return url.href;
    if(url.port!==location.port&&url.port!==ports[id]&&(!modPort||url.port!==modPort))return url.href;
    url.hostname=location.hostname;url.port=location.port;
    if(!url.pathname.startsWith(prefix+'/'))url.pathname=prefix+url.pathname;
    return url.href;
  }
  window.ClassroomGameURL=value=>{
    const url=new URL(rewrite(new URL(value,location.origin).href));
    const entry=window.ClassroomGameEntryInfo;
    if(entry?.hosting_origin&&entry.class_id&&entry.room_code){
      const join=new URL('/game-entry.html',entry.hosting_origin);
      join.searchParams.set('game',id);join.searchParams.set('class_id',entry.class_id);join.searchParams.set('room_code',entry.room_code);
      for(const key of ['room','code','group','pin'])if(url.searchParams.has(key))join.searchParams.set(key,url.searchParams.get(key));
      return join.href;
    }
    if(window.ClassroomGamePublicOrigin){const origin=new URL(window.ClassroomGamePublicOrigin);url.hostname=origin.hostname;url.port=origin.port;url.protocol=origin.protocol;}return url.href;
  };
  const nativeFetch=window.fetch.bind(window);
  window.fetch=(input,options)=>nativeFetch(input instanceof Request?new Request(rewrite(input.url),input):rewrite(input),options);
  for(const name of ['WebSocket','EventSource']){
    const Native=window[name];
    window[name]=class extends Native{constructor(url,...options){super(rewrite(url),...options);}};
  }
})();

