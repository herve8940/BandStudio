import AppKit
import WebKit
import AVFoundation

final class StudioApp: NSObject, NSApplicationDelegate, WKScriptMessageHandler, WKNavigationDelegate, WKUIDelegate {
    var window:NSWindow!
    var web:WKWebView!
    private var frontendReady=false
    let audio=StudioAudio()
    let recorder=Recorder()
    var project=StudioProject()
    var root:URL?
    var library:URL!
    var runtime:URL!
    var webRoot:URL!
    var appVersion:String { Bundle.main.object(forInfoDictionaryKey:"CFBundleShortVersionString") as? String ?? "dev" }
    lazy var installedBuild:[String:Any] = {
        var info:[String:Any] = ["version":appVersion]
        if let url=runtime?.appendingPathComponent("build.json"), let data=try? Data(contentsOf:url),
           let build=(try? JSONSerialization.jsonObject(with:data)) as? [String:Any] {
            info.merge(build) { _, installed in installed }
        }
        return info
    }()
    var busy=false
    var job:Process?
    var jobName=""
    var jobKind=""
    var jobIdentifier=""
    var jobPlan:[String]=[]
    var jobPlanIndex=0
    var jobLog:URL?
    var jobStarted=0.0
    var notice=""
    var history:[StudioProject]=[]
    var future:[StudioProject]=[]
    var revision=0
    var recordingStart=0.0
    var recordingHost:UInt64=0
    var transportOrigin=0.0
    var transportGeneration=0
    var recordPending=false
    var recordRequest=""
    var pendingImportTitle:String?
    var pendingSourceURL=""
    var pendingArtwork:String?
    var pendingMusicMetadata="{}"
    var artworkBusy=false
    var lastExport=""
    var setlists:[StudioSetlist]=[]
    var pendingProject:URL?
    var timer:Timer?
    var lastBroadcast=0.0
    var quitting=false
    var checkingUpdate=false
    var phoneProcess:Process?
    var phoneFolder:URL?
    var phoneRevision = -1
    var phonePulse=0.0
    var phoneAnnounced=false
    var queueProcess:Process?
    var queueInput:FileHandle?
    var queueState:[String:Any]=["type":"batchQueue","items":[],"enabled":false]
    var queuePulse=0.0
    var requestedClockBasis:TimingBasis?
    var clockRequest:UUID?
    var displayClock:TimingGrid?

