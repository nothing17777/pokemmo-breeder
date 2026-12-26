// Reads PokeMMO's PC box with Apple's built-in Vision.
//   ocr image.png              -> JSON list of text boxes
//   ocr --video in.mov outdir  -> one JSON object per line: progress, then one per panel change
import AppKit
import AVFoundation
import Foundation
import Vision

func fail(_ s: String) -> Never { FileHandle.standardError.write((s + "\n").data(using: .utf8)!); exit(1) }
func emit(_ o: Any) {
    FileHandle.standardOutput.write(try! JSONSerialization.data(withJSONObject: o) + "\n".data(using: .utf8)!)
}

/// Enlarge (game text is tiny) and read. Also counts pink/blue beside the name: the gender sign isn't read as text.
func read(_ image: CGImage, scale: CGFloat) -> [[String: Any]] {
    let w = Int(CGFloat(image.width) * scale), h = Int(CGFloat(image.height) * scale)
    let ctx = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: 0,
                        space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    ctx.interpolationQuality = .high
    ctx.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
    let px = ctx.data!.bindMemory(to: UInt8.self, capacity: ctx.bytesPerRow * h)
    func gender(_ b: CGRect) -> (Int, Int) {
        let x0 = max(0, Int((b.minX + b.width * 0.6) * CGFloat(w)))
        let x1 = min(w - 1, Int(b.maxX * CGFloat(w) + b.height * CGFloat(h) * 1.5))
        let y0 = max(0, Int((1 - b.maxY) * CGFloat(h))), y1 = min(h - 1, Int((1 - b.minY) * CGFloat(h)))
        var pink = 0, blue = 0
        guard x0 < x1, y0 < y1 else { return (0, 0) }
        for y in y0...y1 {
            for x in x0...x1 {
                let i = y * ctx.bytesPerRow + x * 4
                let r = Int(px[i]), g = Int(px[i + 1]), bl = Int(px[i + 2])
                if r > 170 && r - g > 70 && bl > g { pink += 1 }
                if bl > 170 && bl - r > 70 { blue += 1 }
            }
        }
        return (pink, blue)
    }
    /// Share of the letters drawn in gold, per 100 bright pixels: hidden abilities are.
    func gold(_ b: CGRect) -> Int {
        var n = 0, all = 0
        for y in max(0, Int((1 - b.maxY) * CGFloat(h)))..<max(1, min(h, Int((1 - b.minY) * CGFloat(h)))) {
            for x in max(0, Int(b.minX * CGFloat(w)))..<max(1, min(w, Int(b.maxX * CGFloat(w)))) {
                let i = y * ctx.bytesPerRow + x * 4
                let r = Int(px[i]), g = Int(px[i + 1]), bl = Int(px[i + 2])
                if max(r, g, bl) > 150 { all += 1; if r > 150 && r - bl > 60 && g > bl + 25 { n += 1 } }
            }
        }
        return all > 0 ? n * 100 / all : 0
    }
    /// Light blue pixels from the start of the text to a little after it: the Hidden Ability gem.
    func gem(_ b: CGRect) -> Int {
        var n = 0
        let tall = b.height * CGFloat(h), end = b.maxX * CGFloat(w) + 3 * tall
        for y in max(0, Int((1 - b.maxY) * CGFloat(h)))..<max(1, min(h, Int((1 - b.minY) * CGFloat(h)))) {
            for x in max(0, Int(b.minX * CGFloat(w)))..<max(1, min(w, Int(end))) {
                let i = y * ctx.bytesPerRow + x * 4
                let r = Int(px[i]), g = Int(px[i + 1]), bl = Int(px[i + 2])
                if bl > 160 && g > 120 && bl - r > 60 && g - r > 40 { n += 1 }
            }
        }
        return Int(CGFloat(n) * 100 / max(1, tall * tall))
    }
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.usesLanguageCorrection = false
    request.recognitionLanguages = ["en-US"]
    let picture = ctx.makeImage()!
    do { try VNImageRequestHandler(cgImage: picture, options: [:]).perform([request]) } catch {
        request.usesCPUOnly = true        // some Macs, virtual ones above all, can't use the graphics chip for this
        do { try VNImageRequestHandler(cgImage: picture, options: [:]).perform([request]) } catch {
            fail("macOS couldn't read the text in the picture: \(error.localizedDescription)")
        }
    }
    return (request.results ?? []).compactMap { o in
        guard let t = o.topCandidates(1).first else { return nil }
        let b = o.boundingBox
        let (pink, blue) = t.string.hasPrefix("L") ? gender(b) : (0, 0)
        return ["text": t.string, "x": b.minX, "y": 1 - b.maxY, "w": b.width, "h": b.height, "pink": pink, "blue": blue, "gold": gold(b), "gem": gem(b)]
    }
}

