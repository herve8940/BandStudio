"""Downloaded runtime recovery: only verified bundled libraries may be unblocked."""
import hashlib
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'desktop/studio'))
from windows.startup import MANIFEST, StartupError, unblock_bundled_libraries

DLL = 'Lib/site-packages/pythonnet/runtime/Python.Runtime.dll'
ZONE = b'[ZoneTransfer]\r\nZoneId=3\r\n'


def runtime(tmp_path):
    engine=tmp_path/'BandStudio é avec espaces/engine'
    dll=engine/'python'/DLL;dll.parent.mkdir(parents=True)
    dll.write_bytes(b'verified library from build')
    manifest=engine/'python'/MANIFEST
    value={'schema':1,'libraries':[{'path':DLL,'sha256':hashlib.sha256(dll.read_bytes()).hexdigest()}]}
    manifest.write_text(json.dumps(value),encoding='utf-8')
    stream=Path(str(dll)+':Zone.Identifier');stream.write_bytes(ZONE)
    return engine,dll,manifest,value,stream


def test_verified_library_unblocks_without_touching_user_files_and_restart_is_idempotent(tmp_path):
    engine,dll,manifest,value,stream=runtime(tmp_path)
    unrelated=engine/'python/unlisted.dll';unrelated.write_bytes(b'user library')
    unrelated_stream=Path(str(unrelated)+':Zone.Identifier');unrelated_stream.write_bytes(ZONE)
    result=unblock_bundled_libraries(engine)
    assert result=={'manifest':'verified','checked':1,'unblocked':1}
    assert dll.read_bytes()==b'verified library from build' and not stream.exists()
    assert unrelated_stream.read_bytes()==ZONE
    assert unblock_bundled_libraries(engine)['unblocked']==0


def test_tampered_library_is_not_unblocked(tmp_path):
    engine,dll,manifest,value,stream=runtime(tmp_path)
    dll.write_bytes(b'changed after packaging')
    # Truncating the unnamed stream can clear ADS on Windows; mark the changed
    # file again so this actually exercises a tampered, downloaded library.
    stream.write_bytes(ZONE)
    with pytest.raises(StartupError,match='modifiée'):unblock_bundled_libraries(engine)
    assert stream.read_bytes()==ZONE


@pytest.mark.parametrize('path',['../outside.dll','/outside.dll','C:/outside.dll','Lib/../outside.dll','Lib\\outside.dll','Lib/outside.dll:other','Lib/part./outside.dll','Lib/start.py'])
def test_manifest_cannot_unblock_paths_outside_approved_runtime(tmp_path,path):
    engine,dll,manifest,value,stream=runtime(tmp_path)
    value['libraries'].append({'path':path,'sha256':'0'*64})
    manifest.write_text(json.dumps(value))
    with pytest.raises(StartupError):unblock_bundled_libraries(engine)
    assert stream.read_bytes()==ZONE


def test_manifest_cannot_follow_symlink_outside_runtime(tmp_path):
    engine,dll,manifest,value,stream=runtime(tmp_path)
    external=tmp_path/'outside.dll';external.write_bytes(b'external')
    link=engine/'python/link.dll'
    try:link.symlink_to(external)
    except OSError:pytest.skip('Symlink creation needs Windows developer mode')
    value['libraries'].append({'path':'link.dll','sha256':hashlib.sha256(external.read_bytes()).hexdigest()})
    manifest.write_text(json.dumps(value))
    with pytest.raises(StartupError):unblock_bundled_libraries(engine)
    assert stream.read_bytes()==ZONE


def test_read_only_runtime_gives_actionable_error(tmp_path,monkeypatch):
    engine,dll,manifest,value,stream=runtime(tmp_path)
    original=Path.unlink
    def denied(path,*args,**kwargs):
        if str(path).endswith(':Zone.Identifier'):raise PermissionError('read only')
        return original(path,*args,**kwargs)
    monkeypatch.setattr(Path,'unlink',denied)
    with pytest.raises(StartupError,match='nouveau dossier accessible en écriture'):unblock_bundled_libraries(engine)
    assert stream.read_bytes()==ZONE