    func applicationDidFinishLaunching(_ notification:Notification) {
        StudioDiagnostics.shared.event("startup",["version":appVersion,"os":ProcessInfo.processInfo.operatingSystemVersionString])
        NSApp.setActivationPolicy(.regular)
        let resources=Bundle.main.resourceURL!
        webRoot=resources.appendingPathComponent("web").absoluteURL
        let config=(try? JSONSerialization.jsonObject(with:Data(contentsOf:resources.appendingPathComponent("studio.json")))) as? [String:String] ?? [:]
        let enginePath = config["runtime"] ?? resources.appendingPathComponent("Engine").path
        runtime=URL(fileURLWithPath:(enginePath as NSString).expandingTildeInPath)
        library=URL(fileURLWithPath:config["library"] ?? NSHomeDirectory()+"/Music/BandStudio")
        do{try FileManager.default.createDirectory(at:library,withIntermediateDirectories:true)}catch{notice=error.localizedDescription}
        if let data=try? Data(contentsOf:library.appendingPathComponent("setlists.json")),let lists=try? JSONDecoder().decode([StudioSetlist].self,from:data){setlists=lists}
        let menu=NSMenu();let appItem=NSMenuItem();menu.addItem(appItem);appItem.submenu=NSMenu()
        appItem.submenu!.addItem(withTitle:uiText("À propos de BandStudio", "About BandStudio"),action:#selector(about),keyEquivalent:"")
        if engineInstaller != nil {
            appItem.submenu!.addItem(withTitle:uiText("Installer tous les moteurs…", "Install all engines…"),action:#selector(openEngineInstaller),keyEquivalent:"").target=self
        }
        appItem.submenu!.addItem(.separator())
        appItem.submenu!.addItem(withTitle:uiText("Quitter BandStudio", "Quit BandStudio"),action:#selector(NSApplication.terminate(_:)),keyEquivalent:"q")
        let file=NSMenuItem();menu.addItem(file);file.submenu=NSMenu(title:uiText("Fichier", "File"))
        for (title,selector,key) in [(uiText("Importer un morceau", "Import a song"),#selector(importSong),"n"),(uiText("Ouvrir un projet", "Open a project"),#selector(openProject),"o"),(uiText("Enregistrer", "Save"),#selector(saveAction),"s")] {
            let i=file.submenu!.addItem(withTitle:title,action:selector,keyEquivalent:key);i.target=self
        }
        let edit=NSMenuItem();menu.addItem(edit);edit.submenu=NSMenu(title:uiText("Édition", "Edit"))
        for (title,action,key) in [(uiText("Couper", "Cut"),"cut:","x"),(uiText("Copier", "Copy"),"copy:","c"),(uiText("Coller", "Paste"),"paste:","v"),(uiText("Tout sélectionner", "Select all"),"selectAll:","a")] {
            edit.submenu!.addItem(withTitle:title,action:Selector(action),keyEquivalent:key)
        }
        NSApp.mainMenu=menu
        window=NSWindow(contentRect:NSRect(x:0,y:0,width:1360,height:900),styleMask:[.titled,.closable,.miniaturizable,.resizable],backing:.buffered,defer:false)
        window.title = isDevelopmentSession ? uiText("BandStudio · Développement", "BandStudio · Development") : "BandStudio"
        window.minSize=NSSize(width:960,height:660)
        window.appearance=NSAppearance(named:.darkAqua);window.setFrameAutosaveName("BandStudio")
        let cfg=WKWebViewConfiguration();cfg.websiteDataStore = .nonPersistent()
        let localeScript = "window.bandStudioLanguage = '" + StudioLanguage.current + "'"
        cfg.userContentController.addUserScript(WKUserScript(source:localeScript, injectionTime:.atDocumentStart, forMainFrameOnly:true))
        cfg.userContentController.add(self,name:"studio")
        web=WKWebView(frame:.zero,configuration:cfg);web.navigationDelegate=self;web.uiDelegate=self
        window.contentView=web;window.center();window.makeKeyAndOrderFront(nil)
        web.loadFileURL(webRoot.appendingPathComponent("index.html"),allowingReadAccessTo:webRoot)
        NSApp.activate(ignoringOtherApps:true)
        timer=Timer.scheduledTimer(withTimeInterval:0.1,repeats:true){[weak self] _ in
            guard let s=self else{return};s.audio.tick();s.sendTransport();s.updatePhone();s.queueHeartbeat()
            if s.recorder.running && ((s.project.capture.mode=="punch" && s.audio.current()>=s.project.capture.punchEnd) || s.recorder.elapsed>=43100){s.perform{try s.stopRecord()}}
            if s.recorder.running, let error=s.recorder.error {s.notice=error.localizedDescription;try? s.stopRecord()}
        }
        if let requested=pendingProject {
            perform{try load(requested)};pendingProject=nil
        } else if let last=UserDefaults.standard.string(forKey:"project"),FileManager.default.fileExists(atPath:last) {
            do{try load(URL(fileURLWithPath:last))}catch{notice=error.localizedDescription}
        } else if let first=projectList().first, let path=first["path"] {
            do{try load(URL(fileURLWithPath:path))}catch{notice=error.localizedDescription}
        }
    }
    @objc func about() {NSApp.orderFrontStandardAboutPanel(options:[.applicationName:"BandStudio",.applicationVersion:appVersion+" · "+uiText("préparation pour REAPER", "song preparation for REAPER"),.credits:NSAttributedString(string:uiText("Stems, appels, décompte, paroles, accords et projets REAPER\nTraitement local sur ce Mac", "Stems, announcements, count-ins, lyrics, chords and REAPER projects\nProcessed locally on this Mac"))])}
    func projectList()->[[String:String]] {
        guard let library=library else{return []}
        let hidden=pendingTrashedProjects()
        return ((try? FileManager.default.contentsOfDirectory(at:library,includingPropertiesForKeys:nil)) ?? [])
            .filter{!hidden.contains($0.standardizedFileURL) && $0.pathExtension == "bandstudio" && $0.resolvingSymlinksInPath().deletingLastPathComponent()==library.resolvingSymlinksInPath() && FileManager.default.fileExists(atPath:$0.appendingPathComponent("project.json").path)}.sorted{$0.lastPathComponent < $1.lastPathComponent}
            .map{url in
                var item=["name":url.deletingPathExtension().lastPathComponent,"path":url.path]
                if let data=try? Data(contentsOf:url.appendingPathComponent("project.json")),let p=(try? JSONSerialization.jsonObject(with:data)) as? [String:Any],let name=p["name"] as? String {item["name"]=name}
                if let data=try? Data(contentsOf:url.appendingPathComponent("Artwork.jpg")),data.count<=512_000 {item["artwork"]="data:image/jpeg;base64,"+data.base64EncodedString()}
                if let data=try? Data(contentsOf:url.appendingPathComponent("Artwork.json")),data.count<=128_000,let art=(try? JSONSerialization.jsonObject(with:data)) as? [String:Any] {
                    for key in ["title","artist","album","artworkStatus","artworkMessage"] {if let value=art[key] as? String {item[key]=value}}
                }
                return item
            }
    }
    func send(_ value:[String:Any]) {
        guard frontendReady,let web=web,let data=try? JSONSerialization.data(withJSONObject:value),let json=String(data:data,encoding:.utf8) else{return}
        web.evaluateJavaScript("window.studioReceive && window.studioReceive(\(json))",completionHandler:nil)
    }
    func sendTransport() {
        send(["type":"transport","position":recorder.running && project.capture.mode=="live" ? recorder.elapsed : audio.current(),"captureElapsed":recorder.elapsed,"meters":recorder.meters,"playing":audio.running,"recording":recorder.running,"rate":audio.rate,"pitch":audio.pitch,"loop":audio.loop,"loopStart":audio.loopStart,"loopEnd":audio.loopEnd,"mode":audio.mode,"countRemaining":audio.countRemaining()])
        if job != nil,Date.timeIntervalSinceReferenceDate-lastBroadcast > 2 {
            lastBroadcast=Date.timeIntervalSinceReferenceDate
            var progress:[String:Any]=["type":"job","name":jobName,"detail":jobDetail(),"elapsed":max(0,ProcessInfo.processInfo.systemUptime-jobStarted)]
            if let url=jobLog?.deletingLastPathComponent().appendingPathComponent("progress.json"),
               let data=try? Data(contentsOf:url),let status=(try? JSONSerialization.jsonObject(with:data)) as? [String:Any] {
                for key in ["stage","device","fallback","progress","progressLabel","progressBasis","indeterminate","passIndex","passCount","passProgress","completed","total","finished","failed"] {progress[key]=status[key]}
            }
            progress["task"]=jobKind;progress["jobID"]=jobIdentifier;progress["plan"]=jobPlan;progress["planIndex"]=jobPlanIndex
            send(progress)
        }
    }
    func jobDetail()->String {
        guard let url=jobLog,let f=try? FileHandle(forReadingFrom:url) else{return uiText("Traitement local en cours…", "Processing locally…")}
        defer{try? f.close()}
        let end=(try? f.seekToEnd()) ?? 0;try? f.seek(toOffset:end > 2048 ? end-2048 : 0)
        let str=String(data:(try? f.readToEnd()) ?? Data(),encoding:.utf8) ?? ""
        return str.components(separatedBy:CharacterSet.newlines.union(CharacterSet(charactersIn:"\r"))).filter{!$0.isEmpty}.last ?? uiText("Chargement du modèle…", "Loading model…")
    }
    // Older projects can have usable audio guides without a saved display clock.
    // Ask the same lightweight clock used by the PDF; generating audio is unnecessary.
    func prepareDisplayClock() -> Bool {
        guard root != nil,let runtime=runtime,project.settings.gridMode=="detected",project.beats.count>=2,
              !(project.timingGrid?.version==1 && project.timingGrid?.basis.matches(project)==true),
              displayClock?.basis.matches(project) != true else{return false}
        if requestedClockBasis?.matches(project)==true{return clockRequest != nil}
        let python=runtime.appendingPathComponent(".venv/bin/python"),script=runtime.appendingPathComponent("musical_timing.py")
        guard FileManager.default.isExecutableFile(atPath:python.path),FileManager.default.fileExists(atPath:script.path) else{return false}
        let basis=project.timingBasis,request=UUID(),settings=project.settings,meters=project.meterChanges ?? []
        requestedClockBasis=basis;clockRequest=request
        DispatchQueue.global(qos:.userInitiated).async {
            var result:TimingGrid?
            do {
                let payload:[String:Any]=["settings":try JSONSerialization.jsonObject(with:JSONEncoder().encode(settings)),
                    "meterChanges":try JSONSerialization.jsonObject(with:JSONEncoder().encode(meters)),"bpm":basis.bpm,"beats":basis.beats,"downbeats":basis.downbeats,"gridLocked":basis.locked,"sessionDuration":basis.duration]
                let data=try JSONSerialization.data(withJSONObject:payload)
                let process=Process(),input=Pipe(),output=Pipe()
                process.executableURL=python;process.arguments=[script.path,"--clock"]
                process.standardInput=input;process.standardOutput=output;process.standardError=FileHandle.nullDevice
                try process.run()
                try input.fileHandleForWriting.write(contentsOf:data);try input.fileHandleForWriting.close()
                let response=output.fileHandleForReading.readDataToEndOfFile();process.waitUntilExit()
                if process.terminationStatus==0 {result=try JSONDecoder().decode(TimingGrid.self,from:response)}
            } catch {StudioDiagnostics.shared.event("display-clock",["message":error.localizedDescription])}
            let grid=result
            DispatchQueue.main.async {
                guard self.clockRequest==request else{return}
                self.clockRequest=nil
                if let grid=grid,grid.version==1,grid.basis.matches(self.project){self.displayClock=grid}
                if !self.quitting{self.sendState()}
            }
        }
        return true
    }
    func sendState() {
        let waitingForClock=prepareDisplayClock()
        var display=project
        if let clock=displayClock,clock.basis.matches(project),
           !(project.timingGrid?.version==1 && project.timingGrid?.basis.matches(project)==true) {display.timingGrid=clock}
        let object=(try? JSONSerialization.jsonObject(with:JSONEncoder().encode(display))) ?? [:]
        let lists=(try? JSONSerialization.jsonObject(with:JSONEncoder().encode(setlists))) ?? []
        let providers=ChordProvider.all.map{["id":$0.id,"publisher":$0.publisher,"domain":$0.domain,"automatic":$0.template != nil] as [String:Any]}
        send(["type":"state","build":installedBuild,"engineInstaller":engineInstaller != nil,"project":object,"duration":project.duration,"loaded":root != nil,"library":projectList(),"analysisPlan":analysisPlan(),"trashAvailable":hasTrashedProjects(),"setlists":lists,"busy":busy,"job":jobName,"jobTask":jobKind,"jobID":jobIdentifier,"jobPlan":jobPlan,"jobPlanIndex":jobPlanIndex,"notice":notice,"undo":!history.isEmpty,"redo":!future.isEmpty,"revision":revision,"lastExport":lastExport,"guidesReady":project.guideKey==project.desiredGuideKey(),"chordProviders":providers,"exploreAdaptation":true,"sheetClockPending":waitingForClock])
        sendTransport()
    }
    func changed(invalidate:Bool=true) throws {
        if invalidate {project.preparation?.fingerprint=nil;project.preparation?.validatedAt=nil;project.structureProposal=nil}
        revision += 1;try save();sendState()
    }
    func savePlayback() throws {
        project.preparation=Preparation(rate:Double(audio.rate),pitch:Double(audio.pitch),mode:audio.mode)
        try changed()
    }
    func remember() {history.append(project);if history.count > 80{history.removeFirst()};future=[]}
    func save() throws {if let root=root {try project.save(root)}}
    @objc func saveAction(){perform{try self.save();self.notice=uiText("Projet enregistré sur ce Mac.", "Project saved on this Mac.");self.sendState()}}
    func perform(_ work:() throws -> Void) {
        let before=project,oldRoot=root,oldHistory=history,oldFuture=future,oldRevision=revision
        do{try work()}catch{
            // A rejected edit must not leave an invalid in-memory project behind.
            if project.id==before.id,root==oldRoot {
                let modified=(try? JSONEncoder().encode(project)) != (try? JSONEncoder().encode(before))
                project=before;history=oldHistory;future=oldFuture;revision=oldRevision
                if modified{try? reloadAudio();try? save()}
            }
            StudioDiagnostics.shared.event("error",["message":error.localizedDescription]);notice=error.localizedDescription;sendState()
        }
    }
    func requireIdle() throws {
        if busy || recorder.running || recordPending {throw StudioError(uiText("Termine le traitement ou la prise avant de changer de projet.", "Finish processing or recording before changing projects."))}
    }
    func load(_ url:URL,prepareGuides:Bool=true) throws {
        guard !pendingTrashedProjects().contains(url.standardizedFileURL) else{throw StudioError(uiText("Ce morceau est dans la corbeille BandStudio. Restaure-le depuis Mes morceaux pour l’ouvrir.", "This song is in the BandStudio trash. Restore it from My songs to open it."))}
        try requireIdle()
        var p=try StudioProject.load(url)
        if p.sectionGridVersion==1 {
            let migration=Process();migration.executableURL=runtime.appendingPathComponent(".venv/bin/python")
            migration.arguments=[runtime.appendingPathComponent("section_grid_rollback.py").path,"--rollback",url.path]
            migration.standardOutput=FileHandle.nullDevice;let errors=Pipe();migration.standardError=errors
            try migration.run();let detail=errors.fileHandleForReading.readDataToEndOfFile();migration.waitUntilExit()
            guard migration.terminationStatus==0 else {throw StudioError(uiText("La restauration des sections n’a pas abouti. ", "Could not restore the sections. ")+(String(data:detail,encoding:.utf8) ?? ""))}
            p=try StudioProject.load(url)
        }
        try audio.load(p,root:url);audio.loop=false
        requestedClockBasis=nil;clockRequest=nil
        project=p;root=url;history=[];future=[];notice="";lastExport="";revision += 1
        audio.rate=1;audio.pitch=0;audio.stretch.pitch=0
        if let prep=p.preparation {audio.rate=Float(prep.rate);audio.pitch=Float(prep.pitch);audio.mode=prep.mode;audio.stretch.pitch=Float(prep.pitch)*100;audio.applyMix()}
        UserDefaults.standard.set(url.path,forKey:"project");sendState()
        let identity=project.id
        if prepareGuides {DispatchQueue.main.async {[weak self] in
            guard let self=self,self.project.id==identity,!self.busy,self.project.duration>0 else{return}
            self.perform{try self.withGuides{
                self.sendState()
                if !self.project.analysisDone("lyricscorrect"),FileManager.default.fileExists(atPath:self.runtime.appendingPathComponent(".venv-words/bin/python").path) {
                    try self.runAnalysis("lyricscorrect",model:"htdemucs",language:"auto")
                }
            }}
        }}
    }
    func safeName(_ raw:String)->String {
        let clean=raw.components(separatedBy:CharacterSet(charactersIn:"/:\0")).joined(separator:"-")
        return String(clean.prefix(120)).isEmpty ? uiText("Morceau", "Song") : String(clean.prefix(120))
    }
    @objc func importSong() {chooseAudio(new:true,prepare:true)}
    func chooseAudio(new:Bool,prepare:Bool=false) {
        perform {
            try requireIdle()
            let panel=NSOpenPanel();panel.canChooseDirectories=false;panel.allowsMultipleSelection = !new
            // FFmpeg probes the file itself; do not hide uncommon supported formats by extension.
            panel.allowsOtherFileTypes=true
            panel.message=new ? uiText("Choisis le morceau à travailler.", "Choose a song to work on.") : uiText("Choisis les pistes à ajouter, alignées au début du morceau.", "Choose tracks to add at the start of the song.")
            panel.beginSheetModal(for:window){[weak self] answer in
                guard let self=self,answer == .OK else{return}
                self.importFiles(panel.urls,new:new,prepare:prepare)
            }
        }
    }
    func importFiles(_ urls:[URL],new:Bool,prepare:Bool=false) {
        guard !urls.isEmpty else{return}
        busy=true;audio.pause();notice=uiText("Import des fichiers audio…", "Importing audio files…");sendState()
        let current=project,currentRoot=root
        let importedTitle=pendingImportTitle,importedURL=pendingSourceURL,artwork=pendingArtwork,metadata=pendingMusicMetadata
        pendingImportTitle=nil;pendingSourceURL="";pendingArtwork=nil;pendingMusicMetadata="{}"
        DispatchQueue.global(qos:.userInitiated).async {
            do {
                var p=new ? StudioProject() : current
                let dest:URL
                if new {
                    if StudioLanguage.current == "en" { p.settings.language="en";p.settings.voice="Samantha" }
                    if let data=try? Data(contentsOf:self.library.appendingPathComponent("defaults.json")),let settings=try? JSONDecoder().decode(GuideSettings.self,from:data){try settings.validate();p.settings=settings}
                    p.settings=p.settings.forNewSong()
                    p.name=self.safeName(importedTitle ?? urls[0].deletingPathExtension().lastPathComponent)
                    p.sourceURL=importedURL
                    var candidate=self.library.appendingPathComponent(p.name+".bandstudio")
                    if FileManager.default.fileExists(atPath:candidate.path){candidate=self.library.appendingPathComponent(p.name+" "+String(p.id.prefix(6))+".bandstudio")}
                    dest=candidate
                } else {guard let existing=currentRoot else{throw StudioError(uiText("Importe d’abord un morceau.", "Import a song first."))};dest=existing}
                try FileManager.default.createDirectory(at:dest.appendingPathComponent("Audio"),withIntermediateDirectories:true)
                for u in urls {
                    // Decode to native PCM once: inference and playback use the same exact timeline.
                    let relative="Audio/"+UUID().uuidString+".wav"
                    let target=dest.appendingPathComponent(relative)
                    try self.decodeFile(u,to:target)
                    let (duration,peaks)=try inspectAudio(target)
                    let name=u.deletingPathExtension().lastPathComponent
                    let role=new ? "source" : Self.role(name)
                    p.tracks.append(Track(name:new ? "Original" : name,file:relative,role:role,duration:duration,peaks:peaks))
                }
                if new {_ = try? self.catalogCall(["extract",dest.path,artwork ?? urls[0].path,self.runtime.path])}
                p.preparation?.fingerprint=nil;p.preparation?.validatedAt=nil;try p.save(dest)
                if new {_ = try? self.catalogCall(["seed",dest.path,urls[0].path,self.runtime.path,metadata])}
                DispatchQueue.main.async {
                    self.busy=false
                    self.perform{
                        try self.load(dest,prepareGuides:!new)
                        if new && prepare {try self.prepareAll([:])}
                        else if new {try self.calibrateImportedSong()}
                        else {self.notice=uiText("Pistes importées.", "Tracks imported.");self.sendState()}
                    }
                }
            } catch {DispatchQueue.main.async{self.busy=false;self.notice=error.localizedDescription;self.sendState()}}
        }
    }
    static func role(_ name:String)->String {
        let n=name.lowercased()
        for (role,words) in [("drums",["drum","batterie"]),("bass",["bass","basse"]),("vocals",["vocal","chant","voix"]),("guitar",["guitar","guitare"]),("piano",["piano","clavier"])] {
            if words.contains(where:{n.contains($0)}){return role}
        };return "other"
    }
    @objc func openProject() {
        perform {
            try requireIdle();let panel=NSOpenPanel();panel.canChooseDirectories=true;panel.canChooseFiles=true
            panel.allowedFileTypes=["bandstudio","rpp"];panel.directoryURL=library;panel.message=uiText("Ouvre un projet BandStudio ou importe les pistes audio, régions et repères d’un projet REAPER.", "Open a BandStudio project or import the tracks, regions and markers from a REAPER project.")
            panel.beginSheetModal(for:window){[weak self] answer in
                guard let self=self,answer == .OK,let url=panel.url else{return}
                self.perform{if url.pathExtension.lowercased()=="rpp"{try self.importRPP(url)}else{try self.load(url)}}
            }
        }
    }
    func runAnalysis(_ kind:String,model:String,language:String="auto",quality:String="standard",reanalyze:Bool=false,chordSource:String="",completion:(() throws -> Void)?=nil) throws {
        guard ["grid","structure","separate","drumsep","lyrics","lyricscorrect","chords","drums"].contains(kind),["htdemucs","htdemucs_6s","htdemucs_ft"].contains(model) else {throw StudioError(uiText("Traitement inconnu.", "Unknown task."))}
        if !reanalyze && project.analysisDone(kind) {notice=uiText("Analyse déjà disponible et résultat protégé. Les corrections et validations sont conservées.", "Analysis already exists and is protected. Your corrections and approvals have been kept.");sendState();try completion?();return}
        if kind == "grid" && project.gridLocked {throw StudioError(uiText("Le calage est protégé. Décoche « Protéger le calage » dans Click & cues avant de relancer.", "Timing is locked. Clear Protect timing in the metronome settings before running detection again."))}
        let desired=["lyrics","lyricscorrect"].contains(kind) ? (project.tracks.contains{$0.role=="vocal_lead"} ? "vocal_lead" : "vocals") : (["drums","drumsep"].contains(kind) ? "drums" : "source")
        guard let root=root,let source=project.tracks.first(where:{$0.role==desired}) ?? (["drums","drumsep"].contains(kind) ? nil : project.tracks.first(where:{$0.role == "source"})) else {throw StudioError(["drums","drumsep"].contains(kind) ? uiText("Sépare d’abord une piste batterie.", "Separate a drum track first.") : uiText("Importe d’abord un morceau.", "Import a song first."))}
        if !chordSource.isEmpty && (kind != "chords" || project.chordReference?.sources.contains(where:{$0.url==chordSource}) != true) {throw StudioError(uiText("Choisis une grille trouvée pour ce morceau.", "Choose a chart found for this song."))}
        try startJob(kind,input:project.audioURL(source,root:root),arguments:["--model",model,"--language",language,"--quality",quality]+(reanalyze ? ["--reanalyze"] : [])+(chordSource.isEmpty ? [] : ["--chord-source",chordSource])) {result in
            if ["lyrics","lyricscorrect","chords","drums"].contains(kind) {try self.applyTextAnalysis(kind == "lyricscorrect" ? "lyrics" : kind,result:result)}
            else{try self.applyAnalysis(kind,result:result,reanalyze:reanalyze);self.notice=uiText("Analyse terminée. Vérifie les nouvelles propositions à l’écoute.", "Analysis complete. Listen to check the new suggestions.")}
            try completion?()
        }
    }
    func applyAnalysis(_ kind:String,result:URL,reanalyze:Bool=false) throws {
        guard let root=root else{return}
        let data=try Data(contentsOf:result)
        let object=try JSONSerialization.jsonObject(with:data) as? [String:Any] ?? [:]
        remember()
        if kind == "grid" {
            project.applyDetectedGrid(object,offset:project.tracks.first(where:{$0.role=="source"})?.offset ?? 0,reanalyze:reanalyze)
            audio.pause();try reloadAudio()
        } else if kind == "structure" {
            let raw=try JSONSerialization.data(withJSONObject:object["sections"] ?? [])
            project.applySections(try JSONDecoder().decode([Section].self,from:raw))
        } else {
            var newTracks:[Track]=[]
            let names:[String:String]=["vocals":uiText("Chant", "Vocals"),"drums":uiText("Batterie", "Drums"),"bass":uiText("Basse", "Bass"),"guitar":uiText("Guitare", "Guitar"),"piano":"Piano","other":uiText("Autres instruments", "Other instruments"),"drum_kick":uiText("Grosse caisse", "Kick"),"drum_snare":uiText("Caisse claire", "Snare"),"drum_toms":"Toms","drum_cymbals":uiText("Cymbales et charleston", "Cymbals and hi-hat")]
            for item in object["tracks"] as? [[String:String]] ?? [] {
                guard let path=item["path"],let role=item["role"] else{continue}
                let source=URL(fileURLWithPath:path).resolvingSymlinksInPath()
                guard source.path.hasPrefix(result.deletingLastPathComponent().resolvingSymlinksInPath().path+"/") else {throw StudioError(uiText("Résultat audio invalide.", "Invalid audio result."))}
                let relative="Audio/"+UUID().uuidString+"-"+role+".wav"
                try FileManager.default.copyItem(at:source,to:root.appendingPathComponent(relative))
                let (duration,peaks)=try inspectAudio(root.appendingPathComponent(relative))
                var track=Track(name:names[role] ?? role,file:relative,role:role,duration:duration,offset:kind == "drumsep" ? (project.tracks.first(where:{$0.role=="drums"})?.offset ?? 0) : 0,peaks:peaks)
                if kind=="drumsep",let parent=project.tracks.first(where:{$0.role=="drums"}){track.gain=parent.gain;track.pan=parent.pan;track.muted=parent.muted}
                if kind=="drumsep",let old=project.tracks.first(where:{$0.role==role}){track.id=old.id;track.gain=old.gain;track.pan=old.pan;track.muted=old.muted;track.solo=old.solo}
                newTracks.append(track)
            }
            guard !newTracks.isEmpty else{throw StudioError(uiText("Aucune piste produite.", "No tracks produced."))}
            if kind=="drumsep",Set(newTracks.map(\.role)) != Set(["drum_kick","drum_snare","drum_toms","drum_cymbals"]) {throw StudioError(uiText("Séparation de batterie incomplète.", "Drum separation incomplete."))}
            if kind == "drumsep" {project.tracks=project.tracks.filter{!$0.role.hasPrefix("drum_")}+newTracks}
            else {project.tracks=project.tracks.filter{$0.role == "source" || $0.role == "take" || $0.role.hasPrefix("guide_")}+newTracks}
            try audio.load(project,root:root);audio.mode="mix";audio.applyMix()
        }
        project.analysisCompleted(kind)
        try changed()
    }
    func exportAudio() throws {
        try requireIdle();guard root != nil else{return};audio.pause()
        let panel=NSSavePanel();panel.allowedFileTypes=["wav"];panel.nameFieldStringValue=project.name+" - mix.wav"
        panel.beginSheetModal(for:window){[weak self] answer in
            guard let self=self,answer == .OK,let url=panel.url else{return}
            self.busy=true;self.notice=uiText("Export du mix…", "Exporting mix…");self.sendState()
            let start=self.audio.loop ? self.audio.loopStart : 0,end=self.audio.loop ? self.audio.loopEnd : self.project.duration
            DispatchQueue.global(qos:.userInitiated).async {
                let temporary=url.deletingLastPathComponent().appendingPathComponent(".bandstudio-export-"+UUID().uuidString+".wav")
                defer{try? FileManager.default.removeItem(at:temporary)}
                do{try self.audio.render(to:temporary,start:start,end:end,includeCount:self.project.settings.exportCount)
                    if FileManager.default.fileExists(atPath:url.path) {
                        _ = try FileManager.default.replaceItemAt(url,withItemAt:temporary)
                    } else {try FileManager.default.moveItem(at:temporary,to:url)}
                    DispatchQueue.main.async{self.busy=false;self.notice=uiText("Export audio terminé.", "Audio export complete.");self.sendState()}
                }catch{DispatchQueue.main.async{self.busy=false;self.notice=error.localizedDescription;self.sendState()}}
            }
        }
    }
    func exportCues() throws {
        guard root != nil else{return}
        let panel=NSSavePanel();panel.allowedFileTypes=["csv"];panel.nameFieldStringValue=project.name+uiText(" - repères.csv", " - markers.csv")
        panel.beginSheetModal(for:window){[weak self] result in
            guard let self=self,result == .OK,let url=panel.url else{return}
            self.perform {
                func q(_ s:String)->String {"\""+s.replacingOccurrences(of:"\"",with:"\"\"")+"\""}
                var rows=["type,debut_secondes,fin_secondes,nom"]
                rows += self.project.sections.map{"section,\($0.start),\($0.end),"+q($0.name)}
                rows += self.project.cues.map{"cue,\($0.time),\($0.time),"+q($0.name)}
                try rows.joined(separator:"\n").write(to:url,atomically:true,encoding:.utf8)
                self.notice=uiText("Repères exportés.", "Markers exported.");self.sendState()
            }
        }
    }
    func userContentController(_ controller:WKUserContentController,didReceive message:WKScriptMessage) {
        guard message.frameInfo.isMainFrame,message.frameInfo.request.url?.standardizedFileURL.path == webRoot.appendingPathComponent("index.html").standardizedFileURL.path,
              let m=message.body as? [String:Any],let command=m["command"] as? String else{return}
        let args=m["args"] as? [String:Any] ?? [:]
        if command == "batchQueue" {perform{try queueCommand(args)};return}
        if supportCommand(command,args){return}
        if command != "ready" {StudioDiagnostics.shared.event("command",["command":command,"playing":audio.running,"position":audio.current(),"busy":busy])}
        perform {
            if command == "uiLanguage", let language=args["language"] as? String, ["fr","en"].contains(language) {
                UserDefaults.standard.set(language, forKey:"BandStudioUILanguage")
                notice = language == "en" ? "Restart BandStudio to use English." : "Redémarre BandStudio pour utiliser le français."
                return
            }
            if command == "installAllEngines" {openEngineInstaller();return}
            if command == "artwork" {try artworkCommand(args);return}
            if command == "ready" {frontendReady=true;sendState();sendUpdate();try startQueue();send(queueState);offerEngineUpdate();if automaticUpdates{checkUpdates()};return}
            if command == "import" {chooseAudio(new:true,prepare:args["prepare"] as? Bool ?? true);return}
            if command == "open" {openProject();return}
            if ["bandpilot","bridge","studioControl","record","newSession","captureSettings"].contains(command) {
                throw StudioError(uiText("BandStudio prépare les morceaux. L’enregistrement se poursuit dans REAPER.", "Prepare the song in BandStudio and continue recording in REAPER."))
            }
            if command == "audioSettings" {NSWorkspace.shared.open(URL(string:"x-apple.systempreferences:com.apple.Sound-Settings.extension")!);return}
            if ["renameProject","deleteProject","restoreProject","projectArtwork"].contains(command) {try catalogCommand(command,args);return}
            if command == "library" {
                guard let path=args["path"] as? String,projectList().contains(where:{$0["path"] == path}) else{return}
                try load(URL(fileURLWithPath:path));return
            }
            guard m["projectID"] as? String == project.id else {throw StudioError(uiText("Le projet a changé. Recommence ton action.", "The project has changed. Try again."))}
            if command == "chordSourceOpen" {
                guard let link=args["url"] as? String,project.chordReference?.sources.contains(where:{$0.url==link}) == true,
                      let url=URL(string:link),url.scheme=="https",url.host != nil,url.user==nil,url.password==nil else{throw StudioError(uiText("Source d’accords invalide.", "Invalid chord source."))}
                guard NSWorkspace.shared.open(url) else{throw StudioError(uiText("Impossible d’ouvrir la grille.", "Could not open the chart."))};return
            }
            if command == "referenceSearch" {
                guard root != nil,let kind=args["kind"] as? String,["chords","lyrics"].contains(kind),
                      let query=args["query"] as? String,!query.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty else{throw StudioError(uiText("Précise le titre du morceau.", "Enter the song title."))}
                let target=try ChordProvider.searchURL(query:query,kind:kind,provider:args["provider"] as? String ?? "")
                guard NSWorkspace.shared.open(target) else{throw StudioError(uiText("Impossible d’ouvrir le navigateur.", "Could not open the browser."))}
                return
            }
            if command == "cancel" {transportGeneration += 1;job?.terminate();job=nil;return}
            if command == "reveal" {if let root=root{NSWorkspace.shared.activateFileViewerSelecting([root])};return}
            if busy && job == nil {throw StudioError(uiText("Patiente pendant l’import ou l’export audio.", "Wait for audio import or export to finish."))}
            if busy && !["stop","seek","play","loop","showExport","save"].contains(command) {
                throw StudioError(uiText("Termine ou annule le traitement avant de modifier la préparation.", "Finish or cancel the task before editing the preparation."))
            }
            if recordPending && !["stop","studioControl"].contains(command) {throw StudioError(uiText("Termine l’autorisation du microphone avant de continuer.", "Finish granting microphone access first."))}
            if recorder.running && !["stop","record","studioControl"].contains(command) {throw StudioError(uiText("Arrête la prise avant cette modification.", "Stop recording before making this change."))}
            switch command {
            case "captureCuePosition":
                guard let request=args["request"] as? String else{return}
                send(["type":"cuePosition","projectID":project.id,"request":request,"time":audio.current()]);return
            case "creative":try creativeTask(args)
            case "captureSettings":try setCapture(args)
            case "newSession":try newSession(args["name"] as? String ?? uiText("Répétition", "Rehearsal"))

            case "play":if audio.running{audio.pause()}else{transportOrigin=audio.position;try withGuides(afterPreparation{try self.audio.play()})}
            case "stop":transportGeneration += 1;recordPending=false;recordRequest="";if recorder.running{try stopRecord()}else{audio.pause();audio.position=audio.loop ? audio.loopStart : 0}
            case "record":if recorder.running{try stopRecord()}else if project.capture.mode=="live"{try startRecord()}else{try withGuides(afterPreparation{try self.startRecord()})}
            case "seek":try audio.seek(number(args,"time",range:0...project.duration))
            case "rate":
                let r=try number(args,"value",range:0.5...1.5);let pos=audio.current(),playing=audio.running
                let tail=audio.previewTail, inTail=audio.playingPreviewTail
                let preview=inTail ? tail?.upperBound : audio.previewEnd
                audio.pause();audio.position=pos;audio.rate=Float(r);try savePlayback();if playing{try audio.play(withCount:preview == nil,until:preview,then:inTail ? nil : tail)}
            case "pitch":
                let value=try number(args,"value",range:-12...12);audio.pitch=Float(value);audio.configureTimeEffects();try savePlayback()
            case "mode":
                guard let mode=args["value"] as? String,Listening.valid(mode) else{return}
                if mode == "original" && !project.tracks.contains(where:{$0.role == "source"}){throw StudioError(uiText("Ce projet ne contient pas de piste originale.", "This project has no original track."))}
                if mode != "original" && !project.tracks.contains(where:{$0.role != "source"}){throw StudioError(uiText("Sépare les instruments ou ajoute des pistes pour utiliser le mix.", "Separate the instruments or add tracks to use the mix."))}
                if let instrument=Listening.target(mode),!project.tracks.contains(where:{Listening.matches($0.role,instrument)}){throw StudioError(uiText("Sépare cet instrument ou ajoute sa piste avant d’utiliser ce mode.", "Separate this instrument or add its track before using this mode."))}
                audio.mode=mode;audio.applyMix();try savePlayback()
            case "loop":try audio.configureLoop(on:args["on"] as? Bool ?? false,start:number(args,"start",range:0...project.duration),end:number(args,"end",range:0...project.duration))
            case "track":
                guard let id=args["id"] as? String,let index=project.tracks.firstIndex(where:{$0.id == id}) else{return}
                remember()
                if let name=args["name"] as? String,!name.isEmpty{project.tracks[index].name=String(name.prefix(120))}
                if args["gain"] != nil{project.tracks[index].gain=Float(try number(args,"gain",range:0...2))}
                if args["pan"] != nil{project.tracks[index].pan=Float(try number(args,"pan",range:-1...1))}
                if let muted=args["muted"] as? Bool{project.tracks[index].muted=muted}
                if let solo=args["solo"] as? Bool{project.tracks[index].solo=solo}
                if args["offset"] != nil {
                    project.tracks[index].offset=try number(args,"offset",range:-120...43200)
                    try project.validate();try reloadAudio()
                }
                if let role=args["role"] as? String,["drums","drum_kick","drum_snare","drum_toms","drum_cymbals","vocal_lead","vocal_backing","bass","vocals","guitar","piano","other","take"].contains(role),project.tracks[index].role != "source"{project.tracks[index].role=role}
                audio.project=project;audio.applyMix();try changed()
            case "section":
                let start=try number(args,"start",range:0...project.duration),end=try number(args,"end",range:0...project.duration)
                guard end > start,let name=args["name"] as? String,!name.trimmingCharacters(in:.whitespaces).isEmpty else {throw StudioError(uiText("Donne un nom et une plage valide à la section.", "Enter a section name and a valid range."))}
                let id=args["id"] as? String ?? UUID().uuidString
                guard !project.sections.contains(where:{$0.id != id && $0.start < end && $0.end > start}) else{throw StudioError(uiText("Cette section chevauche une autre section. Ajuste ses limites.", "This section overlaps another one. Adjust its boundaries."))}
                remember();project.sections.removeAll{$0.id == id}
                project.sections.append(Section(id:id,start:start,end:end,name:String(name.prefix(120)),locked:args["locked"] as? Bool ?? true,origin:"manual",callText:args["callText"] as? String,announce:args["announce"] as? Bool))
                project.sections.sort{$0.start < $1.start};try changed()
            case "deleteSection":remember();project.sections.removeAll{$0.id == args["id"] as? String};try changed()
            case "splitSection","mergeSection":try editStructure(command,args:args)
            case "cue":
                let time=try number(args,"time",range:0...project.duration)
                guard let name=args["name"] as? String,!name.isEmpty else{return}
                remember();let id=args["id"] as? String ?? UUID().uuidString;project.cues.removeAll{$0.id == id}
                project.cues.append(Cue(id:id,time:time,name:String(name.prefix(160)),callText:args["callText"] as? String,announce:args["announce"] as? Bool));project.cues.sort{$0.time < $1.time};try changed()
            case "deleteCue":remember();project.cues.removeAll{$0.id == args["id"] as? String};try changed()
            case "notes":remember();project.notes=String((args["value"] as? String ?? "").prefix(20000));try changed()
            case "save":try save();notice=uiText("Projet enregistré.", "Project saved.");sendState()
            case "undo","redo":
                try requireIdle()
                if command == "undo",let previous=history.popLast(){future.append(project);project=previous}
                if command == "redo",let next=future.popLast(){history.append(project);project=next}
                if let root=root{try audio.load(project,root:root)};try changed()
            case "addTracks":chooseAudio(new:false)
            case "prepareAll":try prepareAll(args)
            case "analyze":try runAnalysis(args["kind"] as? String ?? "grid",model:args["model"] as? String ?? "htdemucs",language:args["language"] as? String ?? "auto",quality:args["quality"] as? String ?? "standard",reanalyze:args["reanalyze"] as? Bool == true,chordSource:args["sourceURL"] as? String ?? "")
            case "export":try withGuides{try self.exportAudio()}
            case "exportCues":try exportCues()
            case "guideMix":try guideMix(args)
            case "moveMarker","reviewMarker":try editMarker(args,review:command=="reviewMarker")
            case "alignPassage","passageVariant":try editPassage(command,args)
            case "previewJoin":
                try requireIdle()
                let a=try number(args,"start",range:0...project.duration),b=try number(args,"end",range:0...project.duration)
                guard b-a>=0.05,let edit=args["edit"] as? String,["cut","repeat"].contains(edit) else{return}
                let left=edit=="cut" ? a : b,right=edit=="cut" ? b : a
                let start=max(0,left-2),end=min(edit=="cut" ? project.duration : b,right+2)
                guard left>start || end>right else{throw StudioError(uiText("La coupe enlève tout le morceau.", "The cut removes the entire song."))}
                audio.pause()
                try withGuides(afterPreparation {
                    if left>start {
                        self.audio.position=start
                        try self.audio.play(withCount:false,until:left,then:end>right ? right..<end : nil)
                    } else {self.audio.position=right;try self.audio.play(withCount:false,until:end)}
                })
            case "auditionOnce":
                try requireIdle()
                let a=try number(args,"start",range:0...project.duration),b=try number(args,"end",range:0...project.duration)
                guard b-a >= 0.05 else{return}
                audio.pause()
                try withGuides(afterPreparation{self.audio.position=a;try self.audio.play(withCount:false,until:b)})
            case "audition":
                let start=try number(args,"start",range:0...project.duration),end=try number(args,"end",range:0...project.duration)
                guard end>start+0.05 else{throw StudioError(uiText("Choisis un passage à écouter.", "Choose a passage to play."))}
                audio.pause();audio.loop=true;audio.loopStart=start;audio.loopEnd=end;audio.position=start
                try withGuides(afterPreparation{try self.audio.play(withCount:false)})
            case "settings":try settingsCommand(args)
            case "saveDefaults":
                try JSONEncoder().encode(project.settings).write(to:library.appendingPathComponent("defaults.json"),options:.atomic)
                notice=uiText("Les futurs imports utiliseront les réglages actuels de ce morceau.", "Future imports will use this song’s current settings.");sendState()
            case "setlist":try updateSetlist(args)
            case "drumHit":try editDrum(args)
            case "deleteTrack":
                guard let id=args["id"] as? String,let t=project.tracks.first(where:{$0.id==id}),!t.role.hasPrefix("guide_") else{return}
                guard project.tracks.filter({!$0.role.hasPrefix("guide_")}).count>1 else{throw StudioError(uiText("Conserve au moins une piste audio dans le morceau.", "Keep at least one audio track in the song."))}
                remember();project.tracks.removeAll{$0.id==id}
                project.sections=project.sections.compactMap{s in var x=s;x.end=min(x.end,self.project.duration);return x.start<x.end ? x:nil}
                project.cues.removeAll{$0.time>self.project.duration};project.beats.removeAll{$0>self.project.duration}
                project.lyrics.removeAll{$0.end>self.project.duration};project.chords.removeAll{$0.end>self.project.duration};project.drumHits.removeAll{$0.time>self.project.duration}
                try reloadAudio();try changed()
            case "guides":try requireIdle();audio.pause();try withGuides(force:true){self.notice=uiText("Les guides ont été recalculés.", "Guides recalculated.");self.sendState()}
            case "validateProject":
                guard args["reviewed"] as? Bool == true else {throw StudioError(uiText("Confirme l’écoute et les repères dans Valider & envoyer.", "Confirm your listening review and markers in Review & send."))}
                try validatePreparation()
            case "reviewStructure":try reviewStructure(args)
            case "dismissStructure":
                try requireIdle()
                guard let proposal=project.structureProposal,args["proposalID"] as? String == proposal.id else {throw StudioError(uiText("Cette proposition n’est plus disponible.", "This suggestion is no longer available."))}
                if let root=root {try StudioLearning.keepStructure(root,proposal)}
                project.structureProposal=nil;try changed(invalidate:false);notice=uiText("Parcours actuel conservé.", "Current arrangement kept.")
            case "exportStructure":try exportStructure(args)
            case "applyStructure":try applyStructure(args)
            case "exportShow":
                try requireIdle()
                let options = try JSONSerialization.data(withJSONObject:args)
                try startJob("showExport", arguments:["--options",String(decoding:options,as:UTF8.self)]) { result in
                    let value = try JSONSerialization.jsonObject(with:Data(contentsOf:result)) as? [String:Any]
                    guard let path = value?["path"] as? String else { throw StudioError(uiText("Export incomplet.", "Incomplete export.")) }
                    self.lastExport = path
                    self.notice = uiText("Export terminé. Afficher l’export ouvre le dossier.", "Export complete. Show export opens the folder.")
                }
            case "reaper":try exportRPP(open:args["open"] as? Bool ?? false,preflight:args["preflight"] as? Bool == true)
            case "showExport":if !lastExport.isEmpty{NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath:lastExport)])}
            case "annotation":try annotation(args)
            case "studioTask":try advancedTask(args)
            case "musicSettings":try musicSettings(args)
            case "phone":try phoneCommand(args)
            case "midi":try startJob("midi"){result in
                let obj=try JSONSerialization.jsonObject(with:Data(contentsOf:result)) as? [String:Any] ?? [:]
                self.lastExport=obj["path"] as? String ?? "";self.notice=uiText("Fichier MIDI de batterie créé. Afficher l’export permet de le retrouver.", "Drum MIDI file created. Choose Show export to find it.")
            }
            default:break
            }
            sendTransport()
        }
    }
    func number(_ args:[String:Any],_ key:String,range:ClosedRange<Double>) throws -> Double {
        guard let value=args[key] as? Double,value.isFinite,range.contains(value) else{throw StudioError(uiText("Valeur invalide : ", "Invalid value: ")+key)};return value
    }
    func webView(_ webView:WKWebView,didStartProvisionalNavigation navigation:WKNavigation!){frontendReady=false}
    func webView(_ webView:WKWebView,decidePolicyFor action:WKNavigationAction,decisionHandler:@escaping(WKNavigationActionPolicy)->Void) {
        let allowed=action.targetFrame?.isMainFrame == true && action.request.url?.isFileURL == true && action.request.url?.standardizedFileURL.path == webRoot.appendingPathComponent("index.html").standardizedFileURL.path
        decisionHandler(allowed ? .allow : .cancel)
    }
    func webView(_ webView:WKWebView,runOpenPanelWith parameters:WKOpenPanelParameters,initiatedByFrame frame:WKFrameInfo,completionHandler:@escaping ([URL]?)->Void) {
        guard frame.isMainFrame,frame.request.url?.isFileURL == true,frame.request.url?.standardizedFileURL.path == webRoot.appendingPathComponent("index.html").standardizedFileURL.path else{completionHandler(nil);return}
        let panel=NSOpenPanel();panel.canChooseDirectories=parameters.allowsDirectories;panel.allowsMultipleSelection=parameters.allowsMultipleSelection
        panel.beginSheetModal(for:window){result in completionHandler(result == .OK ? panel.urls : nil)}
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender:NSApplication)->Bool{true}
    func application(_ application:NSApplication,open urls:[URL]) {
        guard let url=urls.first, url.isFileURL,url.pathExtension=="bandstudio" else{return}
        if window == nil{pendingProject=url}else{perform{try load(url)}}
    }
    func applicationShouldTerminate(_ sender:NSApplication)->NSApplication.TerminateReply {
        if recorder.running {do{try stopRecord()}catch{notice=error.localizedDescription;sendState();return .terminateCancel}}
        if busy {
            let alert=NSAlert();alert.messageText=uiText("Un traitement est en cours", "A task is running");alert.informativeText=uiText("Arrêter le traitement et quitter ? Le projet enregistré sera conservé.", "Stop the task and quit? Your saved project will be kept.")
            alert.addButton(withTitle:uiText("Continuer à travailler", "Keep working"));alert.addButton(withTitle:uiText("Arrêter et quitter", "Stop and quit"))
            if alert.runModal() != .alertSecondButtonReturn{return .terminateCancel}
        }
        do{try save()}catch{notice=error.localizedDescription;sendState();return .terminateCancel}
        return .terminateNow
    }
    func applicationWillTerminate(_ notification:Notification){quitting=true;closeQueue();applyUpdateAfterExit();timer?.invalidate();audio.pause();job?.terminate();phoneProcess?.terminate()}
}