let args = CommandLine.arguments
if args.count == 2 {
    guard let image = NSImage(contentsOfFile: args[1]),
          let cg = image.cgImage(forProposedRect: nil, context: nil, hints: nil) else { fail("not a readable image") }
    emit(read(cg, scale: cg.width < 1600 ? 3 : 2))
    exit(0)
}
guard args.count == 4, args[1] == "--video" else { fail("usage") }

// ------------------------------------------------------------------- video

/// Raw pixels of one frame (BGRA).
struct Frame {
    let base: UnsafePointer<UInt8>, stride: Int, w: Int, h: Int
    func rgb(_ x: Int, _ y: Int) -> (Int, Int, Int) {
        let i = min(max(y, 0), h - 1) * stride + min(max(x, 0), w - 1) * 4
        return (Int(base[i + 2]), Int(base[i + 1]), Int(base[i]))
    }
    func crop(_ r: CGRect) -> CGImage? {
        let r = r.intersection(CGRect(x: 0, y: 0, width: w, height: h)).integral
        guard r.width > 4, r.height > 4 else { return nil }
        let rows = Int(r.height), bytes = Int(r.width) * 4
        var data = Data(capacity: rows * bytes)
        for y in 0..<rows { data.append(base + (Int(r.minY) + y) * stride + Int(r.minX) * 4, count: bytes) }
        return CGImage(width: Int(r.width), height: rows, bitsPerComponent: 8, bitsPerPixel: 32, bytesPerRow: bytes,
                       space: CGColorSpaceCreateDeviceRGB(),
                       bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.noneSkipFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue),
                       provider: CGDataProvider(data: data as CFData)!, decode: nil, shouldInterpolate: true, intent: .defaultIntent)
    }
}

/// Where things are, measured from the "IVs:" label in units of one panel row.
struct Layout {
    let x: CGFloat, y: CGFloat, p: CGFloat
    func rect(_ x0: CGFloat, _ y0: CGFloat, _ x1: CGFloat, _ y1: CGFloat) -> CGRect {
        CGRect(x: x + x0 * p, y: y + y0 * p, width: (x1 - x0) * p, height: (y1 - y0) * p)
    }
    var panel: CGRect { rect(-1.25, -2.75, 7.9, 9.5) }
    var whole: CGRect { rect(-1.25, -9.9, 7.9, 9.5) }
    var title: CGRect { rect(8.3, -9.9, 31.5, -8.1) }
    func cell(_ r: Int, _ c: Int) -> CGPoint { CGPoint(x: x + (9.13 + 2.1 * CGFloat(c)) * p, y: y + (-3.33 + 1.767 * CGFloat(r)) * p) }
}

func findLayout(_ f: Frame) -> Layout? {
    guard let cg = f.crop(CGRect(x: 0, y: 0, width: f.w, height: f.h)) else { return nil }
    var mid: [String: CGPoint] = [:]
    for b in read(cg, scale: f.w < 1600 ? 3 : 2) {
        let t = (b["text"] as! String).lowercased()
        for k in ["ivs", "nature", "ability"] where t.hasPrefix(k) {
            let h = b["h"] as! CGFloat, x = b["x"] as! CGFloat, y = b["y"] as! CGFloat, w = b["w"] as! CGFloat
            if t.count < 10 { mid[k] = CGPoint(x: (x + w / 2) * CGFloat(f.w), y: (y + h / 2) * CGFloat(f.h)) }
        }
    }
    guard let a = mid["ivs"], let b = mid["nature"] ?? mid["ability"] else { return nil }
    let p = (b.y - a.y) / (mid["nature"] != nil ? 2 : 3)
    return p > 8 ? Layout(x: a.x, y: a.y, p: p) : nil
}

