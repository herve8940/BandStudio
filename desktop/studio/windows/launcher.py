"""Portable Windows launcher. No Python installation or administrator access required."""
import argparse
import json
import logging
import os
from pathlib import Path
import sys
import threading
import time

ENGINE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ENGINE))
from ui_language import ui_text
os.environ['PYTHONUTF8']='1';os.environ['PYTHONIOENCODING']='utf-8'
os.environ['PATH']=str(ENGINE/'import-tools')+os.pathsep+os.environ.get('PATH','')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--smoke',type=Path);parser.add_argument('--gui-smoke',type=Path);args=parser.parse_args()
    from ui_language import startup_language, ENVIRONMENT_KEY
    os.environ[ENVIRONMENT_KEY] = startup_language()
    if args.smoke:
        from windows.smoke import smoke
        smoke(ENGINE,args.smoke);return
    import diagnostics
    diagnostics.install_hooks();diagnostics.event("startup",**diagnostics.summary())
    from windows.startup import archive_preview, unblock_bundled_libraries, load_clr
    if os.name == 'nt':
        if archive_preview(ENGINE):
            from ctypes import windll
            message=ui_text('BandStudio est ouvert depuis une archive temporaire. Ferme-la, puis ouvre BandStudio-Setup.exe ou extrais le ZIP entier dans un dossier permanent avant de lancer BandStudio.exe.',
                            'BandStudio is running from a temporary archive. Close it and open BandStudio-Setup.exe, or extract the entire ZIP to a permanent folder before opening BandStudio.exe.')
            diagnostics.event('startup.archive_preview')
            windll.user32.MessageBoxW(None,message,'BandStudio',0x40)
            return
        preparation = unblock_bundled_libraries(ENGINE)
        diagnostics.event('startup.libraries', **preparation)
        print(ui_text('Préparation des bibliothèques Windows : ', 'Preparing Windows libraries: ')+json.dumps(preparation), flush=True)
        load_clr()
        from importlib.metadata import version
        diagnostics.event('startup.clr', pythonnet=version('pythonnet'), clr_loader=version('clr-loader'))
    import webview
    from windows.host import Api
    logroot=diagnostics.directory();logroot.mkdir(parents=True,exist_ok=True)
    from logging.handlers import RotatingFileHandler
    logging.basicConfig(handlers=[RotatingFileHandler(logroot/'webview.log',maxBytes=1_000_000,backupCount=2,encoding='utf-8')],level=logging.INFO)
    api=Api(ENGINE,logroot/'UITestProjects' if args.gui_smoke else None)
    window=webview.create_window(ui_text('BandStudio · Préparation pour REAPER', 'BandStudio · Song preparation for REAPER'),str(ENGINE/'web'/ui_text('index.html', 'index.en.html')),js_api=api,width=1100,height=720,min_size=(720,440),maximized=True,background_color='#0b1121')
    api._window=window
    if not args.gui_smoke:window.events.loaded+=api._loaded
    window.events.closing+=api._closing
    window.events.closed+=lambda:api._stop.set()
    threading.Thread(target=api._pulse,daemon=True).start()
    if args.gui_smoke:
        def check():
            try:
                result=None
                for _ in range(100):
                    result=window.evaluate_js('({title:document.title,bridge:typeof window.pywebview?.api?.command,sections:document.querySelectorAll(".view").length})')
                    if result and result.get('bridge')=='function':break
                    time.sleep(.1)
                if result['title']!='BandStudio' or result['bridge']!='function' or result['sections']<5:raise RuntimeError(str(result))
                language = os.environ[ENVIRONMENT_KEY]
                assert window.evaluate_js("document.documentElement.lang") == language
                assert window.evaluate_js("document.querySelector('.rail [data-view=library]').textContent") == ui_text('Mes morceaux', 'My songs')
                api._notice="Interface Windows connectée"
                window.evaluate_js("send('ready')")
                # The native state can arrive before pywebview has returned the
                # command's Promise. Do not dispose WebView2 with replies in flight.
                for _ in range(100):
                    result.update(window.evaluate_js(
                        "({ready:document.querySelector('#notice').textContent === 'Interface Windows connectée',bridgeIdle:windowsBridgeIdle()})"))
                    if result['ready'] and result['bridgeIdle']:break
                    time.sleep(.1)
                assert result['ready'] and result['bridgeIdle'], result
                args.gui_smoke.write_text(json.dumps(result),encoding='utf-8')
            finally:
                api._stop.set()
                window.destroy()
        window.events.loaded+=check
    webview.settings['OPEN_EXTERNAL_LINKS_IN_BROWSER']=True
    webview.start(gui='edgechromium',debug=False,private_mode=True)


if __name__=='__main__':
    try:
        if os.name == 'nt':
            from windows.installer_lock import application_session
            with application_session(ENGINE, exclusive=False):
                main()
        else:
            main()
    except Exception as error:
        import diagnostics
        diagnostics.event('startup.failed', kind=type(error).__name__, error=error)
        import traceback
        traceback.print_exc();sys.exit(1)
