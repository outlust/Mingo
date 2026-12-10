"use strict";
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {readFileSync}=require('node:fs');
const {join}=require('node:path');
const {runInNewContext}=require('node:vm');
const code=readFileSync(join(__dirname,'../mingo/ui/costume-player.js'),'utf8');
const config=JSON.parse(readFileSync(join(__dirname,'../mingo/ui/costumes/manifest.json'),'utf8'));
const flush=()=>new Promise(resolve=>setImmediate(resolve));
function fixture(manual=false, appearance=false){
  const pending=[],raf=new Map(),draws=[],animations=[];let serial=0;
  function node(tag){return {tag,style:{},hidden:false,children:[],setAttribute(){},
    insertBefore(child){child.parentNode=this;this.children.unshift(child)},
    appendChild(child){child.parentNode=this;this.children.push(child)},
    getContext(){return {clearRect(){},drawImage(...args){draws.push(args)}}}};}
  const parent=node('div'),img=node('img');img.id='mascot';parent.appendChild(img);
  parent.animate=()=>{
    let finish,reject;
    const animation={finished:new Promise((ok,fail)=>{finish=ok;reject=fail}),finish(){finish()},cancel(){reject(new Error('cancelled'))}};
    animations.push(animation);return animation;
  };
  const window={MINGO_COSTUMES:config};
  const document={createElement:node,hidden:false,documentElement:{dataset:{}},addEventListener(){},
    body:{classList:{contains:()=>true}},querySelectorAll:s=>s==='[data-mingo-mascot]'?[img]:[],
    getElementById:id=>id==='avatar'?parent:null};
  window.dispatchEvent=()=>{};
  const context={window,document,URLSearchParams,location:{search:''},CustomEvent:class{},
    matchMedia:()=>({matches:false,addEventListener(){}}),setTimeout(){},clearTimeout(){},
    requestAnimationFrame(fn){const id=++serial;raf.set(id,fn);return id},cancelAnimationFrame(id){raf.delete(id)},
    Image:class{decode(){return manual?new Promise((resolve,reject)=>pending.push({src:this.src,resolve,reject})):Promise.resolve()}}};
  runInNewContext(code,context);
  if(appearance)runInNewContext(readFileSync(join(__dirname,'../mingo/ui/appearance.js'),'utf8'),context);
  const step=t=>{const callbacks=[...raf.values()];raf.clear();callbacks.forEach(fn=>fn(t))};
  return {api:window.MingoCostumePlayer,ui:window.MingoUI,img,pending,raf,draws,step,animations,document};
}
test('every outfit pair dresses once, settles, and leaves no animation scheduled',async()=>{
  const f=fixture();
  for(const from of ['idle',...config.roles]) for(const to of ['idle',...config.roles]){
    await f.api.paint(f.img,from,{animate:false});
    const done=f.api.paint(f.img,to,{animate:true});await flush();
    f.step(0);f.step(2500);await done;
    assert.equal(f.img.src,f.api.still(to));assert.equal(f.img.style.visibility,'');assert.equal(f.raf.size,0);
  }
});
test('a new function reverses the visible pose instead of replaying the old final outfit',async()=>{
  const f=fixture();f.api.paint(f.img,'search');await flush();f.step(0);f.step(600);
  const before=f.draws.at(-1).slice(1,3);
  const done=f.api.paint(f.img,'clean');await flush();
  assert.deepEqual(f.draws.at(-1).slice(1,3),before);
  f.step(650);f.step(3100);await done;
  assert.equal(f.img.src,f.api.still('clean'));assert.equal(f.raf.size,0);
});
test('repeated state polling does not restart a dressing track',async()=>{
  const f=fixture();const first=f.api.paint(f.img,'search');await flush();f.step(0);f.step(700);
  const count=f.draws.length;const next=f.api.paint(f.img,'search');await flush();
  assert.equal(f.draws.length,count);f.step(1500);await Promise.all([first,next]);
  assert.equal(f.img.src,f.api.still('search'));
});
test('disabling motion during decoding cancels the old request and cannot revive it',async()=>{
  const f=fixture(true);const old=f.api.paint(f.img,'search');await flush();
  await f.api.paint(f.img,'security',{animate:false});
  f.pending[0].resolve();await old;await flush();
  assert.equal(f.img.src,f.api.still('security'));assert.equal(f.raf.size,0);assert.equal(f.img.style.visibility,'');
});
test('an old failed decode cannot finish the current animation',async()=>{
  const f=fixture(true);f.api.paint(f.img,'search');await flush();
  let completed=false;const latest=f.api.paint(f.img,'clean').then(()=>{completed=true});await flush();
  f.pending[0].reject(new Error('old asset missing'));await flush();assert.equal(completed,false);
  f.pending[1].resolve();await flush();f.step(0);f.step(1500);await latest;
  assert.equal(f.img.src,f.api.still('clean'));
});
test('a missing sheet falls back to the current still and resolves without leaving a blank canvas',async()=>{
  const f=fixture(true);const done=f.api.paint(f.img,'backup');await flush();
  f.pending[0].reject(new Error('missing'));await done;
  assert.equal(f.img.src,f.api.still('backup'));assert.equal(f.img.style.visibility,'');assert.equal(f.raf.size,0);
});
test('a slow replacement keeps the visible canvas pose while its sheet loads',async()=>{
  const f=fixture(true);f.api.paint(f.img,'search');await flush();f.pending[0].resolve();await flush();f.step(0);f.step(600);
  const before=f.draws.length;
  f.api.paint(f.img,'clean');await flush();
  assert.equal(f.img.style.visibility,'hidden');assert.equal(f.img.parentNode.children[1].hidden,false);assert.equal(f.draws.length,before);
  f.pending[1].resolve();await flush();f.step(700);f.step(3200);assert.equal(f.img.src,f.api.still('clean'));
});
test('returning to the visible role resumes dressing from the partial pose',async()=>{
  const f=fixture();await f.api.paint(f.img,'search',{animate:false});
  f.api.paint(f.img,'clean');await flush();f.step(0);f.step(400);
  const before=f.draws.at(-1).slice(1,3);
  const done=f.api.paint(f.img,'search');await flush();
  assert.deepEqual(f.draws.at(-1).slice(1,3),before);assert.equal(f.img.style.visibility,'hidden');
  f.step(500);f.step(2000);await done;assert.equal(f.img.src,f.api.still('search'));
});
test('production appearance wiring preserves a return track when activity changes',async()=>{
  const f=fixture(false,true);f.ui.showSkin('search');await flush();f.step(0);f.step(1500);
  f.ui.setActivity('working');f.ui.showSkin('idle');await flush();f.step(1600);f.step(1900);
  const count=f.draws.length;f.ui.setActivity('idle');await flush();
  assert.equal(f.draws.length,count);assert.equal(f.img.style.visibility,'hidden');
  f.step(2600);assert.equal(f.img.src,f.api.still('idle'));assert.equal(f.raf.size,0);
});
test('host visibility and disabled motion settle the latest role without replay on reopen',async()=>{
  const f=fixture(false,true);f.ui.showSkin('search');await flush();f.step(0);f.step(500);
  f.ui.setVisible(false);f.ui.showSkin('performance');await flush();
  assert.equal(f.img.src,f.api.still('performance'));assert.equal(f.raf.size,0);
  f.ui.setVisible(true);await flush();assert.equal(f.raf.size,0);
  f.ui.showSkin('clean');await flush();f.ui.apply({animations:false});await flush();
  assert.equal(f.img.src,f.api.still('clean'));assert.equal(f.raf.size,0);
});
test('reopening invalidates the closing presence animation without changing the outfit',async()=>{
  const f=fixture(false,true);f.ui.apply({animations:false});f.ui.showSkin('backup');f.ui.apply({animations:true});
  const closing=f.ui.chatPresence(false);const opening=f.ui.chatPresence(true);
  assert.equal(await closing,false);f.animations.at(-1).finish();assert.equal(await opening,true);
  assert.equal(f.img.src,f.api.still('backup'));assert.equal(f.raf.size,0);
});
test('with the dressing player installed, rest and activity preserve the still mascot from main',async()=>{
  const f=fixture(true,true);
  f.ui.greet();f.ui.setActivity('listening');f.ui.setActivity('working');f.ui.setActivity('idle');await flush();
  assert.equal(f.img.src,f.api.still('idle'));assert.equal(f.pending.length,0);assert.equal(f.raf.size,0);
  const opening=f.ui.chatPresence(true);f.animations.at(-1).finish();await opening;
  assert.equal(f.img.src,f.api.still('idle'));assert.equal(f.pending.length,0);
});
