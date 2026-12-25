'use strict';
// A separate scope keeps profiles, teacher conversations and the microphone out of this cache.
const name='parliamo-reader-shell-6';
const files=['index.html','reader.css','reader.js','library.js','tips.js','locale.js','player.js','icon.svg','manifest.webmanifest'];
self.addEventListener('install', e=>e.waitUntil((async()=>{
  const cache=await caches.open(name);
  await cache.addAll(files);
  await self.skipWaiting();
})()));
self.addEventListener('activate', e=>e.waitUntil((async()=>{
  for(const key of await caches.keys())if(key.startsWith('parliamo-reader-shell-')&&key!==name)await caches.delete(key);
  await self.clients.claim();
})()));
self.addEventListener('fetch', e=>{
  if(e.request.method!=='GET')return;
  const url=new URL(e.request.url), base=new URL(self.registration.scope);
  if(url.origin!==base.origin||!url.pathname.startsWith(base.pathname))return;
  const file=url.pathname.slice(base.pathname.length)||'index.html';
  if(files.includes(file))e.respondWith(caches.open(name).then(c=>c.match(file)).then(r=>r||fetch(e.request)));
});
