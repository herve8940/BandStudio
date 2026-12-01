import AppKit

extension StudioApp {
    var isDevelopmentSession: Bool { ProcessInfo.processInfo.environment["BANDSTUDIO_DEVELOPMENT"] == "1" || Bundle.main.object(forInfoDictionaryKey:"BandStudioPreview") as? Bool == true }
    var automaticUpdates:Bool { !isDevelopmentSession && (UserDefaults.standard.object(forKey:"automaticUpdates") as? Bool ?? true) }
    func sendUpdate(_ message:String="") {send(["type":"update","automatic":automaticUpdates,"message":message])}
    var engineInstaller:URL? {
        return Bundle.main.url(forResource:"engine-installer", withExtension:"zip")
    }
    var completeMarker:String {
        #if arch(arm64)
        return ".complete-arm64-v1"
        #else
        return ".complete-x86_64-v1"
        #endif
    }
    func offerEngineUpdate() {
        guard engineInstaller != nil, !isDevelopmentSession,
              !FileManager.default.fileExists(atPath:runtime.appendingPathComponent(completeMarker).path),
              !UserDefaults.standard.bool(forKey:"completeARMInstallerOffered") else {return}
        UserDefaults.standard.set(true, forKey:"completeARMInstallerOffered")
        let alert=NSAlert()
        alert.messageText=uiText("Installer tous les moteurs sur ce Mac ?", "Install all engines on this Mac?")
        alert.informativeText=uiText("L’assistant télécharge les modèles et conserve tes morceaux. Tu peux aussi l’ouvrir depuis le menu BandStudio.", "The installer downloads the models and keeps your songs. You can also open it from the BandStudio menu.")
        alert.addButton(withTitle:uiText("Installer tous les moteurs", "Install all engines"))
        alert.addButton(withTitle:uiText("Plus tard", "Later"))
        alert.beginSheetModal(for:window) { answer in
            if answer == .alertFirstButtonReturn { self.openEngineInstaller() }
        }
    }
    @objc func openEngineInstaller() {
        guard let archive=engineInstaller else {return}
        let folder=FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        do {
            try requireIdle()
            try FileManager.default.createDirectory(at:folder,withIntermediateDirectories:true)
            let extract=Process()
            extract.executableURL=URL(fileURLWithPath:"/usr/bin/ditto")
            extract.arguments=["-x","-k",archive.path,folder.path]
            try extract.run()
            extract.waitUntilExit()
            guard extract.terminationStatus == 0 else {throw StudioError(uiText("Assistant d’installation illisible.", "Could not unpack the installer."))}
            let installer=folder.appendingPathComponent("Installer BandStudio.app")
            let launch=NSWorkspace.OpenConfiguration()
            launch.arguments=["--upgrade-app",Bundle.main.bundleURL.path]
            NSWorkspace.shared.openApplication(at:installer,configuration:launch) { _,error in
                DispatchQueue.main.async {
                    if let error=error {self.notice=error.localizedDescription;self.sendState()}
                    else {NSApp.terminate(nil)}
                }
            }
        } catch {notice=error.localizedDescription;sendState()}
    }
    func checkUpdates() {
        guard !isDevelopmentSession, !checkingUpdate else{return};checkingUpdate=true;sendUpdate(uiText("Vérification des mises à jour…", "Checking for updates…"))
        let engine=runtime!,application=Bundle.main.bundleURL
        DispatchQueue.global(qos:.utility).async { [weak self] in
            let process=Process(),output=Pipe()
            process.executableURL=engine.appendingPathComponent(".venv/bin/python")
            process.arguments=[engine.appendingPathComponent("updater.py").path,"check","--engine",engine.path,"--app",application.path]
            process.standardOutput=output;process.standardError=FileHandle.nullDevice
            var message=uiText("Impossible de vérifier les mises à jour.", "Could not check for updates.")
            do {
                try process.run();let data=output.fileHandleForReading.readDataToEndOfFile();process.waitUntilExit()
                if let value=(try? JSONSerialization.jsonObject(with:data)) as? [String:Any]{message=value["message"] as? String ?? message}
            }catch{StudioDiagnostics.shared.event("update.error",["message":error.localizedDescription])}
            let result=message
            DispatchQueue.main.async {self?.checkingUpdate=false;self?.sendUpdate(result)}
        }
    }
    func applyUpdateAfterExit() {
        guard automaticUpdates,let runtime=runtime else{return}
        let pending=FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/BandStudio/Updates/pending.json")
        guard let data=try? Data(contentsOf:pending),
              let record=(try? JSONSerialization.jsonObject(with:data)) as? [String:Any],
              let installed=record["engine"] as? String,
              URL(fileURLWithPath:installed).resolvingSymlinksInPath().standardizedFileURL.path == runtime.resolvingSymlinksInPath().standardizedFileURL.path else{return}
        let process=Process();process.executableURL=runtime.appendingPathComponent(".venv/bin/python")
        process.arguments=[runtime.appendingPathComponent("updater.py").path,"apply","--wait-pid",String(ProcessInfo.processInfo.processIdentifier)]
        process.standardOutput=FileHandle.nullDevice;process.standardError=FileHandle.nullDevice
        do{try process.run()}catch{StudioDiagnostics.shared.event("update.schedule.error",["message":error.localizedDescription])}
    }
}
