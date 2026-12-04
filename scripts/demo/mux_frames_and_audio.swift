import AVFoundation
import CoreGraphics
import Foundation
import ImageIO

struct SubFrame: Decodable {
    let image: String
    let weight: Double
}

struct SceneSpec: Decodable {
    let audio: String?
    let durationSeconds: Double?
    let frames: [SubFrame]
    let padSeconds: Double?
}

struct Manifest: Decodable {
    let width: Int
    let height: Int
    let fps: Int32
    let masterAudio: String?
    let outputVideoOnly: String
    let outputFinalMp4: String
    let scenes: [SceneSpec]
}

func makePixelBuffer(from imagePath: String, width: Int, height: Int) -> CVPixelBuffer? {
    let url = URL(fileURLWithPath: imagePath) as CFURL
    guard let src = CGImageSourceCreateWithURL(url, nil),
          let cgImage = CGImageSourceCreateImageAtIndex(src, 0, nil) else {
        fputs("Failed to load image: \(imagePath)\n", stderr)
        return nil
    }

    let attrs: [CFString: Any] = [
        kCVPixelBufferCGImageCompatibilityKey: true,
        kCVPixelBufferCGBitmapContextCompatibilityKey: true
    ]
    var pxBuffer: CVPixelBuffer?
    let status = CVPixelBufferCreate(
        kCFAllocatorDefault,
        width,
        height,
        kCVPixelFormatType_32ARGB,
        attrs as CFDictionary,
        &pxBuffer
    )
    guard status == kCVReturnSuccess, let buffer = pxBuffer else { return nil }

    CVPixelBufferLockBaseAddress(buffer, [])
    defer { CVPixelBufferUnlockBaseAddress(buffer, []) }

    guard let baseAddress = CVPixelBufferGetBaseAddress(buffer) else { return nil }
    let rgbColorSpace = CGColorSpaceCreateDeviceRGB()
    guard let context = CGContext(
        data: baseAddress,
        width: width,
        height: height,
        bitsPerComponent: 8,
        bytesPerRow: CVPixelBufferGetBytesPerRow(buffer),
        space: rgbColorSpace,
        bitmapInfo: CGImageAlphaInfo.noneSkipFirst.rawValue
    ) else { return nil }

    context.interpolationQuality = .high
    context.draw(cgImage, in: CGRect(x: 0, y: 0, width: width, height: height))
    return buffer
}

let args = CommandLine.arguments
guard args.count >= 2 else {
    fputs("Usage: swift mux_frames_and_audio.swift <manifest.json>\n", stderr)
    exit(1)
}

let manifestData = try Data(contentsOf: URL(fileURLWithPath: args[1]))
let manifest = try JSONDecoder().decode(Manifest.self, from: manifestData)

let videoOnlyURL = URL(fileURLWithPath: manifest.outputVideoOnly)
let finalURL = URL(fileURLWithPath: manifest.outputFinalMp4)
try? FileManager.default.removeItem(at: videoOnlyURL)
try? FileManager.default.removeItem(at: finalURL)

var sceneDurations: [Double] = []
for scene in manifest.scenes {
    if let explicitSec = scene.durationSeconds {
        sceneDurations.append(max(explicitSec, 1.5))
    } else if let audioPath = scene.audio {
        let asset = AVURLAsset(url: URL(fileURLWithPath: audioPath))
        let sec = CMTimeGetSeconds(asset.duration)
        let pad = scene.padSeconds ?? 0.6
        sceneDurations.append(max(sec + pad, 2.0))
    } else {
        sceneDurations.append(3.0)
    }
}

let writer = try AVAssetWriter(outputURL: videoOnlyURL, fileType: .mp4)
let videoSettings: [String: Any] = [
    AVVideoCodecKey: AVVideoCodecType.h264,
    AVVideoWidthKey: manifest.width,
    AVVideoHeightKey: manifest.height,
    AVVideoCompressionPropertiesKey: [
        AVVideoAverageBitRateKey: 5_000_000,
        AVVideoProfileLevelKey: AVVideoProfileLevelH264HighAutoLevel
    ]
]
let writerInput = AVAssetWriterInput(mediaType: .video, outputSettings: videoSettings)
writerInput.expectsMediaDataInRealTime = false
let adaptor = AVAssetWriterInputPixelBufferAdaptor(
    assetWriterInput: writerInput,
    sourcePixelBufferAttributes: [
        kCVPixelBufferPixelFormatTypeKey as String: Int(kCVPixelFormatType_32ARGB),
        kCVPixelBufferWidthKey as String: manifest.width,
        kCVPixelBufferHeightKey as String: manifest.height
    ]
)