def test_old_runtime_without_inventory_is_left_untouched(tmp_path):
    engine,dll,manifest,value,stream=runtime(tmp_path)
    manifest.unlink()
    assert unblock_bundled_libraries(engine)=={'manifest':'absent','checked':0,'unblocked':0}
    assert stream.read_bytes()==ZONE


def test_interface_preference_and_worker_language_are_independent_of_song(tmp_path, monkeypatch):
    import ui_language
    from windows import project
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path))
    ui_language.save_language('en')
    assert ui_language.startup_language() == 'en'
    monkeypatch.setenv(ui_language.ENVIRONMENT_KEY, 'en')
    song = project.fresh('Mes morceaux')
    assert song['name'] == 'Mes morceaux'
    song['settings']['language'] = 'fr'
    with pytest.raises(ValueError, match='Whole number|capo position'):
        project.validate({**song, 'capo': 1.5})
    ui_language.save_language('fr')
    assert ui_language.startup_language() == 'fr'
    assert song['settings']['language'] == 'fr'
    with pytest.raises(ValueError):
        ui_language.save_language('invalid')
    assert ui_language.startup_language() == 'fr'

@pytest.mark.parametrize('name', [
    'Rar$EXa24992.42253.rartemp', '7zOaB24.tmp', '12345678-abcd-4321-9876-123456789012_BandStudio.zip.a12',
])
def test_archive_viewer_requires_permanent_extraction(tmp_path, name):
    from windows.startup import archive_preview
    assert archive_preview(tmp_path/name/'BandStudio/engine', tmp_path)
    assert not archive_preview(tmp_path/'BandStudio éxtrait/engine',tmp_path)
    assert not archive_preview(tmp_path/name/'BandStudio/engine',tmp_path/'other-temp')


def test_queued_transport_is_dropped_only_after_window_closes(monkeypatch):
    import types
    from windows.window_messages import post
    monkeypatch.setitem(sys.modules,'System',types.SimpleNamespace(Action=lambda f:f,
        InvalidOperationException=ValueError,ObjectDisposedException=RuntimeError))
    pending,received=[],[]
    core=types.SimpleNamespace(PostWebMessageAsJson=received.append)
    control=types.SimpleNamespace(IsDisposed=False,Disposing=False,CoreWebView2=core)
    form=types.SimpleNamespace(IsHandleCreated=True,IsDisposed=False,Disposing=False,webview=control,BeginInvoke=pending.append)
    post(form,'open',lambda:False)
    pending.pop()()
    post(form,'closing',lambda:False)
    control.IsDisposed=True
    pending.pop()()
    assert received==['open']


def test_windows_bridge_waits_for_both_startup_and_smoke_replies(tmp_path):
    import shutil
    import subprocess
    node = shutil.which('node')
    if not node:
        pytest.skip('Node.js required to execute the Windows adapter')
    adapter = Path(__file__).resolve().parents[1]/'desktop/studio/windows/adapter.js'
    js = r'''
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const events={}, replies=[], errors=[];
const ctx=vm.createContext({
 window:{addEventListener:(name,fn)=>{events[name]=fn;}},
 console:{error:(...args)=>errors.push(args)},
});
vm.runInContext(fs.readFileSync(process.argv[2],'utf8'),ctx);
const idle=()=>vm.runInContext('windowsBridgeIdle()',ctx);
const post=m=>ctx.window.webkit.messageHandlers.studio.postMessage(m);
const tick=()=>new Promise(resolve=>setImmediate(resolve));
(async()=>{
 assert.equal(idle(),true);
 post({command:'ready'});  // Shared UI can post before the bridge appears.
 assert.equal(idle(),false);
 ctx.window.pywebview={api:{command:m=>new Promise((resolve,reject)=>replies.push({m,resolve,reject}))}};
 events.pywebviewready();
 post({command:'ready'});  // The smoke probe does not get to skip a pending reply.
 await tick();
 assert.equal(replies.length,2);
 assert.equal(idle(),false);
 replies[1].resolve({ok:true});
 await tick();
 assert.equal(idle(),false);
 replies[0].resolve({ok:true});
 await tick();
 assert.equal(idle(),true);
 post({command:'error'});
 await tick();
 replies[2].reject(new Error('bridge rejected'));
 await tick();
 assert.equal(idle(),true);
 assert.equal(errors.length,1);
})();
'''
    script=tmp_path/'windows-bridge-test.js'
    script.write_text(js,encoding='utf-8')
    result=subprocess.run([node,str(script),str(adapter)],capture_output=True,text=True,timeout=10)
    assert result.returncode==0,result.stdout+result.stderr


