"""Audio placements and portable exchange, using real files rather than UI labels."""
import importlib.util
import json
import os
import sys
from pathlib import Path
import shutil
import subprocess

import numpy as np
import pytest
import soundfile as sf

ROOT=Path(__file__).resolve().parents[1]
ENGINE=Path(os.environ.get('BANDSTUDIO_TEST_ENGINE',str(ROOT/'desktop-build/standalone/Engine')))
sys.path.insert(0,str(ROOT/'desktop/studio'))
from platform_tools import executable
spec=importlib.util.spec_from_file_location('studio_services',ROOT/'desktop/studio/services.py')
services=importlib.util.module_from_spec(spec);spec.loader.exec_module(services)


def project(tmp_path):
    settings=dict(clickEnabled=True,clickGain=.45,clickPan=-1,subdivision=2,beatsPerBar=4,firstBeat=0,
                  gridMode='fixed',manualBPM=120,countBars=2,countClick=True,countVoice=True,countGain=.8,countPan=0,
                  countEveryLoop=True,countOnSeek=True,callsEnabled=True,callsGain=.9,callsPan=1,leadBeats=8,
                  voice='Thomas',language='fr',speechRate=210,speakCues=True,regionCountEnabled=True,regionCountBeats=4,
                  exportGuides=True,exportCount=True,loopStep=.05,loopEvery=4,loopMaxRate=1)
    (tmp_path/'Audio').mkdir(exist_ok=True)
    x=(.1*np.sin(np.arange(12*44100)/44100*2*np.pi*440)).astype('float32')
    sf.write(tmp_path/'Audio/source.wav',np.column_stack([x,x]),44100,subtype='FLOAT')
    tracks=[dict(id='source',name='Original "test"',file='Audio/source.wav',role='source',duration=12,offset=0,gain=.8,pan=0,muted=False,solo=False,peaks=[.1]*720)]
    return dict(version=1,id='fixture',name='Morceau test',tracks=tracks,sections=[dict(id='intro',name='Intro',start=0,end=8,locked=True,origin='manual'),dict(id='chorus',name='Refrain',start=8,end=12,locked=True,origin='manual')],
                cues=[dict(id='stop',time=11,name='Stop')],settings=settings,bpm=90,beats=[],notes='',guideFiles={},guideKey='',lyrics=[],chords=[],drumHits=[],key='',sourceURL='',_root=str(tmp_path))


def generate(p,root,monkeypatch):
    def voice(text,folder,settings):
        # A known audible signal lets us verify exact placement and trimming.
        target=folder/(str(abs(hash(text)))+'.wav')
        x=np.full((int(44100*.12),2),.25,dtype='float32');sf.write(target,x,44100,subtype='FLOAT');return target
    monkeypatch.setattr(services,'voice_wav',voice)
    snapshot=root/'snapshot.json';snapshot.write_text(json.dumps(p))
    folder=root/'generated';folder.mkdir(exist_ok=True)
    services.guides(snapshot,folder/'result.json')
    result=json.loads((folder/'result.json').read_text())
    p['guideFiles']={key:str(Path(path).relative_to(root)) for key,path in result['files'].items()}
    for key,role in [('click','guide_click'),('calls','guide_voice'),('cues','guide_cue'),('counts','guide_count')]:
        p['tracks'].append(dict(id=key,name=key,file=p['guideFiles'][key],role=role,duration=12,offset=0,gain=1,pan=0,muted=False,solo=False,peaks=[]))
    return result


