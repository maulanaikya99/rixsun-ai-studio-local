// Exercise the studio's view and event code without a browser, Windows or an AI model.
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
class Element {
  constructor(tag) {
    this.tag = tag; this.style = {}; this.children = [];
    this.paused = true; this.volume = 1;
    const classes=new Set();
    this.classList={
      contains:key=>classes.has(key),
      toggle:(key,force=!classes.has(key))=>force?classes.add(key):classes.delete(key)
    };
  }
  setAttribute(key,value){this[key]=value}
  removeAttribute(key){delete this[key]}
  getAttribute(key){return this[key]}
  append(...nodes){this.children.push(...nodes)}
  replaceChildren(...nodes){this.children=nodes}
  get firstChild(){return this.children[0]}
  load(){}
  pause(){this.paused=true;this.onpause?.()}
  async play(){this.paused=false;this.onplay?.()}
}
const html=fs.readFileSync('windows/ui/index.html','utf8');
const nodes=Object.fromEntries([...html.matchAll(/<(\w+) [^>]*id="(\w+)"/g)].map(([,tag,id])=>[id,new Element(tag)]));
const document={
  getElementById:key=>nodes[key], documentElement:{}, createElement:tag=>new Element(tag),
  createElementNS:(_,tag)=>new Element(tag),createTextNode:text=>text, addEventListener:()=>{}
};
let init, listing=[];
let cfg={lang:'id',tts_backend:'sapi',profile:'auto',brain_model:'auto',output_root:'Videos'};
const api={
  info:()=>({hardware:{ram:32,gpu:'RTX',vram:12288,video_ai:true,cuda:true,motion_mode:'ai'},
    effective:{profile:'standard',brain_model:'gemma3:12b'},config:cfg}),
  gallery:()=>listing, details:()=>({script:{adegan:[{narasi:'Satu'}]},audio:'media/wav'}),
  save:changes=>{Object.assign(cfg,changes);return api.info()},fullscreen:()=>{}
};
const window={addEventListener:(key,fn)=>{if(key==='pywebviewready')init=fn},pywebview:{api}};
const context=vm.createContext({document,window,console,setTimeout:()=>0,clearTimeout:()=>{}});
const run=source=>vm.runInContext(source,context);
run(fs.readFileSync('windows/ui/studio.js','utf8'));
(async()=>{
  await init();
  assert.equal(nodes.title.textContent,'Studio Film Dialog');
  assert.equal(nodes.start.disabled,true);
  for (const key of run('Object.keys(menu())')) {
    await context.route(key);
    assert.ok(nodes.fields.children.length>0,key);
  }
  await context.route('film');
  run('form().text="Senja";ready()');
  assert.equal(nodes.start.disabled,false);
  assert.equal(run('form().motion_mode'),'ai');
  assert.equal(run('form().seconds'),30);
  await nodes.language.onclick();
  assert.equal(nodes.title.textContent,'Dialogue Film Studio');
  listing=['video','photo'].map((kind,i)=>({key:kind,kind,src:'media/'+kind,group:'a',category:'film',name:kind,final:!i}));
  await context.route('gallery');
  assert.equal(nodes.movie.src,'media/video');
  assert.equal(nodes.lines.children.length,1);
  await context.toggle();
  assert.equal(nodes.movie.paused,false);
  await nodes.listen.onclick();
  assert.equal(nodes.movie.paused,true);
  assert.equal(nodes.voice.paused,false);
  await context.show(listing,1);
  assert.equal(nodes.voice.paused,true);
  assert.equal(nodes.photo.src,'media/photo');
  assert.equal(nodes.seekrow.hidden,true);
  await context.full();
  assert.ok(nodes.viewer.classList.contains('full'));
  await context.route('settings');
  assert.equal(nodes.viewer.classList.contains('full'),false);
  assert.equal(nodes.photo.src,undefined);
  console.log('PASS studio navigation, language, photo, movie, narration, fullscreen controls');
})().catch(e=>{console.error(e);process.exitCode=1});