@pytest.fixture
def windows_builder(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]/'tools'))
    import package_studio_windows
    return package_studio_windows


def test_ffmpeg_checksum_503_recovers_and_archive_is_verified(windows_builder,tmp_path,monkeypatch):
    import io
    from urllib.error import HTTPError

    builder=windows_builder
    payload=b'archive bytes'
    digest=hashlib.sha256(payload).hexdigest()
    url='https://example.test/ffmpeg.zip'
    calls=[];delays=[]
    def fetch(request,*,timeout):
        calls.append(request.full_url)
        if len(calls)==1:
            raise HTTPError(request.full_url,503,'Service Unavailable',{'Retry-After':'4'},None)
        body=digest.upper().encode()+b'  ffmpeg.zip\n' if request.full_url.endswith('.sha256') else payload
        response=io.BytesIO(body);response.headers={'Content-Length':str(len(body))}
        return response
    monkeypatch.setattr(builder.urllib.request,'urlopen',fetch)
    monkeypatch.setattr(builder.time,'sleep',delays.append)
    archive,expected=builder.download_ffmpeg(url,tmp_path)
    assert archive.read_bytes()==payload and expected==digest
    assert calls==[url+'.sha256',url+'.sha256',url] and delays==[4]
    assert not list(tmp_path.glob('*.part'))


@pytest.mark.parametrize('status,attempts',[(503,4),(403,1),(404,1)])
def test_download_stops_and_keeps_existing_file(windows_builder,tmp_path,monkeypatch,status,attempts):
    from urllib.error import HTTPError

    builder=windows_builder
    calls=[];delays=[]
    target=tmp_path/'download'
    target.write_bytes(b'old')
    def fetch(request,*,timeout):
        calls.append(request.full_url)
        raise HTTPError(request.full_url,status,'failed',{},None)
    monkeypatch.setattr(builder.urllib.request,'urlopen',fetch)
    monkeypatch.setattr(builder.time,'sleep',delays.append)
    with pytest.raises(HTTPError,match=str(status)):
        builder.download('https://example.test/file',target)
    assert len(calls)==attempts and len(delays)==attempts-1
    assert target.read_bytes()==b'old' and not list(tmp_path.glob('*.part'))


def test_download_discards_truncated_body_before_retry(windows_builder,tmp_path,monkeypatch):
    import io

    builder=windows_builder
    target=tmp_path/'download';target.write_bytes(b'old')
    responses=iter([b'pa',b'pass'])
    def fetch(request,*,timeout):
        assert target.read_bytes()==b'old'
        assert not list(tmp_path.glob('*.part'))
        response=io.BytesIO(next(responses));response.headers={'Content-Length':'4'}
        return response
    monkeypatch.setattr(builder.urllib.request,'urlopen',fetch)
    monkeypatch.setattr(builder.time,'sleep',lambda delay:None)
    builder.download('https://example.test/file',target)
    assert target.read_bytes()==b'pass' and not list(tmp_path.glob('*.part'))


@pytest.mark.parametrize('checksum,message',[(b'not a checksum','Invalid FFmpeg'),(b'0'*64,'failed SHA-256')])
def test_bad_ffmpeg_archive_never_reaches_extraction(windows_builder,tmp_path,monkeypatch,checksum,message):
    builder=windows_builder
    calls=[]
    def fetch(url,target):
        calls.append(url)
        target.write_bytes(checksum if url.endswith('.sha256') else b'corrupt')
    monkeypatch.setattr(builder,'download',fetch)
    with pytest.raises(ValueError,match=message):
        builder.download_ffmpeg('https://example.test/ffmpeg.zip',tmp_path)
    assert len(calls)==(1 if message.startswith('Invalid') else 2)
    assert not (tmp_path/'ffmpeg.zip').exists()