def test_guides_have_audible_calls_counts_and_exact_subdivision(tmp_path,monkeypatch):
    p=project(tmp_path);result=generate(p,tmp_path,monkeypatch)
    click,sr=sf.read(result['files']['click']);calls,_=sf.read(result['files']['calls']);counts,_=sf.read(result['files']['counts'])
    assert sr==44100 and click.shape==(12*sr,2)
    assert result['beats'][1]==.5 # fixed setting must win over the detected BPM=90
    assert np.max(np.abs(click[int(.25*sr):int(.28*sr)]))>.1
    assert np.max(np.abs(click[int(.29*sr):int(.45*sr)]))==0
    assert [(e['time'],e['target']) for e in result['events']]==[(4,8),(5.5,11)]
    assert calls[int(4*sr),0]==pytest.approx(.25)
    cues,_=sf.read(result['files']['cues'])
    assert cues[int(5.5*sr),0]==pytest.approx(.25)
    assert np.max(np.abs(cues[int(6*sr):int(8*sr)]))==0 # Spoken count remains intelligible.
    assert calls[int(7*sr),0]==0 and cues[int(4*sr),0]==0
    for at in [6,6.5,7,7.5]:assert np.max(np.abs(counts[int(at*sr):int((at+.1)*sr)]))>.2
    assert np.max(np.abs(counts[:int(6*sr)]))==0
    assert np.max(np.abs(counts[int(8*sr):]))==0


def test_variable_grid_anticipation_and_manual_first_beat():
    beats=[0,.5,1,1.6,2.2,2.8,3.5]
    assert services.before_beat(3.6,4,beats,120)==pytest.approx(1.)
    assert services.before_beat(.5,4,beats,120)==pytest.approx(-1.5)
    assert services.before_beat(15,4,beats,120)==pytest.approx(13)


def test_speech_cache_reuses_exact_pcm_and_rebuilds_changed_or_damaged_clips(tmp_path,monkeypatch):
    settings=dict(language='fr',voice='Thomas',speechRate=210);calls=[]
    def synthesize(text,folder,settings):
        calls.append((text,settings.copy()));path=folder/'new.wav'
        sf.write(path,np.full((4410,2),.2,dtype='float32'),44100,subtype='FLOAT');return path
    monkeypatch.setattr(services,'voice_wav',synthesize)
    folders=[tmp_path/str(i) for i in range(5)]
    for folder in folders:folder.mkdir()
    first=services.reusable_voice('Couplet',folders[0],settings,tmp_path)
    second=services.reusable_voice('Couplet',folders[1],settings,tmp_path)
    assert second.parent==folders[1] and second.read_bytes()==first.read_bytes()
    assert len(calls)==1
    services.reusable_voice('Couplet',folders[2],{**settings,'speechRate':180},tmp_path)
    assert len(calls)==2
    cached=tmp_path/'Cache/guide-voices'/(services.voice_key('Couplet',settings)+'.wav')
    cached.write_bytes(b'partial write')
    services.reusable_voice('Couplet',folders[3],settings,tmp_path)
    assert len(calls)==3 and sf.info(cached).frames==4410
    services.reusable_voice('Refrain',folders[4],settings,tmp_path)
    assert len(calls)==4


@pytest.mark.parametrize('lead', [0, 2, 8])
def test_calls_and_cues_anticipate_on_pulses_without_moving_offbeat_targets(tmp_path,monkeypatch,lead):
    p=project(tmp_path)
    p['beats']=[0,.52,1.03,1.55,2.1,2.65,3.2,3.75,4.31,4.86,5.42,5.99,6.55,7.10,7.64,8.2,8.75,9.3,9.85,10.4,10.95,11.5]
    p['settings'].update(gridMode='detected',leadBeats=lead,regionCountEnabled=False)
    p['sections']=[dict(id='verse',name='Couplet',start=8.07,end=12)]
    p['cues']=[dict(id='pickup',name='Reprise',time=10.12)]
    result=generate(p,tmp_path,monkeypatch)
    for event,key in zip(result['events'],['calls','cues']):
        assert event['target'] in (8.07,10.12)
        assert event['time'] in result['beats'] if lead else event['time']==event['target']
        wave,sr=sf.read(result['files'][key])
        assert wave[round(event['time']*sr),0]==pytest.approx(.25)
    assert p['sections'][0]['start']==8.07 and p['cues'][0]['time']==10.12


