'use strict';
const $ = id=>document.getElementById(id);
let api, hw, cfg, effective, language='id', current='film', gallery=[], opened=[], tab='projects';
let queue=[], at=0, active=null, job=null, noticeTimer, zoom=1, refreshId=0, detailId=0;
const T=(id,en)=>language==='id'?id:en;
const icons={
 film:'M2 8h17v13H2z M6 8V4h16v13h-3 M9 12l4 2.5L9 17z',
 series:'M3 9h18v12H3z M5 6h14M7 3h10',
 reverse:'M12 21v-6Q12 6 4 4M4 4h5M4 4v5M12 15Q12 6 20 4M20 4h-5M20 4v5',
 konten:'M5 7h14v15H5z M8 4h8 M10 11l5 3.5-5 3.5z',
 gambar:'M2 4h20v16H2z M2 17l6-5 4 3 4-5 6 6 M7 8h1',
 video:'M2 5h13v14H2z M15 10l7-4v12l-7-4',
 perbesar:'M3 10V3h7M3 3l7 7m4 4 7 7m-7 0h7v-7',
 gallery:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
 brain:'M5 5h14v14H5z M9 9h6v6H9z M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3',
 settings:'M12 8a4 4 0 1 0 .1 0M9 2h6l1 3 4 1 2 5-2 2 1 4-4 4-3-1-2 2-5-1-1-4-3-1-1-5 3-3V5Z',
 support:'M12 21C-8 9 7-2 12 7c5-9 20 2 0 14Z',
 globe:'M12 2a10 10 0 1 0 .1 0M2 12h20M12 2q-9 10 0 20Q21 12 12 2Z',
 arrow:'M9 5l7 7-7 7',back:'M15 5l-7 7 7 7', preview:'M2 4h20v16H2zM10 8l6 4-6 4z',
 dialogue:'M3 3h18v14H10l-5 4v-4H3zM7 8h10M7 12h6',
 sound:'M2 10v4M6 6v12M10 2v20M14 7v10M18 4v16M22 10v4',
 idea:'M9 17h6c0-4 4-4 4-9A7 7 0 0 0 5 8c0 5 4 5 4 9M10 21h4',
 clock:'M12 2a10 10 0 1 0 .1 0M12 6v6H6',
 art:'M3 9a6 6 0 0 1 12-1M3 9q0 6 5 6M8 8h13v13H8z',
 cube:'M12 2l10 5v10l-10 5-10-5V7zM2 7l10 5 10-5M12 12v10',
 lens:'M12 2a10 10 0 1 0 .1 0M4 6l13 2m-8-5 8 12M17 4l-1 15M21 12l-11 7M14 22L4 10M6 19l5-12',
 bolt:'M14 2L4 14h7l-1 8 10-13h-7z', stars:'M9 4l2 7 6 2-6 2-2 7-2-7-6-2 6-2zM18 1v8m-4-4h8',
 folder:'M2 5h7l2 2h11v13H2zM2 10h20',copy:'M3 3h12v4H7v8H3zM8 8h13v13H8z',
 play:'M6 3l14 9-14 9z',pause:'M8 4v16m8-16v16',close:'M5 5l14 14M19 5L5 19',
 refresh:'M20 10A8 8 0 1 0 20 16M20 4v6h-6',mute:'M3 9h4l5-5v16l-5-5H3zM16 9l6 6m-6 0 6-6',
 volume:'M3 9h4l5-5v16l-5-5H3zM16 8q5 4 0 8M19 5q7 7 0 14',
 plus:'M5 12h14M12 5v14',minus:'M5 12h14',small:'M3 10h7V3m4 18v-7h7M3 3l7 7m4 4 7 7'
};
function icon(name){
 const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
 svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('class','ic');
 const path=document.createElementNS(svg.namespaceURI,'path');path.setAttribute('d',icons[name]||icons.stars);
 svg.append(path);return svg;
}
function el(tag,cls='',text=''){let n=document.createElement(tag);n.className=cls;n.textContent=text;return n}
function add(where,...nodes){where.append(...nodes);return where}
function btn(title,action,symbol='',cls='',hint=''){
 let b=el('button',cls);if(symbol)b.append(icon(symbol));if(title)b.append(document.createTextNode(title));
 if(hint){b.title=hint;b.setAttribute('aria-label',hint)}
 b.onclick=async()=>{try{await action()}catch(e){notice(e.message||String(e))}};return b
}
function ic(symbol,title,action){return btn('',action,symbol,'flat',title)}
function notice(text){clearTimeout(noticeTimer);$('notice').textContent=text;$('notice').hidden=false;noticeTimer=setTimeout(()=>$('notice').hidden=true,9000)}
function heading(text,key){return add(el('div','heading'),icon(key),text)}
function section(title,...items){return add(el('div'),el('label','',title),...items)}
function options(rows,selected,change){
 let group=el('div','options');
 for(let [value,title,symbol,sub] of rows){
  let b=btn('',()=>change(value),symbol,(sub?'detail ':'')+(value===selected?'active':''));
  b.setAttribute('aria-pressed',value===selected);
  let span=el('span','',title);if(sub)span.append(el('small','',sub));b.append(span);group.append(b)
 }
 return group
}
function menu(){return {
 film:[T('Film Dialog','Dialogue Film'),T('Studio Film Dialog','Dialogue Film Studio'),T('Buat film dengan dialog dan suara otomatis untuk setiap karakter.','Create a film with dialogue and automatic voices for each character.')],
 series:['Series',T('Series Episodik YouTube','Episodic YouTube Series'),T('Susun episode bersambung dari ide cerita, teks, video atau tautan.','Build a series from a story, video or reference URL.')],
 reverse:['Reverse Story','Reverse Story',T('Adaptasi alur dari transkrip referensi. Durasi target 30–600 detik.','Adapt a reference transcript. Target duration 30–600 seconds.')],
 konten:['Shorts',T('Kreator Konten Shorts','YouTube Shorts Creator'),T('Buat video vertikal 9:16 dari satu topik edukasi.','Turn an educational topic into a vertical video.')],
 gambar:[T('Gambar','Images'),T('Generator Gambar','Image Generator'),T('Buat hingga empat variasi gambar.','Create up to four variations.')],
 video:[T('Video AI','Image to Video'),T('Animasi Gambar','Image Animation'),T('Hidupkan gambar dengan animasi AI atau gerak kamera.','Animate a photo with AI or camera motion.')],
 perbesar:[T('Upscale 2×','Upscale'),T('Peningkat Resolusi 2×','2× Upscaler'),T('Perbesar dan tajamkan detail gambar.','Enlarge and sharpen images.')],
 gallery:[T('Galeri','Gallery'),T('Arsip & Galeri Studio','Studio Archive & Gallery'),T('Putar ulang video, dialog dan foto tersimpan.','Replay all saved videos, dialogue audio and photos.')],
 brain:[T('Otak AI','AI Brain'),T('Model bahasa','Language models'),'Ollama · Gemma 3'],
 settings:[T('Setelan','Settings'),T('Pengaturan Sistem','System Preferences'),T('Perangkat, lokasi berkas, model visual dan suara.','Hardware, folders, visual models and voices.')],
 support:[T('Dukung','Support'),T('Apresiasi Developer','Support Developer'),'RIXSUN AI Studio Local']
}}
const forms={};let picked={};
function form(){return forms[current]??={mode:current,text:'',seconds:current==='video'?4:30,parts:30,visual_style:'realistis',motion_mode:hw.motion_mode,count:2,aspect:'tegak'}}
function nav(){
 const items=menu();let sidebar=$('menu');sidebar.replaceChildren();$('bottom').replaceChildren();
 const button=key=>btn(items[key][0],()=>route(key),key,key===current?'active':'');
 for(let [label,keys] of [[T('PRODUKSI','PRODUCTION'),['film','series','reverse','konten']],['VISUAL',['gambar','video','perbesar']],[T('PUSTAKA','LIBRARY'),['gallery']]]){
  sidebar.append(el('h3','',label),...keys.map(button))
 }
 $('bottom').append(button('support'),button('settings'));
 $('title').textContent=items[current][1];$('summary').textContent=items[current][2];
 $('brain').replaceChildren(icon('brain'),effective.brain_model==='gemma3:12b'?'Gemma 3 12B':'Gemma 3 4B',icon('arrow'));
 $('language').replaceChildren(icon('globe'),language.toUpperCase());
}
function config(){
 let f=form(),fields=$('fields');fields.replaceChildren();
 const choose=(name,label,rows)=>{const box=options(rows,f[name],v=>{f[name]=v;config();ready()});fields.append(section(label,box));return box};
 const presets={
  film:[['Pocong Jawa','Malam Jumat Kliwon di kebun bambu Jawa, Sari panik mengajak Raka pulang karena melihat sosok pocong di balik rumpun bambu.'],
    ['Sumur Keraton','Di dekat sumur batu tua, Ningsih memperingatkan Dimas agar tidak menimba air tengah malam, saat bayangan putih muncul di belakang mereka.'],
    ['Warung Kopi','Di warung kopi pinggir jalan saat hujan malam, Bima menunjukkan peta harta karun tua kepada sahabatnya Tari yang curiga peta itu adalah jebakan.']],
  konten:[['Sejarah HP','Sejarah telepon genggam sejak 1983'],['Asal Kopi','Legenda penemuan biji kopi di Ethiopia'],['Langit Biru','Mengapa langit biru dan berubah jingga saat senja?']],
  series:[['Keris Jawa','Seorang abdi dalem di dapur keraton yang selalu dihina pangeran ternyata adalah putra mahkota pewaris Keris Nagasasra yang disembunyikan sejak kudeta istana.'],['Pantai Selatan','Seorang pemuda menyelamatkan desanya dari wabah misterius dengan menyelidiki rahasia masa lalu keluarganya di pesisir selatan Jawa.'],['Tabib Istana','Putri bungsu keluarga tabib yang dianggap tak berbakat ternyata satu-satunya orang yang mampu menyembuhkan kutukan sang pewaris kerajaan.']]
 };
 if(['video','perbesar','series','reverse'].includes(current)){
  let input=btn(picked[current]?.map(v=>v.name).join(', ')||T('Pilih berkas…','Choose files…'),async()=>{
   const key=current, list=await api.pick(key);if(list.length){picked[key]=list;if(current===key)config()}
  },'folder','file');
  if(['series','reverse'].includes(current)){input.style.minHeight='33px';input.style.flexDirection='row'}
  const row=add(el('div','row'),input);
  if(picked[current])row.append(ic('close',T('Hapus pilihan','Clear'),async()=>{delete picked[current];await api.clear(current);config()}));
  fields.append(row)
 }
 if(current!=='perbesar'){
  const input=el('textarea');input.value=f.text;
  input.placeholder=T('Tulis ide cerita dan tokohnya, atau pilih ide cepat di bawah…','Describe your story and characters, or try a preset below…');
  if(current!=='film')input.placeholder={series:T('Tulis minimal 15 kata atau masukkan tautan YouTube.','Enter at least 15 words or a YouTube URL.'),reverse:'https://www.youtube.com/watch?v=…',konten:T('Masukkan topik edukasi…','Enter a topic…'),gambar:T('Candi di hutan berkabut saat fajar…','A temple in a misty forest at dawn…'),video:T('Arah gerak untuk LTX, misalnya kabut bergerak perlahan…','LTX motion prompt, e.g. fog drifts slowly…')}[current];
  input.disabled=!!picked[current]&&['series','reverse'].includes(current);
  if(current==='series'||current==='reverse')input.style.height='86px';
  if(current==='gambar'||current==='konten')input.style.height='210px';
  const label={film:T('Premis cerita & karakter','Story premise & characters'),series:T('Cerita atau tautan','Story or link'),konten:T('Topik Shorts','Shorts topic'),reverse:T('Tautan referensi','Reference URL'),gambar:T('Deskripsi gambar','Image prompt'),video:T('Arahan gerakan · LTX','Motion prompt · LTX')}[current];
  let field=section(label,input);input.oninput=()=>{f.text=input.value;ready()};
  if(presets[current]&&!input.disabled){
   let row=add(el('div','row presets'),icon('idea'));
   for(let [name,desc] of presets[current])row.append(btn(name,()=>{f.text=desc;config()},'',desc===f.text?'active':'',desc));
   field.append(row)
  }
  fields.append(field)
 }
 if(current==='film')choose('seconds',T('Durasi & adegan','Duration & scenes'),[[30,T('30 detik','30 sec'),'clock',T('4 adegan','4 scenes')],[55,T('55 detik','55 sec'),'clock',T('8 adegan','8 scenes')]]);
 if(current==='series')choose('parts',T('Jumlah episode · 60 detik','Episodes · 60 sec'),[10,20,30].map(n=>[n,n+T(' bagian',' parts')]));
 if(current==='gambar'){
  choose('aspect',T('Rasio gambar','Aspect ratio'),[['tegak','9:16'],['mendatar','16:9'],['kotak','1:1']]);
  choose('count',T('Jumlah variasi','Variations'),[1,2,3,4].map(n=>[n,String(n)]))
 }
 if(current==='video')choose('seconds',T('Durasi video','Duration'),[3,4,5].map(n=>[n,n+T(' detik',' sec')]));
 if(!['video','perbesar'].includes(current))choose('visual_style',T('Gaya visual','Visual style'),[['2d','2D','art'],['3d','3D','cube'],['realistis',T('Realistis','Realistic'),'lens']]);
 if(!['perbesar','gambar'].includes(current)){
  const group=choose('motion_mode',T('Mesin gerak','Motion engine'),[['ai','Video AI','video',hw.video_ai?(cfg.ltx_dir?'LTX 2.3':'SVD · CUDA'):T('Perlu CUDA','Requires CUDA')],['fast',T('Cepat (Zoom)','Fast (Zoom)'),'bolt',T('Gerak kamera','Camera motion')]]);
  group.firstChild.disabled=!hw.video_ai
 }
 if(current==='perbesar')fields.append(el('p','',T('Lanczos 2× dengan penajaman detail. Gambar asli tetap utuh.','Lanczos 2× with sharpening. Source files are preserved.')));
 const title={film:T('Produksi Film Dialog','Produce Dialogue Film'),series:T('Produksi Series','Produce Series'),reverse:T('Produksi Reverse Story','Produce Reverse Story'),konten:T('Buat Konten Shorts','Create Shorts'),gambar:T('Buat Gambar','Generate Images'),video:T('Buat Video','Create Video'),perbesar:T('Perbesar 2×','Upscale 2×')}[current];
 $('start').replaceChildren(icon('stars'),title,el('kbd','','Ctrl ↵'));ready()
}
function ready(){
 let f=form(), has=!!picked[current]?.length;
 let enabled=['video','perbesar'].includes(current)?has:!!(has||f.text.trim());
 $('start').disabled=!enabled||!!job;
 $('idleTitle').textContent=enabled?T('Siap diproduksi','Ready for production'):T('Mulai dari sebuah ide','Start with an idea');
 $('idleHint').textContent=enabled?T('Periksa pengaturan sebelum memulai produksi.','Check your settings before starting production.'):T('Lengkapi masukan di panel kiri untuk memulai.','Complete the inputs on the left to begin.');
 if(!job&&!active)header()
}
async function save(values){
 const info=await api.save(values);cfg=info.config;effective=info.effective;language=cfg.lang;document.documentElement.lang=language;
 await route(current);notice(T('Pengaturan tersimpan','Settings saved'))
}
function settings(){
 const container=$('fields'),auto=T('Otomatis','Automatic');
 container.replaceChildren();
 const gpu=hw.gpu?hw.gpu+' · '+(hw.vram/1024).toFixed(1)+' GB VRAM':T('GPU NVIDIA tidak terdeteksi','No NVIDIA GPU detected');
 container.append(add(el('div','info'),heading(gpu,'brain'),el('p','',hw.ram+' GB RAM · '+(hw.cuda?'CUDA':'CPU')+' · '+effective.profile.toUpperCase()+' · '+effective.brain_model)));
 if(current==='brain'){
  container.append(section(T('Model naskah','Script model'),options([['auto',auto],['gemma3:4b','Gemma 3 4B'],['gemma3:12b','Gemma 3 12B']],cfg.brain_model,model=>save({brain_model:model}))));
  container.append(el('p','',T('Jika model belum tersedia, unduhan Ollama dimulai saat produksi pertama.','Ollama downloads missing models on first production.')));return
 }
 if(current==='support'){
  container.replaceChildren(heading('RIXSUN AI Studio Local','support'),el('p','',T('Dukung pengembangan fitur baru RIXSUN AI Studio.','Help fund new features for RIXSUN AI Studio.')),btn('Saweria',()=>api.support(),'support','gold'));return
 }
 container.append(section(T('Bahasa','Language'),options([['id','Indonesia'],['en','English']],cfg.lang,v=>save({lang:v}))));
 container.append(section(T('Profil gambar','Image profile'),options([['auto',auto],['lite','Lite · SDXL Turbo'],['standard','Standard · SDXL']],cfg.profile,v=>save({profile:v}))));
 const grid=el('div','grid'), files=el('div','cell'), voice=el('div','cell');
 files.append(heading(T('Lokasi & model opsional','Folders & optional models'),'folder'));
 for(const [key,label] of [['output_root',T('Folder hasil','Output folder')],['flux_dir','FLUX.1 schnell · Diffusers'],['ltx_dir','LTX 2.3 · Diffusers']]){
  files.append(el('p','',label));
  const button=btn(cfg[key]||T('Pilih folder…','Choose folder…'),async()=>{let [dir]=await api.pick(key);if(dir)await save({[key]:dir})},'folder');
  button.style.overflowWrap='anywhere';const row=add(el('div','row'),button);
  if(key!=='output_root'&&cfg[key])row.append(ic('close',T('Gunakan bawaan','Use default'),()=>save({[key]:''})));
  files.append(row)
 }
 files.append(btn(T('Buka folder hasil','Open output'),()=>api.open_folder(''),'folder','flat'));
 const check=el('input');check.type='checkbox';check.checked=cfg.allow_zoom;check.onchange=()=>save({allow_zoom:check.checked}).catch(e=>notice(e.message));
 files.append(add(el('label'),check,T('Gunakan zoom jika animasi AI gagal','Use zoom if AI animation fails')));
 voice.append(heading(T('Suara karakter','Character voices'),'sound'),options([['sapi','Windows SAPI'],['voicestudio','VoiceStudio']],cfg.tts_backend,v=>save({tts_backend:v})));
 if(cfg.tts_backend==='voicestudio'){
  const updates={};
  for(let [key,label] of [['tts_base_url','Local API'],['tts_model','Model'],['voice_profile','ID narator'],['voice_male','ID pria'],['voice_female','ID wanita']]){
   const inp=el('input');inp.type='text';inp.value=cfg[key]||'';inp.oninput=()=>updates[key]=inp.value.trim();voice.append(el('p','',label),inp)
  }
  voice.append(btn(T('Simpan suara','Save voices'),()=>save(updates),'sound','gold'))
 }else voice.append(el('p','',T('Memilih suara Indonesia dan gender yang tersedia di Windows. Jika hanya ada satu suara, semua karakter memakainya.','Uses installed voices by language and gender. With only one installed voice all characters share it.')));
 container.append(add(grid,files,voice))
}
const movie=$('movie'),photo=$('photo'),voice=$('voice');
const time=s=>Math.floor((s||0)/60).toString().padStart(2,'0')+':'+Math.floor((s||0)%60).toString().padStart(2,'0');
function stopMedia(){
 ++detailId;movie.pause();voice.pause();movie.removeAttribute('src');movie.load();photo.removeAttribute('src');
 voice.removeAttribute('src');$('audioRow').hidden=true;$('viewer').hidden=true;active=null
}
function header(caption=''){
 const row=$('previewTitle');row.replaceChildren(heading(job?T('Produksi','Production'):T('Pratinjau','Preview'),'preview'),el('span','grow'));
 if(job){row.append(btn(job.mode==='series'?T('Jeda','Pause'):T('Batalkan','Cancel'),()=>api.stop(),'close','danger'));return}
 if(active){
  row.append(btn('Folder',()=>api.open_folder(active.key),'folder'));
  if(caption)row.append(btn('Caption',async()=>{await navigator.clipboard.writeText(caption);notice(T('Caption disalin','Caption copied'))},'copy'))
 }else if(current==='film')row.append('9:16 · '+form().seconds+T(' dtk',' sec'))
}
function script(data){
 let lines=data?.adegan||[];
 $('dialogue').hidden=!(lines.length||['film','series','reverse','konten'].includes(job?.mode||current));
 $('scriptTitle').replaceChildren(heading(T('Naskah & dialog','Script & dialogue'),'dialogue'),el('span','grow'),lines.length?String(lines.length)+T(' adegan',' scenes'):'');
 const box=$('lines');box.replaceChildren();
 if(!lines.length)box.append(add(el('div','empty row'),icon('sound'),T('Dialog dan suara tiap karakter akan muncul di sini setelah naskah selesai ditulis.','Dialogue and voices appear here when your script is ready.')));
 lines.forEach((scene,i)=>box.append(add(el('div','line'),el('b','',String(i+1).padStart(2,'0')+'  '+(scene.tokoh||scene.label||'')),el('p','',scene.narasi||''))));
 box.scrollTop=0
}
function zoomBy(delta){
 zoom=Math.min(5,Math.max(1,zoom+delta));photo.style.width=photo.style.height=(zoom*100)+'%';controls()
}
async function full(){
 const viewer=$('viewer');viewer.classList.toggle('full');
 try{await api.fullscreen()}catch(e){notice(e.message)}
}
async function toggle(){
 if(movie.paused){voice.pause();await movie.play()}else movie.pause()
}
function controls(){
 if(!active)return;
 const row=$('playerButtons'), isVideo=active.kind==='video';row.replaceChildren();
 $('seekrow').hidden=!isVideo;
 if(isVideo){
  const volume=el('input');volume.type='range';volume.min='0';volume.max='1';volume.step='0.01';volume.value=movie.muted?0:movie.volume;volume.style.width='76px';volume.setAttribute('aria-label','Volume');
  volume.oninput=()=>{movie.muted=false;movie.volume=Number(volume.value)};
  row.append(btn('−5',()=>movie.currentTime=Math.max(0,movie.currentTime-5),'','flat','−5 s'),
   btn('',toggle,movie.paused?'play':'pause','play',movie.paused?'Play':'Pause'),
   btn('+5',()=>movie.currentTime=Math.min(movie.duration||0,movie.currentTime+5),'','flat','+5 s'),el('div','grow'),
   ic(movie.muted||movie.volume===0?'mute':'volume','Mute',()=>{if(movie.volume===0){movie.volume=.85;movie.muted=false}else movie.muted=!movie.muted;controls()}),volume)
 }else row.append(ic('minus','Zoom −',()=>zoomBy(-.5)),Math.round(zoom*100)+'%',ic('plus','Zoom +',()=>zoomBy(.5)));
 row.append(el('div','grow'),ic($('viewer').classList.contains('full')?'small':'perbesar',T('Layar penuh','Full screen'),async()=>{await full();controls()}))
}
movie.onplay=movie.onpause=movie.onended=controls;movie.onclick=()=>toggle().catch(e=>notice(e.message));
async function fallback(element){
 const id=detailId,item=active,src=element.getAttribute('src');
 if(!src||!item)return;
 if(src!==item.src){notice(T('Pratinjau gagal dibuka.','Cannot open preview.'));return}
 const status=T('Menyiapkan pratinjau lokal…','Preparing local preview…');
 notice(status);
 try{
  const preview=await api.preview(item.key);
  if(id!==detailId)return;
  element.src=preview;
  if($('notice').textContent===status)$('notice').hidden=true
 }catch(e){if(id===detailId)notice(e.message)}
}
movie.onerror=()=>fallback(movie);
photo.onerror=()=>fallback(photo);
movie.ontimeupdate=movie.onloadedmetadata=()=>{$('elapsed').textContent=time(movie.currentTime);$('duration').textContent=time(movie.duration);$('seek').max=movie.duration||1;$('seek').value=movie.currentTime};
$('seek').oninput=()=>{if(movie.duration)movie.currentTime=Number($('seek').value)};
photo.onclick=()=>{if(!$('viewer').classList.contains('full'))full().then(controls);else zoomBy(zoom>1?-5:1)};
$('listen').onclick=async()=>{if(voice.paused){movie.pause();await voice.play()}else voice.pause()};
voice.onplay=voice.onpause=()=>{$('listen').replaceChildren(icon(voice.paused?'play':'pause'),voice.paused?T('Putar audio dialog','Play dialogue audio'):T('Hentikan audio','Stop audio'))};
async function show(items,pos=0){
 stopMedia();const id=detailId;queue=items;at=pos;
 active=items[pos];$('idle').hidden=!!active;$('viewer').hidden=!active;header();script();
 if(!active){if(current==='gallery'){renderGallery();$('idleTitle').textContent=T('Galeri studio','Studio gallery');$('idleHint').textContent=T('Pilih Buka media untuk melihat foto atau video.','Choose Open media to view photos and videos.')}return}
 let row=$('filename');let name=el('span','grow ellipsis',active.name);name.title=active.name;
 row.replaceChildren(name);
 if(queue.length>1)row.append(ic('back',T('Sebelumnya','Previous'),()=>step(-1)),el('span','accent',(at+1)+' / '+queue.length),ic('arrow',T('Berikutnya','Next'),()=>step(1)));
 const isMovie=active.kind==='video';
 movie.hidden=!isMovie;$('photoBox').hidden=isMovie;
 if(isMovie){movie.src=active.src;controls()}else{photo.src=active.src;zoomBy(-5)}
 if(current==='gallery')renderGallery();
 const info=await api.details(active.key);if(id!==detailId)return;
 script(info.script);header(info.caption);if(info.warning)notice(info.warning);
 if(info.audio){voice.src=info.audio;$('audioRow').hidden=false;voice.onpause()}
}
function step(delta){if(queue.length>1)show(queue,(at+delta+queue.length)%queue.length)}
function byProject(item,items){
 return items.filter(v=>v.group===item.group).sort((a,b)=>(Number(b.final)-Number(a.final))||(Number(b.kind==='video')-Number(a.kind==='video'))||a.name.localeCompare(b.name))
}
function filtered(){return opened.length?opened:gallery.filter(i=>tab==='projects'||i.kind===tab)}
function renderGallery(){
 let fields=$('fields');const scroll=fields.scrollTop;fields.replaceChildren();
 let switcher=options([['projects',T('Proyek','Projects')],['photo',T('Foto','Photos')],['video','Video']],opened.length?'':tab,v=>{tab=v;opened=[];browse()});
 switcher.style.flex='1';fields.append(add(el('div','row'),switcher,ic('refresh',T('Muat ulang','Refresh'),()=>{opened=[];return route('gallery')})));
 let list=filtered();const projects=tab==='projects'&&!opened.length;
 const top=add(el('div','row'),btn(T('Buka media…','Open media…'),async()=>{let files=await api.pick('gallery');if(files.length){opened=files;browse()}},'folder','flat accent'),el('div','grow'));
 if(opened.length)top.append(ic('close',T('Kembali','Back'),()=>{opened=[];browse()}));fields.append(top);
 if(!list.length){fields.append(el('p','',T('Belum ada hasil tersimpan.','No saved results yet.')));return}
 const wall=el('div',projects?'':'tiles');fields.append(wall);
 let groups=new Set();
 list.forEach((item,index)=>{
  if(projects){
   if(groups.has(item.group))return;groups.add(item.group);
   const b=btn('',()=>show(byProject(item,list)),item.category||'folder','project'+(item.group===active?.group?' active':''));
   b.append(add(el('span','ellipsis',item.project),el('small','',menu()[item.category]?.[0]||'Media')));wall.append(b)
  }else{
   const b=btn('',()=>show(list,index),'','tile'+(item.key===active?.key?' active':''));
   const media=el(item.kind==='photo'?'img':'video');media.src=item.src;media.loading='lazy';media.preload='metadata';media.muted=true;
   b.append(media,el('span','ellipsis',item.name),el('small','ellipsis',item.location));wall.append(b)
  }
 });
 fields.scrollTop=scroll
}
function browse(){
 let items=filtered();
 return show(items.length&&tab==='projects'&&!opened.length?byProject(items[0],items):items)
}
const utility=()=>['brain','support','settings'].includes(current);
function progress(){
 $('idle').hidden=true;$('progress').hidden=false;header();
 let meter=el('progress');if(job.total){meter.max=job.total;meter.value=job.stage}
 const name=menu()[job.mode][0]+(job.part?' · '+job.part:'');
 $('progress').replaceChildren(heading(name,job.mode),meter,el('p','',job.message||T('Menyiapkan…','Preparing…')));
 if(job.warning&&job.warning!==job.message)$('progress').append(el('p','accent',job.warning))
}
async function route(key,result=null){
 const id=++refreshId;
 if($('viewer').classList.contains('full'))await full();
 if(id!==refreshId)return;
 stopMedia();queue=[];current=key;nav();$('fields').scrollTop=0;
 const wide=utility(),library=current==='gallery';
 $('stage').hidden=wide;$('workspace').classList.toggle('wide',wide);
 $('actions').hidden=wide||library;$('progress').hidden=true;$('idle').hidden=false;
 if(wide){settings();return}
 header();script();
 if(!library){
  config();
  if(job){progress();script(job.script);return}
 }else $('fields').replaceChildren();
 const items=await api.gallery();
 if(id!==refreshId||(!library&&job))return;
 gallery=items;
 if(library)return browse();
 if(result){
  const others=byProject(result,gallery).filter(v=>v.key!==result.key);
  return show([result,...others])
 }
 const first=gallery.find(v=>v.category===current);
 if(first)await show(byProject(first,gallery))
}
let lastScript='';
async function poll(){
 if(!job)return;
 try{
  const status=await api.status();
  if(status.busy){
   job=status;
   if(!utility()&&current!=='gallery'){
    progress();
    const next=JSON.stringify(job.script);
    if(next!==lastScript){lastScript=next;script(job.script)}
   }
   setTimeout(poll,600);return
  }
  const mode=job.mode;job=null;
  if(current!=='gallery'&&!utility())await route(current,mode===current?status.result:null);
  notice(status.error||status.warning||status.message)
 }catch(e){notice(e.message);if(job)setTimeout(poll,2000)}
}
$('start').onclick=async()=>{
 if(job||$('start').disabled||utility()||current==='gallery')return;
 const input={...form()};job={mode:current};$('start').disabled=true;lastScript='';
 try{
  await api.start(input);
  if(!utility()&&current!=='gallery'){++refreshId;stopMedia();progress();script()}
  poll()
 }catch(e){job=null;notice(e.message);if(!utility()&&current!=='gallery')ready()}
};
$('notice').onclick=()=>$('notice').hidden=true;
$('brain').onclick=()=>route('brain').catch(e=>notice(e.message));
$('language').onclick=()=>save({lang:language==='id'?'en':'id'}).catch(e=>notice(e.message));
document.addEventListener('keydown',e=>{
 if(e.ctrlKey&&e.key==='Enter'){$('start').click();return}
 if(e.key==='Escape'&&$('viewer').classList.contains('full')){full().then(controls);return}
 if(!active||e.target.closest('input,textarea,button'))return;
 if(e.code==='Space'&&active.kind==='video'){e.preventDefault();toggle().catch(err=>notice(err.message))}
 if(e.key==='ArrowRight')step(1);
 if(e.key==='ArrowLeft')step(-1)
});
window.addEventListener('pywebviewready',async()=>{
 try{
  api=window.pywebview.api;
  const info=await api.info();cfg=info.config;hw=info.hardware;effective=info.effective;
  language=cfg.lang;document.documentElement.lang=language;await route('film')
 }catch(e){$('summary').textContent=e.message;notice(e.message)}
},{once:true});