func frames(_ url: URL, every: Double = 0, _ body: (Frame, Double) -> Bool) {
    let asset = AVURLAsset(url: url)
    guard let track = asset.tracks(withMediaType: .video).first, let reader = try? AVAssetReader(asset: asset) else {
        fail("That doesn't look like a video I can open.")
    }
    let out = AVAssetReaderTrackOutput(track: track, outputSettings: [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA])
    out.alwaysCopiesSampleData = false
    reader.add(out)
    reader.startReading()
    var next = 0.0, go = true
    while go, let s = out.copyNextSampleBuffer() {
        autoreleasepool {
            let t = CMSampleBufferGetPresentationTimeStamp(s).seconds
            guard t >= next, let pb = CMSampleBufferGetImageBuffer(s) else { return }
            next = every > 0 ? t + every : next
            CVPixelBufferLockBaseAddress(pb, .readOnly)
            go = body(Frame(base: CVPixelBufferGetBaseAddress(pb)!.assumingMemoryBound(to: UInt8.self), stride: CVPixelBufferGetBytesPerRow(pb),
                            w: CVPixelBufferGetWidth(pb), h: CVPixelBufferGetHeight(pb)), t)
            CVPixelBufferUnlockBaseAddress(pb, .readOnly)
        }
    }
    if go && reader.status == .failed { fail("macOS stopped reading the video: \(reader.error?.localizedDescription ?? "unknown error")") }
    reader.cancelReading()
}

let url = URL(fileURLWithPath: args[2]), outdir = args[3]
let length = AVURLAsset(url: url).duration.seconds
var layout: Layout?
frames(url, every: 0.7) { f, _ in layout = findLayout(f); return layout == nil }
guard let L = layout else { emit(["type": "end", "found": false]); exit(0) }

/// Brightness of a region, thinned out, to notice when it changes.
func look(_ f: Frame, _ r: CGRect) -> [UInt8] {
    var v: [UInt8] = []
    let step = max(1, Int(L.p / 26))
    for y in stride(from: Int(r.minY), to: Int(r.maxY), by: step) {
        for x in stride(from: Int(r.minX), to: Int(r.maxX), by: step) {
            let (a, b, c) = f.rgb(x, y); v.append(UInt8((a + 2 * b + c) / 4))
        }
    }
    return v
}
func changed(_ a: [UInt8], _ b: [UInt8]) -> Bool {
    if a.count != b.count { return true }
    var n = 0
    for i in 0..<a.count where abs(Int(a[i]) - Int(b[i])) > 45 { n += 1; if n > 6 { return true } }
    return false
}
/// The slot with the blue outline. Tries the last one first, since it rarely moves between frames.
func selected(_ f: Frame, _ last: Int) -> Int {
    var best = (6, -1)
    for i in (last >= 0 ? [last] : []) + Array(0..<60) {
        let r = i / 10, c = i % 10
        let m = L.cell(r, c); var n = 0
        for k in stride(from: -0.8, through: 0.8, by: 0.1) {
            for edge in [(k, -0.88), (k, 0.88), (-1.03, k), (1.03, k)] {      // top, bottom, left, right
                var hit = false
                for d in stride(from: -0.16, through: 0.16, by: 0.02) where !hit {
                    let dx = abs(edge.0) > 1 ? d : 0, dy = abs(edge.0) > 1 ? 0 : d
                    let (R, G, B) = f.rgb(Int(m.x + CGFloat(edge.0 + dx) * L.p), Int(m.y + CGFloat(edge.1 + dy) * L.p))
                    hit = B > 110 && B - R > 65 && G > R + 25
                }
                if hit { n += 1 }
            }
        }
        if n > best.0 { best = (n, i) }
        if n > 60 { break }
    }
    return best.0 > 30 ? best.1 : -1
}
/// "1" for each slot that holds something: the level number is white, bottom right.
func occupied(_ f: Frame) -> String {
    var s = ""
    for r in 0..<6 { for c in 0..<10 {
        let m = L.cell(r, c); var n = 0
        for y in stride(from: 0.35, through: 0.85, by: 0.03) { for x in stride(from: 0.2, through: 0.95, by: 0.03) {
            let (R, G, B) = f.rgb(Int(m.x + CGFloat(x) * L.p), Int(m.y + CGFloat(y) * L.p))
            if min(R, G, B) > 190 { n += 1 }
        } }
        s += n > 5 ? "1" : "0"
    } }
    return s
}
/// Coloured pixels in the small spot of the panel's top-left corner where the Alpha or shiny sign is drawn.
/// Big wings reach close to it, so look no further, except beside an Alpha sign: a shiny Alpha may have its star there.
func corner(_ f: Frame) -> (Int, Int) {
    var red = 0, gold = 0
    func count(_ x0: CGFloat, _ x1: CGFloat) {
        let r = L.rect(x0, -9.9, x1, -8.8)
        for y in stride(from: Int(r.minY), to: Int(r.maxY), by: 2) { for x in stride(from: Int(r.minX), to: Int(r.maxX), by: 2) {
            let (R, G, B) = f.rgb(x, y)
            if R > 140 && G < 90 && B < 90 && x1 < 0.5 { red += 1 }
            if R > 190 && G > 150 && B < 110 { gold += 1 }
        } }
    }
    let unit = Int(L.p * L.p)
    count(-1.2, 0.1)
    if red * 1000 / unit >= 24 { count(0.1, 0.9) }
    return (red * 1000 / unit, gold * 1000 / unit)
}