def test_announcement_clears_spoken_count_by_whole_beats(tmp_path,monkeypatch):
    p=project(tmp_path);p['settings']['leadBeats']=0
    result=generate(p,tmp_path,monkeypatch)
    event=next(e for e in result['events'] if e['target']==8)
    assert event['time']==5.5
    assert event['time']+.12+.05<=6


def test_pickup_count_clicks_keep_the_metronome_bar_accent(tmp_path,monkeypatch):
    p=project(tmp_path);p['settings'].update(countVoice=False,subdivision=1)
    p['sections']=[dict(id='pickup',name='Reprise',start=8.9,end=12)]
    result=generate(p,tmp_path,monkeypatch)
    click,sr=sf.read(result['files']['click']);counts,_=sf.read(result['files']['counts'])
    assert result['countEvents'][0]['time']==7
    for event in result['countEvents']:
        start=round(event['time']*sr);stop=start+int(sr*.035)
        # Same waveform and bar accent, even though the first spoken number
        # falls on beat three and the actual downbeat is two clicks later.
        np.testing.assert_allclose(counts[start:stop],click[start:stop]*(.65/.8),atol=1e-7)


@pytest.mark.parametrize('target,grid,expected',[
    (8.13,[],[6,6.5,7,7.5]),
    (7.88,[],[6,6.5,7,7.5]),
    (8,[],[6,6.5,7,7.5]),
    (8.07,[0,.52,1.03,1.55,2.1,2.65,3.2,3.75,4.31,4.86,5.42,5.99,6.55,7.10,7.64,8.2,8.75,9.3,9.85,10.4,10.95,11.5],
     [5.99,6.55,7.10,7.64]),
])
def test_offbeat_region_counts_land_on_audible_metronome_clicks(tmp_path,monkeypatch,target,grid,expected):
    p=project(tmp_path);p['sections']=[dict(id='region',name='Refrain',start=target,end=12,locked=True,origin='manual')]
    p['beats']=grid;p['settings'].update(gridMode='detected' if grid else 'fixed',countClick=False,leadBeats=0)
    result=generate(p,tmp_path,monkeypatch)
    click,sr=sf.read(result['files']['click']);counts,_=sf.read(result['files']['counts'])
    assert [x['time'] for x in result['countEvents']]==pytest.approx(expected)
    assert [x['number'] for x in result['countEvents']]==[1,2,3,4]
    starts=np.flatnonzero(np.diff(np.r_[False,counts[:,0]>.1].astype(int))==1)
    assert list(starts)==[round(at*sr) for at in expected]
    for at in starts:
        assert np.max(np.abs(click[at:at+100]))>.2
        assert np.max(np.abs(counts[max(0,at-100):at]))==0
    assert np.max(np.abs(counts[round(target*sr):]))==0
    assert result['events'][0]['time']+.12<=expected[0]-.049
    assert p['sections'][0]['start']==target # Do not move manual or estimated region boundaries.


def test_region_count_uses_only_available_beats_and_keeps_number_order():
    assert services.region_count_beats(0,4,[0,.5,1])==[]
    assert [(e['number'],e['time']) for e in services.region_count_beats(1,4,[0,.5,1])]==[(3,0),(4,.5)]
    assert services.region_count_beats(10,4,[0,.5,1])==[] # No fabricated count after detection stops.


def test_manual_downbeat_accent_uses_the_chosen_beat_without_moving_pulses(tmp_path,monkeypatch):
    p=project(tmp_path);p['bpm']=120;p['beats']=[1+i*.5 for i in range(20)]
    p['settings'].update(gridMode='detected',firstBeat=6.5,subdivision=1)
    result=generate(p,tmp_path,monkeypatch);click,sr=sf.read(result['files']['click'])
    assert result['beats']==[i*.5 for i in range(24)]
    assert p['beats']==[1+i*.5 for i in range(20)]
    for i,beat in enumerate(p['beats']):
        at=round(beat*sr);pulse=click[at:at+int(sr*.035),0];t=np.arange(len(pulse))/sr
        low=abs(np.sum(pulse*np.exp(-2j*np.pi*1100*t)))
        high=abs(np.sum(pulse*np.exp(-2j*np.pi*1760*t)))
        assert (high>low*5) if i%4==3 else (low>high*5)


