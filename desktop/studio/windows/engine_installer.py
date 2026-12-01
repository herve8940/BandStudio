"""The same per-user engine assistant runs from Settings and from Windows Setup."""
import argparse
import os
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import threading

ENGINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE))
from ui_language import ENVIRONMENT_KEY, startup_language, ui_text as t

# Stems, rhythm and DrumSep share a Python environment. Always prepare it first.
STEPS = (
    ('stems', 'demucs', 'Séparation des instruments', 'Instrument separation'),
    ('rhythm', 'demucs', 'Tempo et mesures', 'Tempo and downbeats'),
    ('drumsep', 'demucs', 'Éléments de batterie', 'Drum separation'),
    ('words', 'words', 'Paroles synchronisées', 'Synchronized lyrics'),
    ('chords', 'chords', 'Accords', 'Chords'),
    ('drums', 'drums', 'Transcription de la batterie', 'Drum transcription'),
    ('structure', 'structure', 'Structure du morceau', 'Song structure'),
    ('creative', 'creative', 'Chant, chœurs et création', 'Lead vocals, backing vocals and creation'),
)


def environment(engine):
    env = dict(os.environ, PYTHONUTF8='1', PYTHONIOENCODING='utf-8', PYTHONUNBUFFERED='1',
               REAPER_RESOURCE_PATH=str(engine/'worker-state'), UV_PYTHON_INSTALL_DIR=str(engine/'managed-python'),
               UV_CACHE_DIR=str(engine/'.uv_cache'), TORCH_HOME=str(engine/'torch-cache'),
               REACUE_WORDS_ENGINE='auto', REACUE_WORDS_LANGS='fr,en,es', REACUE_WHISPER='1',
               REACUE_LYRICS_MODEL='small', REACUE_DRUMS_ACCEPT='yes', REACUE_STRUCTURE_ACCEPT='yes')
    env['PATH'] = os.pathsep.join([str(engine/'tools'), str(engine/'import-tools'), env.get('PATH', '')])
    return env


