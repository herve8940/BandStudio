'use strict';
const $=id=>document.getElementById(id);
let state={project:{id:'',tracks:[],sections:[],cues:[],notes:''},duration:0,loaded:false},transport={position:0,mode:'original'},selected=null,edit=null;
const colors={vocal_lead:'#edbb8a',vocal_backing:'#cca076',drum_kick:'#b28af5',drum_snare:'#d6a2fa',drum_toms:'#a78bdc',drum_cymbals:'#d8baed',source:'#91a4c5',drums:'#b28af5',bass:'#42cbbf',vocals:'#e3ab75',guitar:'#759bfa',piano:'#df84c8',other:'#92b985',take:'#ee8a9d',guide_click:'#69dfb1',guide_voice:'#f5c16c',guide_cue:'#f5c16c',guide_count:'#f29b81'};
const roles={vocal_lead:uiText('CHANT PRINCIPAL'),vocal_backing:uiText('CHŒURS'),drum_kick:uiText('GROSSE CAISSE'),drum_snare:uiText('CAISSE CLAIRE'),drum_toms:'TOMS',drum_cymbals:uiText('CYMBALES / CHARLESTON'),source:'ORIGINAL',drums:uiText('BATTERIE'),bass:uiText('BASSE'),vocals:uiText('CHANT'),guitar:uiText('GUITARE'),piano:'PIANO',other:uiText('AUTRES'),take:uiText('PRISE'),guide_click:uiText('MÉTRONOME'),guide_voice:uiText('APPELS'),guide_cue:'CUES',guide_count:uiText('DÉCOMPTE')};
function send(command,args={}){window.webkit?.messageHandlers?.studio?.postMessage({command,args,projectID:state.project.id});}
const instruments={drums:uiText('Batterie'),bass:uiText('Basse'),vocals:uiText('Chant'),guitar:uiText('Guitare'),piano:uiText('Piano / claviers'),other:uiText('Autres instruments'),vocal_lead:uiText('Chant principal'),vocal_backing:uiText('Chœurs'),drum_kick:uiText('Grosse caisse'),drum_snare:uiText('Caisse claire'),drum_toms:'Toms',drum_cymbals:uiText('Cymbales'),take:uiText('Prise')};
function instrumentMatches(role,target){return role===target||(target==='drums'&&role.startsWith('drum_'))||(target==='vocals'&&role.startsWith('vocal_'));}
function listenMode(mode){return mode==='minus'?['minus','drums']:mode==='drums'?['solo','drums']:String(mode||'mix').split(':');}
function instrumentIncluded(role,mode){const [kind,target]=listenMode(mode);return kind==='solo'?instrumentMatches(role,target):kind==='minus'?!instrumentMatches(role,target):true;}
function renderListening(){
 const select=$('practiceInstrument'),available=Object.keys(instruments).filter(role=>state.project.tracks.some(t=>instrumentMatches(t.role,role)));
 const [kind,target]=listenMode(transport.mode),selected=target||select.value;
 if(select.dataset.roles!==available.join(',')){select.replaceChildren(...available.map(role=>{const o=node('option','',instruments[role]);o.value=role;return o;}));select.dataset.roles=available.join(',');}
 select.value=available.includes(selected)?selected:available[0]||'';
 for(const [id,mode,label] of [['minusInstrument','minus',uiText('Sans mon instrument')],['soloInstrument','solo',uiText('Mon instrument seul')]]){const e=$(id);e.dataset.mode=mode+':'+select.value;if(e.textContent!==label)e.textContent=label;e.disabled=!available.length;e.classList.toggle('active',kind===mode);e.title=select.value?label+' · '+instruments[select.value]:uiText('Sépare les instruments pour utiliser cette écoute');}
 select.disabled=!available.length;
}
$('practiceInstrument').onchange=()=>{const [kind]=listenMode(transport.mode);if(['minus','solo'].includes(kind))send('mode',{value:kind+':'+$('practiceInstrument').value});else renderListening();};
function time(s,precise=false){s=Math.max(0,Number(s)||0);return Math.floor(s/60)+':'+String(Math.floor(s%60)).padStart(2,'0')+(precise?'.'+String(Math.floor((s%1)*100)).padStart(2,'0'):'');}
function node(tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e;}
function button(text,action,cls=''){const b=node('button',cls,text);b.type='button';b.onclick=action;return b;}
function view(name){document.querySelectorAll('.view').forEach(e=>e.hidden=e.id!=='view-'+name);document.querySelectorAll('[data-view]').forEach(e=>e.classList.toggle('active',e.dataset.view===name));if(name==='studio')requestAnimationFrame(drawWaves);}
document.querySelectorAll('[data-view]').forEach(e=>e.onclick=()=>view(e.dataset.view));
document.querySelectorAll('[data-action]').forEach(e=>e.onclick=()=>send(e.dataset.action));
document.querySelectorAll('[data-mode]').forEach(e=>e.onclick=()=>send('mode',{value:e.dataset.mode}));
document.querySelectorAll('[data-analysis]').forEach(e=>e.onclick=()=>send('analyze',{kind:e.dataset.analysis,model:$('model').value,language:$('lyricsLanguage').value,quality:$('separationQuality').value,reanalyze:true}));
$('rate').onchange=()=>send('rate',{value:Number($('rate').value)/100});
$('pitch').onchange=()=>send('pitch',{value:Number($('pitch').value)});
$('saveNotes').onclick=()=>send('notes',{value:$('notes').value});
$('loopToggle').onclick=()=>send('loop',{on:!transport.loop,start:Number($('loopStart').value),end:Number($('loopEnd').value)});
$('loopStart').onchange=$('loopEnd').onchange=()=>{if(transport.loop)send('loop',{on:true,start:Number($('loopStart').value),end:Number($('loopEnd').value)});};
function displaySection(s){selected=s.id;$('selectionName').textContent=s.name;$('selectionInfo').textContent=time(s.start)+' → '+time(s.end)+' · '+(s.locked?uiText('section protégée'):uiText('proposition à vérifier'));$('loopStart').value=s.start.toFixed(3);$('loopEnd').value=s.end.toFixed(3);$('editSection').hidden=false;document.querySelectorAll('.section').forEach(e=>e.classList.toggle('selected',e.dataset.id===selected));}
function selectSection(s){displaySection(s);if(transport.loop)send('loop',{on:true,start:s.start,end:s.end});send('seek',{time:s.start});}
function openEditor(kind, item, position = transport.position || 0) {
 const section = kind === 'section';
 if (section || ($('view-studio').hidden && $('view-regie').hidden)) window.openStudioEditor?.('structure');
 edit = {kind, id:item?.id};
 $('editorType').textContent = section ? uiText('STRUCTURE DU MORCEAU') : uiText('REPÈRE DE JEU');
 $('editorTitle').textContent = (item ? uiText('Modifier') : uiText('Créer')) + (section ? uiText(' une section') : uiText(' un repère'));
 $('editName').value = item?.name || '';
 $('editStart').value = (item?.start ?? item?.time ?? position).toFixed(3);
 $('editEnd').value = (item?.end ?? Math.min(state.duration, position + 10)).toFixed(3);
 $('editLock').checked = item?.locked ?? true;
 $('editCallText').value = item?.callText || '';
 $('editAnnounce').checked = item ? item.announce !== false : $('view-regie').hidden;
 $('endField').hidden = $('lockField').hidden = !section;
 $('editEnd').required = section;
 $('deleteItem').hidden = !item;
 $('editor').showModal();
 $('editName').focus();
}
function markAtPlayhead() {
 if (!state.loaded || state.busy || $('editor').open) return;
 openEditor('cue');
 if (transport.playing) {
  edit.capture = crypto.randomUUID();
  send('captureCuePosition', {request:edit.capture});
 }
}
$('editStart').addEventListener('input', () => { if (edit) delete edit.capture; });
$('newSection').onclick = () => openEditor('section');
$('newCue').onclick = $('addCue').onclick = markAtPlayhead;
$('editSection').onclick=()=>openEditor('section',state.project.sections.find(s=>s.id===selected));
$('closeEditor').onclick=()=>$('editor').close();
$('deleteItem').onclick=()=>{send(edit.kind==='section'?'deleteSection':'deleteCue',{id:edit.id});$('editor').close();selected=null;};
$('editForm').onsubmit=e=>{e.preventDefault();const value={name:$('editName').value.trim(),callText:$('editCallText').value.trim(),announce:$('editAnnounce').checked};if(edit.id)value.id=edit.id;if(edit.kind==='section')Object.assign(value,{start:Number($('editStart').value),end:Number($('editEnd').value),locked:$('editLock').checked});else value.time=Number($('editStart').value);send(edit.kind,value);$('editor').close();};
function drawWaves(){document.querySelectorAll('canvas[data-track]').forEach(canvas=>{const t=state.project.tracks.find(t=>t.id===canvas.dataset.track);if(!t)return;const width=canvas.clientWidth,height=100,scale=window.devicePixelRatio||1;canvas.width=width*scale;canvas.height=height*scale;const ctx=canvas.getContext('2d');ctx.scale(scale,scale);ctx.clearRect(0,0,width,height);ctx.strokeStyle=colors[t.role]||colors.other;ctx.lineWidth=1;const x0=t.offset/state.duration*width,xw=t.duration/state.duration*width;const samples=t.peaks||[];ctx.globalAlpha=.82;ctx.beginPath();for(let x=0;x<xw;x+=2){const a=Math.max(0,Math.floor(x/xw*samples.length)),z=Math.min(samples.length,Math.ceil((x+2)/xw*samples.length));let peak=0;for(let j=a;j<z;j++)peak=Math.max(peak,samples[j]);const amp=Math.min(1,peak)*39;ctx.moveTo(x0+x,50-amp);ctx.lineTo(x0+x,50+amp);}ctx.stroke();ctx.globalAlpha=.18;ctx.beginPath();ctx.moveTo(x0,50);ctx.lineTo(x0+xw,50);ctx.stroke();});}
function renderTracks(){const list=$('tracks');list.replaceChildren();state.project.tracks.forEach(t=>{const row=node('div','track');row.dataset.id=t.id;row.dataset.role=t.role;const controls=node('div','track-controls'),top=node('div','track-top'),color=node('span','track-color');color.style.background=colors[t.role]||colors.other;const name=button(t.name,()=>t.role.startsWith('guide_')?view('guides'):openTrack(t),'track-name');top.append(color,name);controls.append(top,node('small','',t.role==='drums'&&state.project.tracks.some(x=>x.role.startsWith('drum_'))?uiText('BATTERIE · RÉFÉRENCE (SOLO)'):roles[t.role]||t.role));const buttons=node('div','track-buttons');const mute=button('M',()=>send('track',{id:t.id,muted:!t.muted}),t.muted?'on':'');mute.title=uiText('Couper ')+t.name;const solo=button('S',()=>send('track',{id:t.id,solo:!t.solo}),'solo '+(t.solo?'on':''));solo.title=uiText('Écouter ')+t.name+uiText(' en solo');const gain=node('input');gain.type='range';gain.min=0;gain.max=1.5;gain.step=.01;const guideGain={guide_click:'clickGain',guide_voice:'callsGain',guide_cue:'cuesGain',guide_count:'countGain'}[t.role];gain.value=guideGain?(state.project.settings?.[guideGain]??state.project.settings?.callsGain??t.gain):t.gain;gain.setAttribute('aria-label','Volume '+t.name);gain.onchange=()=>guideGain?send('guideMix',{key:guideGain,value:Number(gain.value)}):send('track',{id:t.id,gain:Number(gain.value)});mute.setAttribute('aria-pressed',String(!!t.muted));solo.setAttribute('aria-pressed',String(!!t.solo));buttons.append(mute,solo,gain);controls.append(buttons);const wave=node('div','track-wave'),canvas=node('canvas');canvas.dataset.track=t.id;canvas.setAttribute('aria-label',uiText('Forme d’onde ')+t.name);wave.append(canvas,node('div','loop-shade'),node('div','playhead'));wave.onclick=e=>{const r=wave.getBoundingClientRect();send('seek',{time:Math.max(0,Math.min(state.duration,(e.clientX-r.left)/r.width*state.duration))});};row.append(controls,wave);list.append(row);});requestAnimationFrame(drawWaves);}
function renderSections(){$('sections').replaceChildren();state.project.sections.forEach(s=>{const b=button(s.name,()=>selectSection(s),'section'+(selected===s.id?' selected':''));b.dataset.id=s.id;b.style.left=(s.start/state.duration*100)+'%';b.style.width=((s.end-s.start)/state.duration*100)+'%';b.title=s.name+' · '+time(s.start)+' – '+time(s.end);b.ondblclick=()=>openEditor('section',s);$('sections').append(b);});$('cues').replaceChildren();$('cueList').replaceChildren();state.project.cues.forEach(c=>{const pin=button(c.name,()=>send('seek',{time:c.time}),'cue-pin');pin.style.left=c.time/state.duration*100+'%';pin.title=time(c.time)+' · '+c.name;pin.ondblclick=()=>openEditor('cue',c);$('cues').append(pin);const row=node('div','cue-row');row.append(button(time(c.time)+'  '+c.name,()=>send('seek',{time:c.time})),button('✎',()=>openEditor('cue',c)));$('cueList').append(row);});if(!state.project.cues.length)$('cueList').append(node('small','',uiText('Ajoute un fill, un arrêt ou une reprise.')));$('ruler').replaceChildren();for(let i=0;i<8;i++){const mark=node('span','ruler-mark',time(state.duration*i/8));mark.style.left=i*12.5+'%';$('ruler').append(mark);}}
function renderLibrary(){
 const list=$('library');list.replaceChildren();
 (state.library||[]).forEach(p=>{
  const row=node('article','song-row'),art=button('',()=>openArtwork(p),'song-art');
  art.title=p.artwork?uiText('Changer la pochette'):uiText('Ajouter une pochette');art.setAttribute('aria-label',art.title+' · '+p.name);
  if(p.artwork?.startsWith('data:image/jpeg;base64,')){const img=node('img');img.src=p.artwork;img.alt=uiText('Pochette de ')+p.name;art.append(img);}
  else{art.append(node('span','','♫'));art.classList.add('no-art');}
  const info=node('div','song-info');info.append(node('small','',uiText('PROJET LOCAL')),node('h3','',p.name));
  if(p.artist)info.append(node('small','',p.artist+(p.album?' · '+p.album:'')));
  if(!p.artwork)info.append(node('small','',p.artworkMessage||uiText('Recherche automatique de la pochette…')));
  const actions=node('div','song-actions');
  actions.append(button(uiText('Ouvrir'),()=>{send('library',{path:p.path});view('studio');},'primary'),button(uiText('Renommer'),()=>openRenameProject(p)),button('＋ Setlist',()=>appendSetlist(p.path)),button(uiText('Supprimer'),()=>askDeleteProject(p),'danger'));
  row.append(art,info,actions);row.querySelectorAll('button').forEach(b=>b.disabled=!!state.busy);list.append(row);
 });
 if(!(state.library||[]).length)list.append(node('p','',uiText('Tes morceaux apparaîtront ici après un premier import.')));
 if($('restoreProject'))$('restoreProject').disabled=!state.trashAvailable||state.busy;
}
function openRenameProject(p){
 const dialog=$('renameProjectDialog'),input=$('renameProjectName');input.value=p.name;input.setCustomValidity('');
 $('renameProjectForm').onsubmit=e=>{e.preventDefault();const name=input.value.trim();if(!name){input.setCustomValidity(uiText('Donne un nom au morceau.'));input.reportValidity();return;}send('renameProject',{path:p.path,name});dialog.close();};
 input.oninput=()=>input.setCustomValidity('');dialog.showModal();input.focus();input.select();
}
function askDeleteProject(p){
 const dialog=$('deleteProjectDialog');$('deleteProjectName').textContent=p.name;
 $('confirmDeleteProject').onclick=()=>{send('deleteProject',{path:p.path});dialog.close();};dialog.showModal();
}
function render(){const p=state.project;$('title').textContent=state.loaded?p.name:uiText('Ton prochain morceau commence ici.');$('empty').hidden=state.loaded;$('workspace').hidden=!state.loaded;$('notice').hidden=!state.notice;$('notice').textContent=state.notice||'';$('job').hidden=!state.job;$('jobName').textContent=state.job||'';$('trackCount').textContent=p.tracks.length+uiText(' pistes · ')+p.sections.length+' sections';$('bpmValue').textContent=p.bpm?p.bpm.toFixed(1):'—';$('duration').textContent='/ '+time(state.duration);$('undo').disabled=!state.undo||state.busy;$('redo').disabled=!state.redo||state.busy;document.querySelectorAll('[data-analysis]').forEach(e=>e.disabled=!state.loaded||state.busy);if(document.activeElement!==$('notes'))$('notes').value=p.notes||'';if(!selected||!p.sections.some(s=>s.id===selected)){selected=null;$('selectionName').textContent=uiText('Le morceau entier');$('selectionInfo').textContent=uiText('Clique sur une section ou définis une plage.');$('editSection').hidden=true;if(document.activeElement!==$('loopStart'))$('loopStart').value=0;if(document.activeElement!==$('loopEnd'))$('loopEnd').value=state.duration.toFixed(3);}renderTracks();renderSections();renderLibrary();renderFeatures();renderTransport();}
function renderTransport(){renderStage();renderListening();const t=transport;$('countBadge').hidden=!t.countRemaining;$('countBadge').textContent=t.countRemaining?uiText('Départ dans ')+t.countRemaining:'';$('position').textContent=time(t.position,true);const playLabel=t.playing?'Ⅱ':'▶';if($('play').textContent!==playLabel)$('play').textContent=playLabel;$('play').setAttribute('aria-label',t.playing?uiText('Mettre en pause'):uiText('Lire le morceau'));$('play').setAttribute('aria-pressed',String(!!t.playing));$('loopToggle').classList.toggle('active',!!t.loop);const loopLabel=t.loop?uiText('↻ Boucle activée'):uiText('↻ Boucler ce passage');if($('loopToggle').textContent!==loopLabel)$('loopToggle').textContent=loopLabel;$('transportStatus').textContent=t.recording?uiText('Enregistrement'):t.playing?uiText('Lecture locale'):state.loaded?uiText('Projet local'):uiText('Prêt à importer');if(document.activeElement!==$('rate'))$('rate').value=String(Math.round((t.rate||1)*100));if(document.activeElement!==$('pitch'))$('pitch').value=t.pitch||0;document.querySelectorAll('[data-mode]').forEach(e=>e.classList.toggle('active',e.dataset.mode===t.mode));const pct=state.duration?t.position/state.duration*100:0;document.querySelectorAll('.playhead').forEach(e=>e.style.left=pct+'%');document.querySelectorAll('.loop-shade').forEach(e=>{e.hidden=!t.loop;e.style.left=t.loopStart/state.duration*100+'%';e.style.width=(t.loopEnd-t.loopStart)/state.duration*100+'%';});document.querySelectorAll('.track').forEach(row=>{const role=row.dataset.role,track=state.project.tracks.find(x=>x.id===row.dataset.id),reference=((role==='drums'&&state.project.tracks.some(x=>x.role.startsWith('drum_')))||(role==='vocals'&&state.project.tracks.some(x=>x.role.startsWith('vocal_'))))&&!track?.solo;row.classList.toggle('inactive',reference||!role.startsWith('guide_')&&((t.mode==='original'&&role!=='source')||(t.mode!=='original'&&role==='source')||!instrumentIncluded(role,t.mode)));});}
function jobProgress(data){
 // Logs stay available for diagnostics; only known stages and numeric progress enter the UI.
 const stages={
  'analysis-reuse':uiText('Analyse déjà disponible · résultat réutilisé'),
 'structure-loading':uiText('Chargement des modèles d’analyse…'),
  'structure-analysis':uiText('Analyse musicale en cours…'),
  'structure-saving':uiText('Organisation des sections…'),
  separate:uiText('Séparation des instruments en cours…'),separation:uiText('Séparation des instruments en cours…'),drumsep:uiText('Séparation de la batterie en cours…'),
  grid:uiText('Recherche du tempo et des temps…'),smartgrid:uiText('Recherche des temps et débuts de mesure…'),
  lyrics:uiText('Transcription et alignement des paroles…'),chords:uiText('Recherche des accords…'),
  drums:uiText('Recherche des frappes de batterie…'),guides:uiText('Création du click et des annonces…'),
  reaper:uiText('Préparation des pistes pour REAPER…'),validate:uiText('Vérification du morceau et des médias…')
 };
 let text=stages[data.stage]||uiText('Traitement local en cours…');
 if(data.stage==='structure-analysis')text=data.device==='cpu'?(data.fallback?uiText('Reprise de l’analyse sur le processeur · cela peut prendre plusieurs minutes…'):uiText('Analyse sur le processeur · cela peut prendre plusieurs minutes…')):['mps','cuda'].includes(data.device)?uiText('Analyse avec accélération graphique…'):text;
 if(data.stage==='structure-loading'&&data.fallback)text=uiText('Mémoire graphique insuffisante · chargement sur le processeur…');
 const percentages=[...String(data.detail||'').replace(/\r/g,'\n').matchAll(/^\s*(\d{1,3})%\|/gm)].map(m=>Number(m[1])).filter(p=>p<=100);
 if(typeof data.progress==='number'&&Number.isFinite(data.progress)){
  text=(data.progressLabel||text)+' · '+Math.floor(data.progress)+' %'+(data.progressBasis==='steps'?uiText(' des étapes'):'');
  if(typeof data.passProgress==='number')text+=uiText(' (passage : ')+Math.floor(data.passProgress)+' %)';
 }else if(percentages.length)text=uiText('Calcul audio : ')+percentages.at(-1)+' %';
 if(['separation','smartgrid'].includes(data.stage)){
  if(data.device==='cuda')text+=' · NVIDIA CUDA';
  else if(data.device==='cpu')text+=data.fallback?uiText(' · Reprise sur le processeur'):uiText(' · Processeur');
 }
 if(typeof data.elapsed==='number'&&Number.isFinite(data.elapsed)&&data.elapsed>=0){
  const seconds=Math.floor(data.elapsed),minutes=Math.floor(seconds/60);
  text+=' · '+(minutes?minutes+' min ':'')+(seconds%60)+uiText(' s écoulées');
 }
 return text;
}
$('automaticUpdates').onchange=()=>send('automaticUpdates',{enabled:$('automaticUpdates').checked});
window.studioReceive=data=>{
 if (data.type === 'state') {
  $('engineSettings').hidden = !data.engineInstaller || data.platform === 'windows';
  if (data.platform === 'windows') {
   document.querySelectorAll('[data-action=installAllEngines],[data-engine-install]').forEach(button => {
    button.disabled = Boolean(data.installingComponent || data.busy);
   });
  }
  const build = data.build;
  if (build?.version) {
   const revision = build.commit ? ' · ' + build.commit.slice(0, 8) : '';
   $('installedVersion').textContent = 'BandStudio ' + build.version + revision + (build.local ? ' · local' : '');
   $('installedVersion').hidden = false;
  }
 }
 if (data.type==='cuePosition') {
  if (state.project.id===data.projectID && $('editor').open && edit.capture && edit.capture===data.request && Number.isFinite(data.time)) {
   $('editStart').value=data.time.toFixed(3);
   delete edit.capture;
  }
  return;
 }
 if(data.type==='update'){$('automaticUpdates').checked=data.automatic!==false;$('updateStatus').textContent=data.message||uiText('Vérification automatique activée.');}else if(data.type==='state'){if(data.project.id!==state.project.id){selected=null;document.querySelectorAll('dialog[open]').forEach(d=>d.close());guideDirty=false;dirtyGuideSettings.clear();}if(data.job!==state.job||data.busy!==state.busy)$('jobDetail').textContent=uiText('Préparation du traitement…');state=data;render();}else if(data.type==='transport'){transport=data;renderTransport();}else if(data.type==='job'){$('jobDetail').textContent=jobProgress(data);}};