def test_portable_reaper_export_keeps_counts_regions_pan_and_original_mute(tmp_path,monkeypatch):
    p=project(tmp_path);generate(p,tmp_path,monkeypatch)
    p['tracks'].append({**p['tracks'][0],'id':'drums','role':'drums','name':'Batterie','solo':True})
    snapshot=tmp_path/'snapshot.json';snapshot.write_text(json.dumps(p));out=tmp_path/'result.json'
    services.export_reaper(snapshot,out)
    result=json.loads(out.read_text());rpp=Path(result['path']);text=rpp.read_text()
    assert result['preroll']==4
    assert 'TEMPO 120 4 4' in text
    assert 'MARKER 2 12.000000000 "Refrain" 1' in text
    assert 'MARKER 3 15.000000000 "Stop" 0' in text
    assert 'MUTESOLO 1 0 0' in text
    assert 'VOLPAN 0.90000000 1.00000000' in text
    assert 'Annonce de départ' in text
    assert str(tmp_path) not in text
    for line in text.splitlines():
        if line.strip().startswith('FILE '):assert (rpp.parent/line.strip()[6:-1]).is_file()
    count,sr=sf.read(rpp.parent/'Audio/count-in.wav');assert len(count)==4*sr
    assert np.max(np.abs(count[int(2*sr):]))>.2


def test_link_import_is_not_available():
    assert not hasattr(services,'checked_url') and not hasattr(services,'import_link')


@pytest.mark.parametrize('extension,codec',[('mp3','libmp3lame'),('flac','flac'),('ogg','libvorbis'),('opus','libopus'),('wma','wmav2'),('aiff','pcm_s16be'),('m4a','aac'),('mkv','flac')])
def test_ffmpeg_import_real_audio_formats(tmp_path,extension,codec):
    ffmpeg=executable(ENGINE,'ffmpeg')
    if not ffmpeg.exists():pytest.skip('Prepared local engine required')
    src=tmp_path/('audio.'+extension);dest=tmp_path/'decoded.wav'
    services.run([ffmpeg,'-hide_banner','-loglevel','error','-f','lavfi','-i','sine=frequency=440:duration=0.4','-c:a',codec,src])
    services.decode(src,dest,ENGINE)
    x,sr=sf.read(dest);assert sr==44100 and x.shape[1]==2
    assert .35<len(x)/sr<.6 and np.max(np.abs(x))>.03


def test_export_midi_real_smf_header_and_drum_channel(tmp_path):
    path=tmp_path/'drums.mid';services.export_midi({'drumHits':[dict(time=1,pitch=36,velocity=110)]},path)
    data=path.read_bytes();assert data[:4]==b'MThd' and data[14:18]==b'MTrk'
    assert b'\x99\x24\x6e' in data and data.endswith(b'\xff\x2f\x00')


def test_reaper_audio_region_count_roundtrip(tmp_path,monkeypatch):
    if not (executable(ENGINE,'ffmpeg')).exists():pytest.skip('Prepared engine required')
    p=project(tmp_path);generate(p,tmp_path,monkeypatch)
    p['lyrics']=[dict(id='line',start=1,end=2,text='Hello',manual=True)]
    snapshot=tmp_path/'snapshot.json';snapshot.write_text(json.dumps(p))
    services.export_reaper(snapshot,tmp_path/'export.json')
    rpp=Path(json.loads((tmp_path/'export.json').read_text())['path'])
    output=tmp_path/'import/result.json';services.import_reaper(rpp,output,ENGINE,snapshot)
    imported=json.loads((Path(json.loads(output.read_text())['project'])/'project.json').read_text())
    assert imported['tracks'][0]['offset']==4
    assert imported['tracks'][0]['duration']==pytest.approx(12,abs=.001)
    assert [(x['name'],x['start'],x['end']) for x in imported['sections']]==[('Intro',4,12),('Refrain',12,16)]
    assert imported['cues'][0]['time']==15
    assert imported['settings']['countBars']==0
    assert imported['settings']['manualBPM']==120
    assert imported['lyrics'][0]['start']==5 and imported['lyrics'][0]['manual'] is True