struct Shot {
    var panel: CGImage?
    var whole: CGImage?
    var title: CGImage?
    var cell: Int
    var occ: String
    var red: Int
    var gold: Int
    var t0: Double
    var t1: Double
    var n: Int
}
let queue = OperationQueue(); queue.maxConcurrentOperationCount = max(2, min(5, ProcessInfo.processInfo.activeProcessorCount / 2))
let room = DispatchSemaphore(value: 24), lock = NSLock()
var index = 0

func sixes(_ boxes: [[String: Any]]) -> Int {
    boxes.filter { ($0["text"] as! String).range(of: #"^\d+(/\d+){5}$"#, options: .regularExpression) != nil }.count
}

func finish(_ s: Shot) {
    let i = index; index += 1
    room.wait()
    queue.addOperation {
        autoreleasepool {
            var boxes = s.panel.map { read($0, scale: max(1, 100 / L.p)) } ?? []
            // Stats, IVs and EVs should each give six numbers. If one doesn't, another size usually reads right.
            if boxes.count > 5, let p = s.panel {
                for k in [1.35, 0.8, 1.7] where sixes(boxes) < 3 {
                    let again = read(p, scale: max(1, 100 / L.p) * k)
                    if sixes(again) > sixes(boxes) { boxes = again }
                }
            }
            let title = s.title.map { read($0, scale: max(1, 60 / L.p)).map { $0["text"] as! String }.joined(separator: " ") } ?? ""
            if boxes.count > 5, let w = s.whole {
                let data = NSBitmapImageRep(cgImage: w).representation(using: .png, properties: [:])
                try? data?.write(to: URL(fileURLWithPath: outdir + String(format: "/%05d.png", i)))
            }
            lock.lock()
            emit(["type": "shot", "i": i, "t0": s.t0, "t1": s.t1, "n": s.n, "cell": s.cell, "occ": s.occ, "red": s.red, "gold": s.gold, "title": title, "boxes": boxes])
            lock.unlock()
        }
        room.signal()
    }
}

var cur: Shot?, lastText: [UInt8] = [], lastTitle: [UInt8] = [], tick = 0
frames(url) { f, t in
    let text = look(f, L.rect(1.1, -1.5, 7.9, 9.4)), title = look(f, L.title), cell = selected(f, cur?.cell ?? -1)
    if var c = cur, c.cell == cell, !changed(lastText, text), !changed(lastTitle, title) {
        c.t1 = t; c.n += 1
        // Compression sharpens a still picture over the first frames, so keep a slightly later one.
        if c.n == 2 || c.n == 4 || c.n == 8 { c.panel = f.crop(L.panel); c.whole = f.crop(L.whole); (c.red, c.gold) = corner(f) }
        cur = c
    } else {
        if let c = cur { finish(c) }
        let (red, gold) = corner(f)
        cur = Shot(panel: f.crop(L.panel), whole: f.crop(L.whole), title: f.crop(L.title), cell: cell, occ: occupied(f), red: red, gold: gold, t0: t, t1: t, n: 1)
        lastText = text; lastTitle = title
    }
    tick += 1
    if tick % 60 == 0 { lock.lock(); emit(["type": "progress", "at": t, "of": length]); lock.unlock() }
    return true
}
if let c = cur { finish(c) }
queue.waitUntilAllOperationsAreFinished()
emit(["type": "end", "found": true])
