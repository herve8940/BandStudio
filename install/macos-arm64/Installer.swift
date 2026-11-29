import AppKit

final class Installer: NSObject, NSApplicationDelegate, NSWindowDelegate {
    let app:URL = {
        let paths = CommandLine.arguments
        let home = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Applications/BandStudio.app")
        var locations = [home, URL(fileURLWithPath:"/Applications/BandStudio.app")]
        if let i = paths.firstIndex(of:"--upgrade-app"), paths.indices.contains(i + 1) {
            locations.insert(URL(fileURLWithPath:paths[i+1]), at:0)
        }
        return locations.first { Bundle(url:$0)?.bundleIdentifier == "fr.bandstudio.mac" } ?? home
    }()
    func installedPython() -> URL? {
        let config = app.appendingPathComponent("Contents/Resources/studio.json")
        guard let data = try? Data(contentsOf:config),
              let settings = (try? JSONSerialization.jsonObject(with:data)) as? [String:String],
              let root = settings["runtime"] else { return nil }
        let python = URL(fileURLWithPath:(root as NSString).expandingTildeInPath).appendingPathComponent(".venv/bin/python")
        let check = Process()
        check.executableURL = python
        check.arguments = ["-I","-c","import platform,sys; sys.exit(not(platform.machine() == 'arm64' and sys.version_info >= (3,11)))"]
        check.standardOutput = FileHandle.nullDevice
        check.standardError = FileHandle.nullDevice
        guard (try? check.run()) != nil else { return nil }
        check.waitUntilExit()
        return check.terminationStatus == 0 ? python : nil
    }
    let resources = Bundle.main.resourceURL!
    let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 570, height: 265), styleMask: [.titled,.closable,.miniaturizable], backing: .buffered, defer: false)
    let title = NSTextField(labelWithString: "")
    let message = NSTextField(wrappingLabelWithString: "")
    let detail = NSTextField(labelWithString: "")
    let progress = NSProgressIndicator()
    let button = NSButton()
    let journal = NSButton(title: "Journal", target: nil, action: nil)
    var process: Process?
    var completed = false
    let log = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Logs/BandStudio/installation-arm64.log")

    func applicationDidFinishLaunching(_ note: Notification) {
        let existing = FileManager.default.fileExists(atPath: app.path)
        window.title = "BandStudio · Apple Silicon"
        window.delegate = self
        title.stringValue = existing ? "Mettre BandStudio à jour" : "Installer BandStudio"
        title.font = .boldSystemFont(ofSize: 22)
        title.frame = NSRect(x: 24,y: 209,width: 520,height: 34)
        message.stringValue = "Tous les moteurs seront installés pour ton compte. Les modèles sont téléchargés une fois. Tes morceaux et tes réglages sont conservés.\n\nMuQ, ADTOF et MusicGen sont réservés à un usage non commercial. Les conditions de MusicFM et du portage ADTOF sont détaillées dans les licences."
        message.frame = NSRect(x: 24,y: 90,width: 520,height: 112)
        progress.frame = NSRect(x: 24,y: 78,width: 520,height: 14)
        progress.style = .bar
        progress.isHidden = true
        detail.frame = NSRect(x: 24,y: 55,width: 520,height: 20)
        detail.textColor = .secondaryLabelColor
        detail.lineBreakMode = .byTruncatingMiddle
        let terms = NSButton(title: "Licences", target: self, action: #selector(licenses))
        terms.frame = NSRect(x: 22,y: 13,width: 90,height: 32)
        journal.frame = NSRect(x: 115,y: 13,width: 85,height: 32)
        journal.target = self
        journal.action = #selector(showLog)
        button.title = existing ? "Accepter et mettre à jour" : "Accepter et installer"
        button.frame = NSRect(x: 298,y: 13,width: 250,height: 32)
        button.target = self
        button.action = #selector(start)
        button.bezelStyle = .rounded
        button.keyEquivalent = "\r"
        for view in [title,message,detail,progress,terms,journal,button] as [NSView] { window.contentView!.addSubview(view) }
        journal.isHidden = true
        window.center()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }
    @objc func licenses() { NSWorkspace.shared.open(resources.appendingPathComponent("Licences.txt")) }
    @objc func showLog() { NSWorkspace.shared.open(log) }
    @objc func start() {
        if completed { NSWorkspace.shared.openApplication(at: app, configuration: NSWorkspace.OpenConfiguration()) { _,error in if error == nil { DispatchQueue.main.async { NSApp.terminate(nil) } } }; return }
        guard process == nil else { return }
        if !NSRunningApplication.runningApplications(withBundleIdentifier: "fr.bandstudio.mac").isEmpty {
            message.stringValue = "Quitte BandStudio, puis clique à nouveau sur le bouton pour continuer."
            return
        }
        let proc = Process(), pipe = Pipe()
        do {
            try FileManager.default.createDirectory(at:log.deletingLastPathComponent(),withIntermediateDirectories:true)
            try Data().write(to: log, options: .atomic)
            let writer = try FileHandle(forWritingTo: log)
            let arguments = ["-I","-u",resources.appendingPathComponent("provision.py").path,app.path]
            if let python = installedPython() {
                proc.executableURL = python
                proc.arguments = arguments
            } else {
                proc.executableURL = resources.appendingPathComponent("bin/uv")
                proc.arguments = ["run","--no-project","--isolated","--managed-python","--python","3.12.15","--","python"] + arguments
            }
            var env = ProcessInfo.processInfo.environment
            env["UV_PYTHON_INSTALL_DIR"] = NSHomeDirectory()+"/Library/Application Support/BandStudio/Python-arm64"
            env["UV_NO_CONFIG"] = "1"
            env["UV_NATIVE_TLS"] = "true"
            env["UV_PYTHON_DOWNLOADS"] = "automatic"
            proc.environment = env
            proc.currentDirectoryURL = FileManager.default.homeDirectoryForCurrentUser
            proc.standardInput = FileHandle.nullDevice
            proc.standardOutput = pipe
            proc.standardError = pipe
            try proc.run()
            process = proc
            button.isEnabled = false
            journal.isHidden = false
            message.stringValue = "Préparation de Python pour Apple Silicon…"
            detail.stringValue = "Les téléchargements peuvent prendre plusieurs minutes."
            progress.isHidden = false
            progress.isIndeterminate = true
            progress.startAnimation(nil)
            DispatchQueue.global(qos:.utility).async {
                var pending = Data()
                let input = pipe.fileHandleForReading
                while true {
                    let chunk = input.availableData
                    if chunk.isEmpty { break }
                    writer.write(chunk)
                    pending.append(chunk)
                    while let end = pending.firstIndex(where: { $0 == 10 || $0 == 13 }) {
                        let line = String(decoding:pending[..<end],as:UTF8.self)
                        pending.removeSubrange(...end)
                        if line.hasPrefix("BANDSTUDIO_STEP ") {
                            let fields = line.split(separator:" ",maxSplits:2)
                            if fields.count == 3 {
                                let number = Double(fields[1].split(separator:"/").first ?? "0") ?? 0
                                DispatchQueue.main.async {
                                    self.progress.isIndeterminate = false
                                    self.progress.maxValue = 8
                                    self.progress.doubleValue = max(0,number-1)
                                    self.message.stringValue = "Étape " + fields[1] + " · " + fields[2]
                                }
                            }
                        } else if !line.isEmpty && line.count < 300 {
                            DispatchQueue.main.async { self.detail.stringValue = String(line.prefix(160)) }
                        }
                    }
                }
                writer.closeFile()
                proc.waitUntilExit()
                DispatchQueue.main.async {
                    self.process = nil
                    self.completed = proc.terminationStatus == 0
                    self.button.isEnabled = true
                    self.progress.stopAnimation(nil)
                    self.progress.isHidden = !self.completed
                    self.progress.doubleValue = 8
                    self.message.stringValue = self.completed ? "BandStudio et ses moteurs sont prêts." : "Installation interrompue. Consulte le journal, puis reprends l’installation."
                    if self.completed { self.detail.stringValue = "" }
                    self.button.title = self.completed ? "Ouvrir BandStudio" : "Reprendre"
                }
            }
        } catch { message.stringValue = error.localizedDescription }
    }
    func windowShouldClose(_ sender: NSWindow) -> Bool {
        if process != nil { NSSound.beep(); return false }
        return true
    }
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        return process == nil ? .terminateNow : .terminateCancel
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
}

let application = NSApplication.shared
let installer = Installer()
application.setActivationPolicy(.regular)
application.delegate = installer
application.run()
