'use strict';
// Preserve the shared Mac UI's message contract without exposing a network service.
window.chrome?.webview?.addEventListener('message', event => {
 if (window.studioReceive) window.studioReceive(event.data);
});
const pendingWindowsMessages=[];
let activeWindowsCommands=0;
function windowsBridgeIdle(){return pendingWindowsMessages.length===0 && activeWindowsCommands===0;}
function windowsPost(message){
 if(!window.pywebview?.api?.command){pendingWindowsMessages.push(message);return;}
 activeWindowsCommands++;
 Promise.resolve().then(()=>window.pywebview.api.command(message))
  .catch(error=>console.error('Native command failed',error))
  .finally(()=>{activeWindowsCommands--;});
}
window.webkit={messageHandlers:{studio:{postMessage:windowsPost}}};
window.addEventListener('pywebviewready',()=>{for(const message of pendingWindowsMessages.splice(0))windowsPost(message);});
window.addEventListener('DOMContentLoaded',()=>{
 const openRPP=document.createElement('button');openRPP.textContent=uiText('Importer REAPER');openRPP.onclick=()=>send('openRPP');document.querySelector('.header-actions').prepend(openRPP);
 const settings=document.querySelector('#view-settings');
 const heading=document.createElement('div');heading.className='page-heading';heading.innerHTML=uiMarkup('<div class="eyebrow">COMPOSANTS FACULTATIFS</div><h2>Analyses locales</h2><p>Installe tous les moteurs avec l’assistant, ou choisis un moteur ci-dessous.</p>');
 const cards=document.createElement('div');cards.className='cards';
 for(const [id,label,description] of [['stems',uiText('Séparer les stems'),uiText('Demucs · 4 ou 6 pistes, modèles téléchargés au premier usage.')],['creative',uiText('Chant principal et chœurs'),uiText('UVR Karaoke 2 · séparation locale du chant et des chœurs.')],['rhythm',uiText('Rythme avancé'),uiText('Beat This · temps et débuts de mesure ; installer les stems avant.')],['drumsep',uiText('Éléments de batterie'),uiText('DrumSep · 4 pistes ; installer les stems avant.')],['structure',uiText('Structure automatique'),uiText('SongFormer · plusieurs gigaoctets, licences affichées avant installation.')],['words',uiText('Paroles synchronisées'),uiText('Whisper · transcription et mots synchronisés.')],['chords',uiText('Accords'),uiText('Reconnaissance harmonique locale.')],['drums',uiText('Transcription batterie'),uiText('ADTOF · licence non commerciale présentée avant installation.')]]){
  const card=document.createElement('article'),title=document.createElement('h3'),text=document.createElement('p'),button=document.createElement('button');title.textContent=label;text.textContent=description;button.textContent=uiText('Installer / vérifier');button.dataset.engineInstall='';button.onclick=()=>send('installComponent',{component:id});card.append(title,text,button);cards.append(card);
 }
 const installAll=document.querySelector('[data-action="installAllEngines"]');
 heading.append(installAll);
 settings.prepend(heading,cards);

 for(const p of document.querySelectorAll('#view-settings p,#view-takes p,#view-prepare p,#view-prepare small'))p.textContent=p.textContent.replaceAll('du Mac','de Windows').replaceAll('macOS','Windows').replaceAll('ce Mac','ce PC');
 const modelsNote=[...document.querySelectorAll('#view-prepare small')].find(x=>x.textContent.includes(interfaceLanguage==='en'?'The models are installed':'modèles sont déjà'));if(modelsNote)modelsNote.textContent=uiText('Installe le moteur dans Réglages → Analyses locales avant le premier essai. La qualité et la durée du calcul dépendent du morceau et du PC.');
 const voice=document.querySelector('#setting-voice');if(voice){voice.value='Système';voice.parentElement.firstChild.textContent=uiText('Voix Windows installée (ou Système)');}
 const hint=[...document.querySelectorAll('#guideFields small')].find(x=>x.textContent.includes('Thomas'));if(hint)hint.textContent=uiText('Système sélectionne une voix locale Windows dans la langue choisie : français ou anglais. Les voix OneCore sont prioritaires. Un débit de 180 mots/minute convient aux annonces. Installe les langues manquantes avec Voix Windows dans Réglages.');
 const note=document.createElement('div');note.className='callout';note.innerHTML=uiMarkup('<strong>BandStudio · Windows 11</strong><p>La vitesse et la tonalité sont préparées dans des fichiers temporaires : le changement peut prendre un instant. Les voix et le décompte gardent leur hauteur. La sortie utilise le périphérique par défaut de Windows. Aucun compte n’est nécessaire.</p>');
 const voiceSettings=document.createElement('button');voiceSettings.textContent=uiText('Voix Windows · installer Français / Anglais');voiceSettings.onclick=()=>send('voiceSettings');note.append(voiceSettings);
 document.querySelector('#view-settings').append(note);
});