@pytest.mark.parametrize('count',[False,True])
@pytest.mark.parametrize('compound',[False,True])
def test_reaper_roundtrip_keeps_variable_clock_phase_and_pickup(tmp_path,count,compound):
    from musical_timing import BeatClock
    p=project(tmp_path)
    p.update(beats=[.38,.98,1.61,2.25,2.92,3.6,4.29,5.01,5.74,6.48,7.23,8.,8.78,9.57,10.37,11.18],gridLocked=True)
    p['settings'].update(gridMode='detected',firstBeat=1.61,exportCount=count,exportGuides=False,
                         pulseUnit='dottedQuarter' if compound else 'quarter',beatsPerBar=2 if compound else 4)
    clock=BeatClock(p);snapshot=tmp_path/'snapshot.json';snapshot.write_text(json.dumps(p))
    services.export_reaper(snapshot,tmp_path/'export.json')
    exported=json.loads((tmp_path/'export.json').read_text());shift=exported['preroll']
    out=tmp_path/'import/result.json';services.import_reaper(exported['path'],out,ENGINE,snapshot)
    imported=json.loads((Path(json.loads(out.read_text())['project'])/'project.json').read_text())
    restored=BeatClock(imported)
    assert imported['tracks'][0]['offset']==pytest.approx(shift,abs=1e-8)
    assert imported['settings']['firstBeat']==pytest.approx(clock.at(0)+shift)
    assert imported['beats']==pytest.approx([t+shift for t in clock.beats])
    # A count-in adds complete bars before the original, without changing phase.
    offset=restored.coordinate(clock.at(0)+shift)
    assert offset%clock.meter==pytest.approx(0,abs=1e-8)
    for at in clock.beats:
        assert restored.coordinate(at+shift)-offset==pytest.approx(clock.coordinate(at),abs=1e-7)


def test_reaper_import_keeps_source_offset_and_item_rate(tmp_path):
    if not (executable(ENGINE,'ffmpeg')).exists():pytest.skip('Prepared engine required')
    p=project(tmp_path);snapshot=tmp_path/'snapshot.json';snapshot.write_text(json.dumps(p))
    rpp=tmp_path/'offset.rpp';rpp.write_text('''<REAPER_PROJECT 0.1 7.0 1
 TEMPO 96 4 4
 <TRACK
 NAME "Batterie"
 VOLPAN 0.7 -0.5
 MUTESOLO 0 0 0
 <ITEM
 POSITION 1.25
 SOFFS 2
 LENGTH 3
 PLAYRATE 0.75 1 0 -1 0
 <SOURCE WAVE
 FILE "Audio/source.wav"
 >
 >
 >
>
''')
    output=tmp_path/'import/result.json';services.import_reaper(rpp,output,ENGINE,snapshot)
    root=Path(json.loads(output.read_text())['project']);track=json.loads((root/'project.json').read_text())['tracks'][0]
    assert track['offset']==1.25 and track['duration']==pytest.approx(3,abs=.01)
    assert track['role']=='drums' and track['pan']==-.5 and track['gain']==.7
    x,sr=sf.read(root/track['file']);window=x[int(sr):int(2*sr),0];freq=np.argmax(abs(np.fft.rfft(window)))
    assert abs(freq-440)<=2 # slowdown preserves pitch


def test_announcement_language_keeps_custom_text_and_translates_section_names():
    assert services.announcement_text({'name':'Refrain 2'},'en')=='chorus 2'
    assert services.announcement_text({'name':'Verse 3'},'fr')=='couplet 3'
    assert services.announcement_text({'name':'Refrain','callText':'Guitar solo'},'en')=='Guitar solo'
    assert services.announcement_text({'name':'Solo de Léa'},'en')=='Solo de Léa'