def verified(engine, python, step, env, log):
    if not python.is_file():
        return False
    proc = subprocess.run([python, engine/'windows/verify_engine.py', step], cwd=engine,
                          env={**env, 'HF_HUB_OFFLINE':'1', 'TRANSFORMERS_OFFLINE':'1'},
                          stdout=log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
    return proc.returncode == 0


def install_step(engine, python, step, env, log):
    if step in ('creative', 'rhythm', 'drumsep'):
        args = [engine/'windows/install_extra.ps1', '-Component', step]
    else:
        args = [engine/'install'/f'install_{step}_windows.ps1', '-Lang', env[ENVIRONMENT_KEY]]
    run_args = dict(cwd=engine, env=env, stdin=subprocess.DEVNULL, stdout=log,
                    stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
    # Repair interrupted model files before legacy scripts try to load them.
    subprocess.run([engine/'python/python.exe', engine/'windows/verify_engine.py', 'prepare', step],
                   check=True, **run_args)
    subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-File',*args],
                   check=True, **run_args)


def provision(engine, report, log):
    env = environment(engine)
    for index, (step, venv, fr, en) in enumerate(STEPS, 1):
        name = t(fr, en)
        report(index - 1, name)
        print(name, file=log, flush=True)
        python = engine/f'.venv-{venv}'/'Scripts/python.exe'
        if not verified(engine, python, step, env, log):
            install_step(engine, python, step, env, log)
            if not verified(engine, python, step, env, log):
                raise RuntimeError(t('Vérification incomplète', 'Verification failed')+' · '+name)
        report(index, name)


def run_window(from_settings):
    import tkinter as tk
    from tkinter import messagebox, ttk
    from windows.startup import unblock_bundled_libraries

    root = tk.Tk()
    root.title(t('Installer les moteurs de BandStudio', 'Install BandStudio engines'))
    root.resizable(False, False)
    frame = ttk.Frame(root, padding=20)
    frame.grid(sticky='nsew')
    def label(value):
        widget = ttk.Label(frame, text=value, wraplength=480)
        widget.pack(anchor='w', pady=(0,9))
        return widget

    label(t('Installer tous les moteurs','Install all engines')).configure(font=('Segoe UI', 16, 'bold'))
    free = shutil.disk_usage(ENGINE).free / 1024**3
    label(t(f'Installation complète estimée à 10–20 Go de téléchargement et 25–40 Go sur disque selon le GPU. Espace libre : {free:.0f} Gio.',
            f'Estimated full installation: 10–20 GB to download and 25–40 GB on disk depending on your GPU. Available: {free:.0f} GiB.'))
    label(t('Les moteurs déjà prêts sont vérifiés. MuQ, ADTOF et MusicGen sont réservés à un usage non commercial. Consulte les conditions de MusicFM et du portage ADTOF dans les licences.',
            'Ready engines are verified. MuQ, ADTOF and MusicGen are for noncommercial use. See the license terms for MusicFM and the ADTOF port.'))
    status = label('')
    progress = ttk.Progressbar(frame, maximum=len(STEPS), length=480)
    progress.pack(fill='x', pady=(0,12))
    buttons = ttk.Frame(frame)
    buttons.pack(fill='x')
    logdir = Path(os.environ['LOCALAPPDATA'])/'BandStudio/Logs'
    logdir.mkdir(parents=True, exist_ok=True)
    logpath = logdir/'install-engines.log'
    def show_file(path):
        subprocess.Popen(['notepad.exe', str(path)])
    ttk.Button(buttons, text=t('Licences','Licenses'), command=lambda: show_file(ENGINE/'THIRD_PARTY_NOTICES.md')).pack(side='left')
    journal = ttk.Button(buttons, text=t('Journal','Log'), command=lambda: show_file(logpath))
    journal.pack(side='left')
    events = queue.Queue()
    running = done = False

    def worker():
        import traceback
        try:
            with logpath.open('a', encoding='utf-8') as log:
                try:
                    events.put(('step', 0, t('Préparation de l’application', 'Preparing the application')))
                    subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass',
                                    '-File',ENGINE/'windows/prepare_webview.ps1'], stdout=log,
                                   stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW, check=True)
                    unblock_bundled_libraries(ENGINE)
                    provision(ENGINE, lambda i, name: events.put(('step', i, name)), log)
                except Exception:
                    traceback.print_exc(file=log)
                    raise
        except Exception as error:
            events.put(('error', str(error)))
        else:
            events.put(('done',))

    def poll():
        nonlocal running, done
        while not events.empty():
            kind, *args = events.get()
            if kind == 'step':
                progress['value'], name = args
                status.configure(text=name)
            else:
                running = False
                done = kind == 'done'
                status.configure(text=t('Tous les moteurs sont prêts.', 'All engines are ready.') if done else
                                 t('Installation interrompue. Consulte le journal puis clique sur Reprendre.',
                                   'Installation stopped. Check the log, then click Resume.'))
                action.configure(state='normal', text=(t('Fermer','Close') if from_settings else t('Ouvrir BandStudio','Open BandStudio')) if done else t('Reprendre','Resume'))
        if running:
            root.after(150, poll)

    def start():
        nonlocal running
        if done:
            root.destroy()
            return
        action.configure(state='disabled')
        running = True
        threading.Thread(target=worker, daemon=True).start()
        root.after(150, poll)

    def close():
        if running:
            messagebox.showinfo('BandStudio', t('Installation en cours. Tu peux la suivre dans le journal.',
                                               'Installation in progress. You can follow it in the log.'))
        else:
            root.destroy()
    action = ttk.Button(buttons, text=t('Accepter et installer','Accept and install'), command=start)
    action.pack(side='right')
    root.protocol('WM_DELETE_WINDOW', close)
    root.mainloop()
    return 0 if done else 2


def main():
    import msvcrt
    import tkinter.messagebox as dialogs
    parser = argparse.ArgumentParser()
    parser.add_argument('--settings', action='store_true')
    args = parser.parse_args()
    os.environ[ENVIRONMENT_KEY] = startup_language()
    lock = ENGINE/'.install-engines.lock'
    with lock.open('a+b') as handle:
        try:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            dialogs.showinfo('BandStudio', t('Une installation est déjà ouverte.', 'An installer is already open.'))
            return 2
        from windows.installer_lock import application_session
        try:
            with application_session(ENGINE, exclusive=not args.settings):
                result = run_window(args.settings)
        except OSError as error:
            if getattr(error, 'winerror', None) != 32:
                raise
            dialogs.showinfo('BandStudio', t('BandStudio est déjà ouvert. Utilise Installer tous les moteurs dans Réglages.',
                                              'BandStudio is already open. Use Install all engines in Settings.'))
            return 2
        if result == 0 and not args.settings:
            subprocess.Popen([ENGINE.parent/'BandStudio.exe'], cwd=ENGINE.parent)
        return result


if __name__ == '__main__':
    sys.exit(main())