document.addEventListener('keydown',e=>{if(e.defaultPrevented||e.target.closest('input,textarea,select,[contenteditable=true]')||document.querySelector('dialog[open]'))return;if(e.code==='Space'){if(e.target.closest('button,summary'))return;e.preventDefault();if(!e.repeat)send('play');}if((e.metaKey||e.ctrlKey)&&e.key==='z'){e.preventDefault();send(e.shiftKey?'redo':'undo');}});
new ResizeObserver(()=>requestAnimationFrame(drawWaves)).observe($('tracks'));

function pulseScale(project=state.project){return project.settings?.pulseUnit==='dottedQuarter'?1.5:1;}
function pulseTempo(project=state.project){const s=project.settings||{},fallback=(s.manualBPM||120)/pulseScale(project);return s.gridMode==='fixed'?fallback:project.bpm||fallback;}
function tempoSummary(project=state.project){const s=project.settings||{},fixed=s.gridMode==='fixed',measured=pulseTempo(project)*pulseScale(project),reference=!fixed&&Number(s.referenceBPM)>0?Number(s.referenceBPM):0;return {bpm:reference||(fixed||project.bpm?measured:0),measured,reference,fixed};}
let guideDirty=false,annotationEdit=null,trackEdit=null;
const dirtyGuideSettings=new Set();
function markGuideSetting(key){dirtyGuideSettings.add(key);guideDirty=true;$('guideStatus').textContent=uiText('Réglages modifiés · clique sur Appliquer');if(typeof renderPreparation==='function')renderPreparation();}
const guideDefaults={clickEnabled:false,clickGain:.45,clickPan:0,subdivision:1,beatsPerBar:4,firstBeat:0,gridMode:'detected',manualBPM:120,pulseUnit:'quarter',referenceBPM:null,countBars:2,countClick:true,countVoice:true,countGain:.8,countPan:0,countEveryLoop:false,countOnSeek:true,callsEnabled:true,callsGain:.9,cuesGain:.9,callsPan:0,leadBeats:8,voice:'Thomas',language:'fr',speechRate:210,speakCues:true,regionCountEnabled:true,regionCountBeats:4,exportGuides:true,exportCount:true,loopStep:0,loopEvery:4,loopMaxRate:1};
// [setting key, label, control, lower/options, upper, step]
const guideGroups=[[uiText('Métronome & grille'),[
 ['clickEnabled',uiText('Métronome pendant le morceau'),'check'],['clickGain',uiText('Volume du click'),'number',0,1.5,.01],['clickPan',uiText('Pan du click · gauche −1 / droite +1'),'number',-1,1,.05],
 ['gridMode',uiText('Tempo du métronome'),'select',[['detected',uiText('Suivre le morceau · grille détectée')],['fixed',uiText('Tempo fixe manuel')]]],['referenceBPM',uiText('Tempo de référence à la noire (facultatif)'),'number',20,400,.1],['pulseUnit',uiText('Pulsation du clic'),'select',[['quarter',uiText('Noire · temps simple')],['dottedQuarter',uiText('Noire pointée · temps ternaire')]]],['manualBPM',uiText('Tempo fixe / de secours à la noire (BPM)'),'number',20,400,.1],['beatsPerBar',uiText('Pulsations par mesure'),'number',1,12,1],['firstBeat',uiText('Premier temps de mesure (s)'),'number',-30,43200,'any'],['subdivision',uiText('Clicks par temps'),'select',[[1,uiText('1 clic par pulsation')],[2,uiText('2 clics par pulsation')],[3,uiText('3 clics par pulsation')],[4,uiText('4 clics par pulsation')]]]
]],[uiText('Départ & reprises'),[
 ['countBars',uiText('Mesures avant le départ (0 = aucun)'),'number',0,8,1],['countClick',uiText('Click pendant le décompte'),'check'],['countVoice',uiText('Compter à voix haute sur la dernière mesure'),'check'],['countGain',uiText('Volume des décomptes'),'number',0,1.5,.01],['countPan',uiText('Pan des décomptes · gauche −1 / droite +1'),'number',-1,1,.05],['countOnSeek',uiText('Décompte après un saut dans la lecture'),'check'],['countEveryLoop',uiText('Décompte entre chaque répétition'),'check'],['regionCountEnabled',uiText('Décompte avant les régions'),'check'],['regionCountBeats',uiText('Nombre de temps avant chaque région'),'number',1,12,1]
]],[uiText('Annonces vocales'),[
 ['callsEnabled',uiText('Annoncer les régions'),'check'],['speakCues',uiText('Annoncer aussi mes repères'),'check'],['callsGain',uiText('Volume des annonces'),'number',0,1.5,.01],['cuesGain',uiText('Volume des cues'),'number',0,1.5,.01],['callsPan',uiText('Pan des annonces · gauche −1 / droite +1'),'number',-1,1,.05],['leadBeats',uiText('Anticipation minimale des annonces (temps)'),'number',0,32,1],['voice',uiText('Nom de la voix macOS installée'),'text'],['language',uiText('Langue des annonces et du décompte'),'select',[['fr',uiText('Français')],['en','English']]],['speechRate',uiText('Débit de la voix (mots/minute)'),'number',100,360,10]
]],[uiText('Progression & exports'),[
 ['loopStep',uiText('Accélération par palier (0,05 = +5 %)'),'number',0,.25,.01],['loopEvery',uiText('Répétitions par palier'),'number',1,32,1],['loopMaxRate',uiText('Vitesse cible (1 = 100 %)'),'number',.5,1.5,.01],['exportGuides',uiText('Inclure les pistes de guidage dans les exports'),'check'],['exportCount',uiText('Inclure le décompte initial dans les exports'),'check']
]]];
for(const [title,fields] of guideGroups){const card=node('article');card.append(node('h3','',title));for(const [key,label,type,min,max,step] of fields){const l=node('label',type==='check'?'checkbox':'',label),input=node(type==='select'?'select':'input');input.id='setting-'+key;input.dataset.setting=key;input.dataset.kind=type;if(type==='select'){for(const [v,t] of min){const opt=node('option','',t);opt.value=v;input.append(opt);}}else {input.type=type==='check'?'checkbox':type;if(type==='number'){input.min=min;input.max=max;input.step=step;input.required=key!=='referenceBPM';if(key==='referenceBPM')input.placeholder=uiText('Automatique');}}input.oninput=()=>markGuideSetting(key);if(type==='check')l.prepend(input);else l.append(input);card.append(l);}if(title===uiText('Annonces vocales'))card.append(node('small','',uiText('Thomas ou Amélie : français. Samantha : anglais. Avec un décompte de 4 temps, une annonce anticipée de 8 temps laisse une mesure pour parler.')));$('guideFields').append(card);}
$('guideForm').onsubmit=e=>{e.preventDefault();const value={...guideDefaults,...state.project.settings};document.querySelectorAll('[data-setting]').forEach(input=>{const key=input.dataset.setting;if(!dirtyGuideSettings.has(key))return;value[key]=key==='referenceBPM'&&!input.value?null:input.dataset.kind==='check'?input.checked:(input.dataset.kind==='number'||typeof guideDefaults[key]==='number')?Number(input.value):input.value;});guideDirty=false;dirtyGuideSettings.clear();send('settings',{value});};
document.querySelectorAll('[data-close]').forEach(b=>b.onclick=()=>$(b.dataset.close).close());
$('splitSection').onclick=()=>send('splitSection',{id:selected,time:transport.position||0});
$('mergeSection').onclick=()=>send('mergeSection',{id:selected});
function openTrack(t){trackEdit=t.id;$('trackName').value=t.name;$('trackRole').value=t.role;$('trackRole').disabled=t.role==='source';$('trackOffset').value=t.offset;$('trackPan').value=t.pan||0;$('trackEditor').showModal();}
$('trackForm').onsubmit=e=>{e.preventDefault();send('track',{id:trackEdit,name:$('trackName').value,role:$('trackRole').value,offset:Number($('trackOffset').value),pan:Number($('trackPan').value)});$('trackEditor').close();};
$('deleteTrack').onclick=()=>{send('deleteTrack',{id:trackEdit});$('trackEditor').close();};
function renderFeatures(){const settings={...guideDefaults,...state.project.settings};document.querySelectorAll('[data-setting]').forEach(input=>{if(dirtyGuideSettings.has(input.dataset.setting))return;if(input.dataset.kind==='check')input.checked=settings[input.dataset.setting];else input.value=input.dataset.setting==='referenceBPM'?(settings.referenceBPM||''):(settings[input.dataset.setting]??guideDefaults[input.dataset.setting]);});$('guideStatus').textContent=guideDirty?uiText('Réglages modifiés · clique sur Appliquer'):state.guidesReady?uiText('Guides audio à jour'):uiText('Les guides seront préparés avant la lecture');document.querySelectorAll('#guideForm button').forEach(b=>b.disabled=!state.loaded||state.busy);document.querySelectorAll('[data-action=showExport]').forEach(b=>b.disabled=!state.lastExport);$('splitSection').disabled=!selected;$('mergeSection').disabled=!selected;renderAnnotations();renderSetlists();}
function openAnnotation(item){window.openStudioEditor?.($('annotationKind').value);annotationEdit={kind:$('annotationKind').value,id:item?.id};$('annotationTitle').textContent=annotationEdit.kind==='lyrics'?uiText('Paroles synchronisées'):uiText('Accord');$('annotationText').value=item?.text||'';$('annotationStart').value=(item?.start??transport.position??0).toFixed(3);$('annotationEnd').value=(item?.end??Math.min(state.duration,(transport.position||0)+4)).toFixed(3);$('deleteAnnotation').hidden=!item;$('annotationEditor').showModal();$('annotationText').focus();}
$('annotationKind').onchange=renderAnnotations;$('addAnnotation').onclick=()=>openAnnotation();
$('annotationForm').onsubmit=e=>{e.preventDefault();send('annotation',{...annotationEdit,text:$('annotationText').value.trim(),start:Number($('annotationStart').value),end:Number($('annotationEnd').value)});$('annotationEditor').close();};
$('deleteAnnotation').onclick=()=>{send('annotation',{...annotationEdit,delete:true});$('annotationEditor').close();};
function annotationNeedsReview(item){return !item.manual&&(typeof item.timingReview==='boolean'?item.timingReview:typeof item.confidence==='number'&&item.confidence<.5);}
function renderAnnotations(){const list=$('annotations');list.replaceChildren();for(const item of state.project[$('annotationKind').value]||[]){const row=node('div','annotation-row');row.append(button(time(item.start,true)+' → '+time(item.end,true),()=>send('seek',{time:item.start})),node('span','annotation-text',item.text),node('small','',item.manual?uiText('Manuel'):item.sourceURL?(annotationNeedsReview(item)?uiText('Internet · calage incertain'):uiText('Internet · calage proposé')):annotationNeedsReview(item)?uiText('Auto · calage incertain'):'Auto'),button(uiText('Modifier'),()=>openAnnotation(item)));list.append(row);}if(!list.childElementCount)list.append(node('p','',uiText('Lance une analyse dans Préparer ou ajoute tes propres entrées.')));
}
function transposeChord(text,steps){if(!steps)return text;const names=['C','C#','D','D#','E','F','F#','G','G#','A','A#','B'];const semis={C:0,D:2,E:4,F:5,G:7,A:9,B:11};return text.replace(/(^|\/)([A-G])([#b]?)/g,(_,prefix,root,acc)=>prefix+names[(semis[root]+(acc==='#'?1:acc==='b'?-1:0)+Math.round(steps)+24)%12]);}
function chordLabel(text) {
 text=String(text).trim();
 if(/^(N|NC|N\.C\.|NO_CHORD)$/i.test(text))return 'N.C.';
 return text.replace(/:min(?=$|[^a-z])/g,'m').replace(/:maj(?=$|\/|\s)/g,'').replace(/:maj(?=\d)/g,'maj').replace(/:(dim|aug|sus|add|\d)/g,'$1');
}
function playingChord(text){return transposeChord(chordLabel(text),(transport.pitch||0)-(state.project.capo||0));}
function renderStage(){const p=state.project,s={...guideDefaults,...p.settings},at=transport.position||0,clock=musicalGrid(p),index=Math.floor(clock.coordinate(at)+1e-9),period=clock.at(index+1)-clock.at(index);
 const section=(p.sections||[]).find(v=>v.start<=at&&v.end>at),next=(p.sections||[]).find(v=>v.start>at+.03),lyric=(p.lyrics||[]).find(v=>v.start<=at&&v.end>at),nextLyric=(p.lyrics||[]).find(v=>v.start>at),chord=(p.chords||[]).find(v=>v.start<=at&&v.end>at);
 const barNumber=clock.barNumber(at)+1,meter=clock.meterAt(at),beatInBar=index-Math.round(clock.coordinate(clock.barAt(barNumber-1)));
 $('stageBeat').textContent=(barNumber>0?uiText('Mesure ')+barNumber:uiText('Levée'))+uiText(' · temps ')+(beatInBar+1)+' / '+meter;$('stageBPM').textContent=(60*pulseScale(p)/period*(transport.rate||1)).toFixed(1)+uiText(' BPM · noire');$('stageCount').textContent=transport.countRemaining?uiText('DÉPART DANS ')+transport.countRemaining:'';$('stageSection').textContent=section?.name||uiText('Prêt à jouer');$('stageChord').textContent=chord?playingChord(chord.text)+(p.capo?' · capo '+p.capo:''):'—';if(lyric?.words?.length){$('stageLyric').replaceChildren(...lyric.words.map(w=>node('span',at>=w.start&&at<w.end?'word-current':'',w.text+' ')));}else $('stageLyric').textContent=lyric?.text||'';$('stageNextLyric').textContent=nextLyric?.text||'';$('stageNext').textContent=next?uiText('ENSUITE · ')+next.name+uiText(' · dans ')+Math.ceil(clock.coordinate(next.start)-clock.coordinate(at))+uiText(' temps'):uiText('Fin du morceau');
 const grid=$('drumGrid');if(!(p.drumHits||[]).length){grid.replaceChildren();return;}const barIndex=index-beatInBar,barStart=clock.at(barIndex);const key=p.id+':'+state.revision+':'+barStart.toFixed(3);if(grid.dataset.key===key)return;grid.dataset.key=key;grid.replaceChildren();const steps=meter*4;for(const [pitch,label] of [[49,uiText('Cymbale')],[42,uiText('Charleston')],[45,'Tom'],[38,uiText('Caisse claire')],[36,uiText('Grosse caisse')]]){const row=node('div','drum-row');row.append(node('span','',label));for(let i=0;i<steps;i++){const start=clock.at(barIndex+i/4),active=p.drumHits.some(h=>h.pitch===pitch&&Math.abs(h.time-start)<period/8);const cell=button(active?'●':'·',()=>send('drumHit',{time:start,pitch,velocity:100,on:!active,tolerance:period/8}),'drum-cell'+(active?' hit':'')+(i%4===0?' beat':''));cell.title=label+' · '+time(start,true);cell.disabled=start<0||start>=state.duration;row.append(cell);}grid.append(row);}}
let selectedSetlist='';
function currentSetlist(){return (state.setlists||[]).find(v=>v.id===selectedSetlist);}
function putSetlist(item){send('setlist',item);}
$('setlistChoice').onchange=()=>{selectedSetlist=$('setlistChoice').value;renderSetlists();};
$('newSetlist').onclick=()=>{$('setlistName').focus();selectedSetlist='';$('setlistName').value='';renderSetlists();};
$('saveSetlist').onclick=()=>putSetlist({...currentSetlist(),name:$('setlistName').value.trim(),paths:currentSetlist()?.paths||[]});
function appendSetlist(path){const item=currentSetlist();if(!item){view('library');$('setlistName').focus();$('setlistName').placeholder=uiText('Nomme et enregistre ta setlist avant d’ajouter un morceau');return;}putSetlist({...item,paths:[...item.paths,path]});}
function renderSetlists(){const lists=state.setlists||[],choice=$('setlistChoice');if(!selectedSetlist&&lists.length&&document.activeElement!==$('setlistName'))selectedSetlist=lists.at(-1).id;choice.replaceChildren();const empty=node('option','',uiText('Nouvelle setlist'));empty.value='';choice.append(empty);for(const list of lists){const o=node('option','',list.name);o.value=list.id;choice.append(o);}choice.value=selectedSetlist;const item=currentSetlist();if(document.activeElement!==$('setlistName'))$('setlistName').value=item?.name||'';const rows=$('setlistSongs');rows.replaceChildren();for(const [index,path] of (item?.paths||[]).entries()){const song=(state.library||[]).find(p=>p.path===path),row=node('div','annotation-row');row.append(node('span','annotation-text',(index+1)+'. '+(song?.name||uiText('Fichier déplacé'))),button(uiText('Ouvrir'),()=>{send('library',{path});view('studio');}),button('↑',()=>{if(index===0)return;const paths=[...item.paths];[paths[index-1],paths[index]]=[paths[index],paths[index-1]];putSetlist({...item,paths});}),button('↓',()=>{if(index===item.paths.length-1)return;const paths=[...item.paths];[paths[index+1],paths[index]]=[paths[index],paths[index+1]];putSetlist({...item,paths});}),button(uiText('Retirer'),()=>putSetlist({...item,paths:item.paths.filter((_,i)=>i!==index)})));rows.append(row);}if(!rows.childElementCount)rows.append(node('p','',uiText('Ajoute des morceaux avec les boutons de la bibliothèque.')));}
document.addEventListener('DOMContentLoaded',()=>send('ready'),{once:true});