def test_voice_cache_separates_languages_and_normalizes(tmp_path,monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(services,'os',SimpleNamespace(name='posix'))
    def synth(argv,**kwargs):
        dest=Path(argv[argv.index('-o')+1]);x=np.sin(np.arange(6000)*.1)*.05;sf.write(dest,x,22050,format='AIFF')
    monkeypatch.setattr(services,'run',synth)
    settings=dict(voice='Test',speechRate=180,language='fr')
    first=services.voice_wav('Intro',tmp_path,settings)
    second=services.voice_wav('Intro',tmp_path,{**settings,'language':'en'})
    assert first!=second and first.is_file() and second.is_file()
    data,sr=sf.read(first);assert sr==44100 and data.shape[1]==2 and np.max(abs(data))==pytest.approx(.9,abs=.001)
    assert np.max(abs(data[[0,-1]]))==0


def test_voice_keeps_quiet_initial_syllable_and_tail(tmp_path,monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(services,'os',SimpleNamespace(name='posix'))
    sr=44100
    # A quiet nasal onset preceding a louder vowel reproduced the clipped intro.
    quiet=.004*np.sin(np.arange(round(.06*sr))*2*np.pi*220/sr)
    loud=.5*np.sin(np.arange(round(.3*sr))*2*np.pi*440/sr)
    raw=np.concatenate([np.zeros(round(.1*sr)),quiet,loud,quiet,np.zeros(round(.1*sr))])
    def synth(argv,**kwargs):
        sf.write(Path(argv[argv.index('-o')+1]),raw,sr,format='AIFF',subtype='PCM_24')
    monkeypatch.setattr(services,'run',synth)
    result=services.voice_wav('Introduction',tmp_path,dict(voice='Test',speechRate=180,language='fr'))
    data,rate=sf.read(result)
    assert rate==sr and len(data)>round(.49*sr)
    # Both low-level phonemes survive, instead of beginning on the loud vowel.
    assert .005<np.max(abs(data[round(.04*sr):round(.07*sr),0]))<.01
    assert .005<np.max(abs(data[round(.40*sr):round(.43*sr),0]))<.01


def import_roundtrip(snapshot, rpp, output):
    services.import_reaper(rpp, output, ENGINE, snapshot)
    return json.loads((Path(json.loads(output.read_text())['project'])/'project.json').read_text())


@pytest.mark.parametrize('language', ['fr', 'en'])
@pytest.mark.parametrize('edited', [False, True])
def test_roundtrip_excludes_generated_guides_but_keeps_music_named_click(tmp_path, monkeypatch, language, edited):
    monkeypatch.setenv('BANDSTUDIO_UI_LANGUAGE', language)
    p=project(tmp_path)
    p['tracks'].append({**p['tracks'][0],'id':'percussion-click','name':'Click','role':'other'})
    generate(p,tmp_path,monkeypatch)
    labels = {
        'fr': ('Métronome','Appels de régions','Cues','Décompte des régions'),
        'en': ('Metronome','Region announcements','Cues','Region count-in'),
    }[language]
    for track,label in zip(p['tracks'][2:],labels):
        track['name']=label
    p['lyrics']=[dict(id='text',start=2,end=3,text='Montée',manual=True)]
    snapshot=tmp_path/'snapshot.json';snapshot.write_text(json.dumps(p))
    services.export_reaper(snapshot,tmp_path/'export.json')
    rpp=Path(json.loads((tmp_path/'export.json').read_text())['path'])
    if edited:
        data=rpp.read_text().replace('NAME "'+labels[0]+'"','NAME "Renommé dans REAPER"')
        data=data.replace('"Refrain"','"Refrain revu"')
        rpp.write_text(data)
    before=rpp.read_bytes()
    restored=import_roundtrip(snapshot,rpp,tmp_path/'import/result.json')
    assert [t['name'] for t in restored['tracks']]==["Original 'test'",'Click']
    assert bool(restored['lyrics'])== (not edited)
    assert [r['name'] for r in restored['sections']]==['Intro','Refrain revu' if edited else 'Refrain']
    assert rpp.read_bytes()==before


@pytest.mark.parametrize('count', [False, True])
def test_roundtrip_restores_manual_meter_edit_and_its_click_accents(tmp_path, monkeypatch, count):
    from musical_timing import BeatClock
    p=project(tmp_path)
    p.update(beats=[i*.5 for i in range(24)],gridLocked=True,bpm=120,meterChanges=[dict(time=6.,meter=3)])
    p['settings'].update(gridMode='detected',exportCount=count,countVoice=False,subdivision=1)
    generate(p,tmp_path,monkeypatch)
    snapshot=tmp_path/'snapshot.json';snapshot.write_text(json.dumps(p))
    services.export_reaper(snapshot,tmp_path/'export.json')
    data=json.loads((tmp_path/'export.json').read_text());shift=data['preroll'];rpp=Path(data['path'])
    imported=import_roundtrip(snapshot,rpp,tmp_path/'import/result.json')
    assert imported['meterChanges']==[dict(time=6+shift,meter=3)]
    before=BeatClock(p);after=BeatClock(imported)
    assert after.beats[0]==0.
    assert after.beats[-1]==pytest.approx(11.5+shift)
    assert len(after.beats)==len(before.beats)+round(shift/.5)
    assert all(after.bar_phase(t+shift)==before.bar_phase(t) for t in before.beats)
    guides_out=tmp_path/'regenerated';guides_out.mkdir()
    imported_save=guides_out/'project.json';imported_save.write_text(json.dumps(imported))
    services.guides(imported_save,guides_out/'guides.json',include_announcements=False)
    y,sr=sf.read(guides_out/'click.wav')
    assert np.max(np.abs(y[:sr//40,0]))>.3
    for time in (6.,7.5,9.,10.5):
        start=round((time+shift)*sr)
        chunk=y[start:start+int(sr*.035),0]
        t=np.arange(len(chunk))/sr
        np.testing.assert_allclose(chunk,.8*np.sin(2*np.pi*1760*t)*np.exp(-130*t),atol=1e-7)


def test_same_export_with_replaced_click_wav_keeps_the_replacement(tmp_path, monkeypatch):
    p=project(tmp_path);generate(p,tmp_path,monkeypatch)
    snapshot=tmp_path/'snapshot.json';snapshot.write_text(json.dumps(p))
    services.export_reaper(snapshot,tmp_path/'export.json')
    rpp=Path(json.loads((tmp_path/'export.json').read_text())['path'])
    meta=json.loads((rpp.parent/'bandstudio-project.json').read_text())
    name=next(k for k,v in meta['trackRoles'].items() if v=='guide_click')
    replacement=(.1*np.sin(np.arange(12*44100)*2*np.pi*784/44100)).astype('float32')
    sf.write(rpp.parent/'Audio'/name,replacement,44100,subtype='FLOAT')
    resto=import_roundtrip(snapshot,rpp,tmp_path/'import/result.json')
    changed=next(t for t in resto['tracks'] if t['name']=='click')
    pcm,sr=sf.read(tmp_path/'import/Imported.bandstudio'/changed['file'])
    window=pcm[5*sr:6*sr,0]
    assert np.argmax(abs(np.fft.rfft(window)))==784


def test_external_project_keeps_musical_tracks_named_cues_or_click(tmp_path):
    p=project(tmp_path)
    snapshot=tmp_path/'snapshot.json';snapshot.write_text(json.dumps(p))
    rpp=tmp_path/'external.rpp'
    rpp.write_text('<REAPER_PROJECT 0.1 7.0 1\n' + ''.join(
        f' <TRACK\n NAME "{name}"\n <ITEM\n LENGTH 1\n <SOURCE WAVE\n FILE "Audio/source.wav"\n >\n >\n >\n'
        for name in ('Cues','Click')) + '>\n')
    imported=import_roundtrip(snapshot,rpp,tmp_path/'import/result.json')
    assert [t['name'] for t in imported['tracks']]==['Cues','Click']


def test_roundtrip_does_not_restore_stale_meter_after_reaper_tempo_change(tmp_path, monkeypatch):
    p=project(tmp_path)
    p.update(beats=[i*.5 for i in range(24)],gridLocked=True,bpm=120,meterChanges=[dict(time=6.,meter=3)])
    p['settings'].update(gridMode='detected',exportCount=False,countVoice=False)
    generate(p,tmp_path,monkeypatch)
    snapshot=tmp_path/'snapshot.json';snapshot.write_text(json.dumps(p))
    services.export_reaper(snapshot,tmp_path/'export.json')
    rpp=Path(json.loads((tmp_path/'export.json').read_text())['path'])
    data=rpp.read_text();updated=data.replace('PT 6.000000000000 120.000000000000','PT 6.000000000000 100.000000000000')
    assert data!=updated
    rpp.write_text(updated)
    restored=import_roundtrip(snapshot,rpp,tmp_path/'import/result.json')
    assert not restored.get('meterChanges')
    assert any(abs(b-6.6)<1e-6 for b in restored['beats'])


def test_low_disk_guides_fail_before_writing_without_losing_previous_output(tmp_path, monkeypatch):
    from types import SimpleNamespace
    p=project(tmp_path)
    p['settings']['countVoice']=False
    snapshot=tmp_path/'snapshot.json';snapshot.write_text(json.dumps(p))
    output=tmp_path/'guide.json';output.write_bytes(b'old manifest')
    existing=tmp_path/'click.wav';existing.write_bytes(b'previous guide')
    monkeypatch.setattr(services.shutil,'disk_usage',lambda folder:SimpleNamespace(free=1))
    with pytest.raises(ValueError,match='Espace disque|disk space'):
        services.guides(snapshot,output,include_announcements=False)
    assert output.read_bytes()==b'old manifest'
    assert existing.read_bytes()==b'previous guide'
    assert not list(tmp_path.glob('.guides-*'))


def test_disk_fills_after_first_guide_and_keeps_old_generation(tmp_path, monkeypatch):
    import errno
    p=project(tmp_path);p['settings']['countVoice']=False
    snapshot=tmp_path/'snapshot.json';snapshot.write_text(json.dumps(p))
    output=tmp_path/'guide.json'
    services.guides(snapshot,output,include_announcements=False)
    previous={f.name:f.read_bytes() for f in [output,*tmp_path.glob('*.wav')]}
    original=services._GuideTimeline.save
    written=[]
    def disk_fills(self, path):
        written.append(path.name)
        if path.name=='calls.wav':
            path.write_bytes(b'partial')
            raise OSError(errno.ENOSPC,'simulated late write failure')
        original(self,path)
    monkeypatch.setattr(services._GuideTimeline,'save',disk_fills)
    p['settings']['firstBeat']=.125
    snapshot.write_text(json.dumps(p))
    with pytest.raises(ValueError,match='Espace disque|disk space'):
        services.guides(snapshot,output,include_announcements=False)
    assert written==['click.wav','calls.wav']
    assert all((tmp_path/f).read_bytes()==value for f,value in previous.items())
    assert not list(tmp_path.glob('.guides-*'))


def test_export_click_disk_failure_never_publishes_replacement(tmp_path, monkeypatch):
    import errno
    from musical_timing import BeatClock
    p=project(tmp_path);target=tmp_path/'click.wav'
    target.write_bytes(b'valid previous file')
    def fail(self,path):
        path.write_bytes(b'partial')
        raise OSError(errno.ENOSPC,'simulated disk full')
    monkeypatch.setattr(services._GuideTimeline,'save',fail)
    with pytest.raises(ValueError,match='Espace disque|disk space'):
        services.render_export_metronome(BeatClock(p),1,target)
    assert target.read_bytes()==b'valid previous file'
    assert not list(tmp_path.glob('.click-*'))
