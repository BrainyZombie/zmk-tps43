import Cocoa
import WebKit

final class Viewer: NSObject, NSApplicationDelegate, WKNavigationDelegate, NSWindowDelegate, WKScriptMessageHandler {
    let root = Bundle.main.bundleURL.deletingLastPathComponent().deletingLastPathComponent()
    let check = CommandLine.arguments.contains("--check")
    var window: NSWindow!
    var web: WKWebView!
    var reader: Process?
    let controls = Pipe()

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.name == "tune", message.frameInfo.isMainFrame,
              let values = message.body as? [Int], (values.count == 1 || values.count == 7 || values.count == 8),
              reader?.isRunning == true, var data = try? JSONEncoder().encode(values) else { return }
        data.append(10)
        try? controls.fileHandleForWriting.write(contentsOf:data)
    }
    var busy = false
    var pending = [String]()
    var skipped = 0

    func applicationDidFinishLaunching(_ note: Notification) {
        let menu = NSMenu()
        let item = menu.addItem(withTitle: "Live", action: nil, keyEquivalent: "")
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "Close window", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
        appMenu.addItem(withTitle: "Quit TPS43 Live", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        item.submenu = appMenu
        NSApp.mainMenu = menu

        window = NSWindow(contentRect: NSRect(x:0,y:0,width:1100,height:730),
            styleMask: [.titled,.closable,.miniaturizable,.resizable], backing:.buffered,defer:false)
        window.title = "TPS43 Live"
        window.appearance = NSAppearance(named:.darkAqua)
        window.contentMinSize = NSSize(width:850,height:615)
        window.isReleasedWhenClosed = false
        window.delegate = self
        window.center()
        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .nonPersistent()
        configuration.userContentController.add(self, name:"tune")
        web = WKWebView(frame: window.contentView!.bounds,configuration:configuration)
        web.navigationDelegate = self
        web.setValue(false,forKey:"drawsBackground")
        window.contentView = web
        let html = try! String(contentsOf:root.appendingPathComponent("viewer/live.html"),encoding:.utf8)
        web.loadHTMLString(html,baseURL:nil)
        if !check {
            window.makeKeyAndOrderFront(nil)
            NSApp.activate(ignoringOtherApps:true)
        }
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        if reader != nil { return }
        let child = Process()
        child.executableURL = root.appendingPathComponent(".venv/bin/python")
        child.arguments = ["-u","live.py"]
        child.currentDirectoryURL = root
        let pipe = Pipe()
        child.standardOutput = pipe
        child.standardInput = controls
        child.environment = ProcessInfo.processInfo.environment.merging(["TPS43_CONTROLS":"1"]) { _,new in new }
        reader = child
        do { try child.run() } catch { fatalError(error.localizedDescription) }
        DispatchQueue.global(qos:.userInteractive).async {
            var buffer = Data()
            while true {
                let chunk = pipe.fileHandleForReading.availableData
                if chunk.isEmpty { break }
                buffer.append(chunk)
                while let idx = buffer.firstIndex(of:10) {
                    let row = buffer[..<idx]
                    if let text = String(data:row,encoding:.utf8) {
                        DispatchQueue.main.async { self.accept(text) }
                    }
                    buffer.removeSubrange(...idx)
                }
            }
            DispatchQueue.main.async { self.accept("{\"offline\":\"Reader stopped. Reopen the viewer.\"}") }
        }
        if CommandLine.arguments.contains("--axes") {
            webView.evaluateJavaScript("tabs(false,true)")
        }
        if !check {
            DispatchQueue.main.asyncAfter(deadline:.now()+3) {
                webView.evaluateJavaScript("window.health()") { value, error in
                    print("Viewer startup",value ?? "no data", error?.localizedDescription ?? "")
                    fflush(stdout)
                }
            }
        }
        if check {
            DispatchQueue.main.asyncAfter(deadline:.now()+2.5) {
                webView.evaluateJavaScript("render(performance.now(),true);window.health()") { value, error in
                    print("Live WebKit check",value ?? "no data",error?.localizedDescription ?? "")
                    self.snapshot("idle") {
                        let test = try! String(contentsOf:self.root.appendingPathComponent("viewer/check.js"),encoding:.utf8)
                        webView.evaluateJavaScript(test) { _,_ in
                            self.snapshot("fixture") {
                                webView.evaluateJavaScript("tabs(true)") { _,_ in
                                    self.snapshot("tune") { NSApp.terminate(nil) }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    func snapshot(_ name:String, then:@escaping ()->Void) {
        web.takeSnapshot(with:nil) { image,_ in
            if let data=image?.tiffRepresentation,let png=NSBitmapImageRep(data:data)?.representation(using:.png,properties:[:]) {
                try? png.write(to:self.root.appendingPathComponent("build/view-"+name+".png"))
            }
            then()
        }
    }

    func accept(_ row:String) {
        // While WebKit is drawing, batch only a few recent samples.
        if pending.count >= 6 {
            if let index = pending.firstIndex(where: { $0.contains("\"seq\"") }) {
                pending.remove(at:index)
                skipped += 1
            } else { pending.removeFirst() }
        }
        pending.append(row)
        flush()
    }
    func flush() {
        guard !busy && !pending.isEmpty else { return }
        busy=true
        let messages=pending
        pending.removeAll(keepingCapacity:true)
        web.callAsyncJavaScript("window.receive(rows, skipped)",arguments:["rows":messages,"skipped":skipped],in:nil,in:.page) { result in
            self.busy=false
            if case .failure(let error)=result { NSLog("Web view error: %@",error.localizedDescription) }
            self.flush()
        }
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender:NSApplication)->Bool { true }
    func applicationWillTerminate(_ note:Notification) {
        if reader?.isRunning == true { reader?.terminate() }
    }
}
let app=NSApplication.shared
let delegate=Viewer()
app.setActivationPolicy(delegate.check ? .accessory : .regular)
app.delegate=delegate
app.run()
