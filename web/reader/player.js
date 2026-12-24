'use strict';
// A single generation number prevents late speech callbacks from turning a different page.
const player=(()=>{
 let generation=0, clip=null, voice=null, sub=0, utterance=null, frame=0, starting=false;
 const rates={harry:1.13,girl:1.22,woman:1.08,boy:1.07,man:.82,arthur:1.16,ford:.93,marvin:.74,zaphod:1.16,trillian:1.2,computer:1.03};
 const stop=()=>{
   generation++;
   starting=false;cancelAnimationFrame(frame);
   if(native){native.stopSpeech();native.stop();}
   else {
     window.speechSynthesis?.cancel();
     if(clip){clip.pause();clip.removeAttribute('src');clip.load();}
   }
   if(clip){URL.revokeObjectURL(clip.url);clip=null;}
   utterance=null;voice=null;
 };
 const role=(page,i)=>{
   let current='narrator';
   for(const cue of page.roles||[]){if(cue.index>i)break;current=cue.role;}
   return current;
 };
 function talk(page,at,dialogue,speed){
   stop();
   const g=generation, words=page.text.match(/\S+/gu)||[];
   let waitUntil=Date.now()+2000;
   const say=()=>{
     if(g!==generation)return;
     while(at<words.length&&!/[\p{L}\p{N}]/u.test(words[at]))at++;
     if(at>=words.length){onEnd();return;}
     const speaker=dialogue?role(page,at):'narrator';
     let end=at+1;
     while(end<words.length&&end-at<32&&(!dialogue||role(page,end)===speaker)&&
       !/[.!?…][»"'”)]*$/u.test(words[end-1]))end++;
     const line=words.slice(at,end).join(' '), token=g+'-'+(++sub);
     const pitch=rates[speaker]||1;
     const rate=speed*(speaker==='marvin'?.87:speaker==='girl'?1.04:1);
     voice=msg=>{
       if(msg.token!==token||generation!==g)return;
       if(msg.state==='word'||msg.state==='start'){
         const offset=Math.max(0,msg.offset||0);
         const index=at+line.slice(0,offset).split(' ').length-1;
         onWord(Math.min(end-1,index));
       }
       if(msg.state==='ended'){
         voice=null;at=end;
         if(at===words.length){onEnd();return;}
         setTimeout(say,dialogue&&role(page,at)!==speaker?125:55);
       }
       if(msg.state==='error')onError('missing');
     };
     if(native){native.speak(line,lang,speaker,pitch,rate,token);return;}
     if(!window.speechSynthesis){onError('missing');return;}
     const available=speechSynthesis.getVoices();
     if(!available.length&&Date.now()<waitUntil){setTimeout(say,120);return;}
     const choices=available.filter(v=>v.localService&&v.lang.toLowerCase().startsWith(lang));
     if(!choices.length){onError('missing');return;}
     const u=utterance=new SpeechSynthesisUtterance(line);
     u.lang=lang==='it'?'it-IT':'en-GB';u.rate=rate;u.pitch=pitch;
     choices.sort((a,b)=>Number(b.lang===u.lang)-Number(a.lang===u.lang));
     const secondary=['woman','girl','trillian','arthur','harry'].includes(speaker);
     u.voice=choices[secondary&&choices.length>1?1:0];
     const notify=(state,offset=0)=>voice?.({token,state,offset});
     u.onstart=()=>notify('start');
     u.onboundary=e=>{if(e.name!=='sentence')notify('word',e.charIndex);};
     u.onend=()=>notify('ended');u.onerror=()=>notify('error');
     speechSynthesis.speak(u);
   };
   say();
 }
 async function timing(id){
   if(native)return json('tracks/'+id+'.json').catch(()=>({marks:[]}));
   return await stored('timing:'+id)||{marks:[]};
 }
 const event=msg=>{
   if(msg.type==='books')return onPhoneBooks(msg);
   if(msg.type==='download')return onDownload(msg);
   if(msg.type==='catalog')return onCatalog(msg);
   if(msg.type==='tts'&&msg.state==='paused'&&msg.token?.startsWith(generation+'-'))return pause();
   if(msg.type==='tts')return voice?.(msg);
   if(msg.type!=='podcast'||msg.token!==String(generation))return;
   if(msg.state==='error')return onError('error');
   if(msg.state==='ended')return onEnd();
   if(msg.duration>0)onPosition(msg.position,msg.duration,msg.state==='playing');
 };
 window.readerEvent=event;
 async function play(id,start,rate){
   stop();const token=String(generation);
   if(native){native.play(id,Math.floor(start),rate,token);return;}
   starting=true;
   const blob=await stored('mp3:'+id);
   if(token!==String(generation))return;
   starting=false;
   if(!blob){onError('error');return;}
   const a=clip=new Audio();a.url=URL.createObjectURL(blob);a.src=a.url;
   let last=0;
   const tick=now=>{
     if(a!==clip||a.paused)return;
     if(now-last>=45){last=now;onPosition(a.currentTime*1000,a.duration*1000,true);}
     frame=requestAnimationFrame(tick);
   };
   a.onloadedmetadata=()=>{if(a===clip){a.currentTime=start/1000;a.playbackRate=rate;}};
   a.onplaying=()=>{if(a===clip){cancelAnimationFrame(frame);frame=requestAnimationFrame(tick);}};
   a.onseeked=()=>{if(a===clip&&a.paused&&!a.ended)onPosition(a.currentTime*1000,a.duration*1000,false);};
   a.onended=()=>event({type:'podcast',token,state:'ended'});
   a.onerror=()=>event({type:'podcast',token,state:'error'});
   try{await a.play();}catch{if(a===clip)onError('error');}
 }
 return {stop,talk,play,timing,
   pause(){
     if(native)native.pause();
     else if(starting){stop();return false;}
     else clip?.pause();
     return true;
   },
   resume(){if(native)native.resume();else clip?.play().catch(()=>onError('error'));},
   seek(ms){if(native)native.seek(Math.floor(ms));else if(clip)clip.currentTime=ms/1000;},
   speed(value){if(native)native.speed(value);else if(clip)clip.playbackRate=value;}
 };
})();