writer.add(writerInput)
writer.startWriting()
writer.startSession(atSourceTime: .zero)

var currentFrameIndex: Int64 = 0
let fps = manifest.fps

for (idx, scene) in manifest.scenes.enumerated() {
    let totalSceneFrames = max(Int(round(sceneDurations[idx] * Double(fps))), Int(fps))
    let totalWeight = max(scene.frames.reduce(0.0) { $0 + max($1.weight, 0.1) }, 0.1)
    var framesAssigned = 0

    for (fIdx, sub) in scene.frames.enumerated() {
        let count: Int
        if fIdx == scene.frames.count - 1 {
            count = max(totalSceneFrames - framesAssigned, 1)
        } else {
            count = max(Int(round(Double(totalSceneFrames) * (max(sub.weight, 0.1) / totalWeight))), 1)
        }
        framesAssigned += count

        guard let pb = makePixelBuffer(from: sub.image, width: manifest.width, height: manifest.height) else {
            exit(2)
        }
        for _ in 0..<count {
            while !writerInput.isReadyForMoreMediaData {
                Thread.sleep(forTimeInterval: 0.005)
            }
            let pts = CMTime(value: currentFrameIndex, timescale: fps)
            adaptor.append(pb, withPresentationTime: pts)
            currentFrameIndex += 1
        }
    }
}

writerInput.markAsFinished()
let writeSem = DispatchSemaphore(value: 0)
writer.finishWriting { writeSem.signal() }
writeSem.wait()

if writer.status != .completed {
    fputs("Video writer failed: \(String(describing: writer.error))\n", stderr)
    exit(3)
}

let composition = AVMutableComposition()
let videoAsset = AVURLAsset(url: videoOnlyURL)
guard let compVideoTrack = composition.addMutableTrack(
    withMediaType: .video,
    preferredTrackID: kCMPersistentTrackID_Invalid
), let srcVideoTrack = videoAsset.tracks(withMediaType: .video).first else {
    fputs("Missing video track\n", stderr)
    exit(4)
}

try compVideoTrack.insertTimeRange(
    CMTimeRange(start: .zero, duration: videoAsset.duration),
    of: srcVideoTrack,
    at: .zero
)

if let compAudioTrack = composition.addMutableTrack(
    withMediaType: .audio,
    preferredTrackID: kCMPersistentTrackID_Invalid
) {
    if let masterAudioPath = manifest.masterAudio {
        let masterAsset = AVURLAsset(url: URL(fileURLWithPath: masterAudioPath))
        if let srcAudio = masterAsset.tracks(withMediaType: .audio).first {
            let dur = CMTimeMinimum(masterAsset.duration, videoAsset.duration)
            try? compAudioTrack.insertTimeRange(
                CMTimeRange(start: .zero, duration: dur),
                of: srcAudio,
                at: .zero
            )
        }
    } else {
        var cursorSeconds: Double = 0.0
        for (idx, scene) in manifest.scenes.enumerated() {
            if let audioPath = scene.audio {
                let audioAsset = AVURLAsset(url: URL(fileURLWithPath: audioPath))
                if let srcAudio = audioAsset.tracks(withMediaType: .audio).first {
                    let insertAt = CMTime(seconds: cursorSeconds + 0.15, preferredTimescale: 600)
                    try? compAudioTrack.insertTimeRange(
                        CMTimeRange(start: .zero, duration: audioAsset.duration),
                        of: srcAudio,
                        at: insertAt
                    )
                }
            }
            cursorSeconds += sceneDurations[idx]
        }
    }
}

guard let exporter = AVAssetExportSession(
    asset: composition,
    presetName: AVAssetExportPresetHighestQuality
) else {
    fputs("Failed to create AVAssetExportSession\n", stderr)
    exit(5)
}

exporter.outputURL = finalURL
exporter.outputFileType = .mp4
exporter.shouldOptimizeForNetworkUse = true

let exportSem = DispatchSemaphore(value: 0)
exporter.exportAsynchronously { exportSem.signal() }
exportSem.wait()

if exporter.status != .completed {
    fputs("MP4 export failed: \(String(describing: exporter.error))\n", stderr)
    exit(6)
}

try? FileManager.default.removeItem(at: videoOnlyURL)
print("Rendered MP4 successfully: \(finalURL.path)")
