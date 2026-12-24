// Reads the numbers on the App's HUD (battery "44/90" and "Meters 921") from a recording, with
// macOS's own text recognition, on this machine only. One JSON line per sampled picture.
//   swiftc -O hud_ocr.swift -o hud_ocr ; ./hud.sh   (crops and enlarges the top of the picture first)
import AVFoundation
import Vision
import Foundation
let a = CommandLine.arguments
let step = Double(a[2])!
let asset = AVURLAsset(url: URL(fileURLWithPath: a[1]))
let track = asset.tracks(withMediaType: .video)[0]
let rd = try! AVAssetReader(asset: asset)
let out = AVAssetReaderTrackOutput(track: track, outputSettings: [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA])
rd.add(out); rd.startReading()
var next = -1.0
while let sb = out.copyNextSampleBuffer() {
  let t = CMTimeGetSeconds(CMSampleBufferGetPresentationTimeStamp(sb))
  if t < next { continue }
  next = t + step - 0.004
  guard let pb = CMSampleBufferGetImageBuffer(sb) else { continue }
  autoreleasepool {
    let rq = VNRecognizeTextRequest()
    rq.recognitionLevel = .accurate; rq.usesLanguageCorrection = false
    try? VNImageRequestHandler(cvPixelBuffer: pb, orientation: .up).perform([rq])
    var items: [[String: Any]] = []
    for o in rq.results ?? [] {
      if let c = o.topCandidates(1).first {
        items.append(["s": c.string, "y": 1 - Double(o.boundingBox.midY), "x": Double(o.boundingBox.midX), "c": Double(c.confidence)])
      }
    }
    let d = try! JSONSerialization.data(withJSONObject: ["t": t, "o": items])
    print(String(data: d, encoding: .utf8)!)
  }
}
