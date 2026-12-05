// saghi-capture: records the microphone ("me") and the computer's sound
// ("them") into two 16 kHz mono 16-bit WAV files that share one clock.
//
//   saghi-capture record --dir DIR [--mic UID] [--seconds N]
//   saghi-capture devices
//
// Prototype. Design notes are in docs/LIVE_CAPTURE.md. Original code; the
// approach (mic without voice processing, Core Audio process tap) follows the
// public Core Audio / AVAudioEngine documentation.

import AVFoundation
import AudioToolbox
import CoreAudio
import Foundation

// MARK: - Output (stdout JSON lines)

let outLock = NSLock()

func emit(_ obj: [String: Any]) {
    guard let data = try? JSONSerialization.data(withJSONObject: obj, options: [.sortedKeys]) else { return }
    outLock.lock()
    FileHandle.standardOutput.write(data)
    FileHandle.standardOutput.write(Data("\n".utf8))
    outLock.unlock()
}

func fail(_ code: String, _ message: String, exitCode: Int32 = 1) -> Never {
    emit(["type": "error", "code": code, "message": message])
    FileHandle.standardError.write(Data("saghi-capture: \(message)\n".utf8))
    exit(exitCode)
}

func warn(_ code: String, _ message: String) {
    emit(["type": "warning", "code": code, "message": message])
}

// MARK: - Clock

var timebase = mach_timebase_info_data_t()
mach_timebase_info(&timebase)

func hostSeconds(_ ticks: UInt64) -> Double {
    Double(ticks) * Double(timebase.numer) / Double(timebase.denom) / 1e9
}

func nowSeconds() -> Double { hostSeconds(mach_absolute_time()) }

// MARK: - WAV writer (incremental, header refreshed every 5 s)

let outRate = 16000.0
let gapToleranceFrames = 1600  // 100 ms

final class WavWriter {
    private let fd: Int32
    private let lock = NSLock()
    private(set) var frames = 0
    private var peak: Float = 0
    private var closed = false
    let t0: Double

    init(path: String, t0: Double) throws {
        fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0o644)
        if fd < 0 { throw NSError(domain: "saghi-capture", code: Int(errno), userInfo: [NSLocalizedDescriptionKey: "cannot open \(path)"]) }
        self.t0 = t0
        writeHeaderLocked()
    }

    private func writeHeaderLocked() {
        let dataBytes = UInt32(truncatingIfNeeded: frames * 2)
        var h = Data()
        func u32(_ v: UInt32) { var x = v.littleEndian; h.append(Data(bytes: &x, count: 4)) }
        func u16(_ v: UInt16) { var x = v.littleEndian; h.append(Data(bytes: &x, count: 2)) }
        h.append(Data("RIFF".utf8)); u32(36 &+ dataBytes); h.append(Data("WAVE".utf8))
        h.append(Data("fmt ".utf8)); u32(16); u16(1); u16(1); u32(16000); u32(32000); u16(2); u16(16)
        h.append(Data("data".utf8)); u32(dataBytes)
        h.withUnsafeBytes { _ = pwrite(fd, $0.baseAddress, h.count, 0) }
    }

    private func writeSamplesLocked(_ s: [Int16]) {
        s.withUnsafeBytes { _ = write(fd, $0.baseAddress, $0.count) }
        frames += s.count
    }

    /// Append samples whose first sample was captured at `host` (mach ticks).
    /// A gap since the last write becomes silence so the track stays on the clock.
    func append(_ samples: [Int16], host: UInt64) {
        guard !samples.isEmpty else { return }
        lock.lock(); defer { lock.unlock() }
        if closed { return }
        let start = max(0, Int(((hostSeconds(host) - t0) * outRate).rounded()))
        if start > frames + gapToleranceFrames {
            writeSamplesLocked([Int16](repeating: 0, count: start - frames))
        }
        writeSamplesLocked(samples)
        var p: Float = 0
        for v in samples { p = max(p, abs(Float(v)) / 32768) }
        peak = max(peak, p)
    }

    func padTo(_ target: Int) {
        lock.lock(); defer { lock.unlock() }
        if closed { return }
        if target > frames { writeSamplesLocked([Int16](repeating: 0, count: target - frames)) }
    }

    func takePeak() -> Float {
        lock.lock(); defer { lock.unlock() }
        let p = peak; peak = 0; return p
    }

    var frameCount: Int { lock.lock(); defer { lock.unlock() }; return frames }

    func checkpoint() {
        lock.lock(); defer { lock.unlock() }
        if closed { return }
        writeHeaderLocked()
        fsync(fd)
    }

    func close() {
        lock.lock(); defer { lock.unlock() }
        if closed { return }
        writeHeaderLocked()
        fsync(fd)
        Darwin.close(fd)
        closed = true
    }
}

// MARK: - Resampler to 16 kHz mono Int16

final class Resampler {
    private let conv: AVAudioConverter
    private let inFormat: AVAudioFormat
    private let outFormat = AVAudioFormat(commonFormat: .pcmFormatFloat32, sampleRate: outRate, channels: 1, interleaved: false)!

    init?(from format: AVAudioFormat) {
        guard let c = AVAudioConverter(from: format, to: outFormat) else { return nil }
        conv = c
        inFormat = format
    }

    func matches(_ f: AVAudioFormat) -> Bool { f.isEqual(inFormat) }

    func convert(_ buf: AVAudioPCMBuffer) -> [Int16] {
        let cap = AVAudioFrameCount(Double(buf.frameLength) * outRate / inFormat.sampleRate) + 64
        guard let out = AVAudioPCMBuffer(pcmFormat: outFormat, frameCapacity: cap) else { return [] }
        var supplied = false
        var err: NSError?
        conv.convert(to: out, error: &err) { _, status in
            if supplied { status.pointee = .noDataNow; return nil }
            supplied = true
            status.pointee = .haveData
            return buf
        }
        guard err == nil, let ch = out.floatChannelData?[0] else { return [] }
        let n = Int(out.frameLength)
        var res = [Int16](repeating: 0, count: n)
        for i in 0..<n { res[i] = Int16(max(-1, min(1, ch[i])) * 32767) }
        return res
    }
}

// MARK: - Core Audio helpers

func getProp<T>(_ obj: AudioObjectID, _ sel: AudioObjectPropertySelector, scope: AudioObjectPropertyScope = kAudioObjectPropertyScopeGlobal, default def: T) -> T? {
    var addr = AudioObjectPropertyAddress(mSelector: sel, mScope: scope, mElement: kAudioObjectPropertyElementMain)
    var value = def
    var size = UInt32(MemoryLayout<T>.size)
    let st = withUnsafeMutablePointer(to: &value) { AudioObjectGetPropertyData(obj, &addr, 0, nil, &size, $0) }
    return st == noErr ? value : nil
}

func stringProp(_ obj: AudioObjectID, _ sel: AudioObjectPropertySelector) -> String? {
    var addr = AudioObjectPropertyAddress(mSelector: sel, mScope: kAudioObjectPropertyScopeGlobal, mElement: kAudioObjectPropertyElementMain)
    var cf: Unmanaged<CFString>?
    var size = UInt32(MemoryLayout<Unmanaged<CFString>?>.size)
    let st = withUnsafeMutablePointer(to: &cf) { AudioObjectGetPropertyData(obj, &addr, 0, nil, &size, $0) }
    guard st == noErr, let c = cf else { return nil }
    return c.takeRetainedValue() as String
}

func allDevices() -> [AudioObjectID] {
    var addr = AudioObjectPropertyAddress(mSelector: kAudioHardwarePropertyDevices, mScope: kAudioObjectPropertyScopeGlobal, mElement: kAudioObjectPropertyElementMain)
    var size: UInt32 = 0
    guard AudioObjectGetPropertyDataSize(AudioObjectID(kAudioObjectSystemObject), &addr, 0, nil, &size) == noErr else { return [] }
    var ids = [AudioObjectID](repeating: 0, count: Int(size) / MemoryLayout<AudioObjectID>.size)
    guard AudioObjectGetPropertyData(AudioObjectID(kAudioObjectSystemObject), &addr, 0, nil, &size, &ids) == noErr else { return [] }
    return ids
}

func inputChannelCount(_ dev: AudioObjectID) -> Int {
    var addr = AudioObjectPropertyAddress(mSelector: kAudioDevicePropertyStreamConfiguration, mScope: kAudioObjectPropertyScopeInput, mElement: kAudioObjectPropertyElementMain)
    var size: UInt32 = 0
    guard AudioObjectGetPropertyDataSize(dev, &addr, 0, nil, &size) == noErr, size > 0 else { return 0 }
    let raw = UnsafeMutableRawPointer.allocate(byteCount: Int(size), alignment: 16)
    defer { raw.deallocate() }
    guard AudioObjectGetPropertyData(dev, &addr, 0, nil, &size, raw) == noErr else { return 0 }
    let list = UnsafeMutableAudioBufferListPointer(raw.assumingMemoryBound(to: AudioBufferList.self))
    return list.reduce(0) { $0 + Int($1.mNumberChannels) }
}

func defaultDevice(_ sel: AudioObjectPropertySelector) -> AudioObjectID? {
    guard let d: AudioObjectID = getProp(AudioObjectID(kAudioObjectSystemObject), sel, default: 0), d != 0 else { return nil }
    return d
}

func deviceForUID(_ uid: String) -> AudioObjectID? {
    allDevices().first { stringProp($0, kAudioDevicePropertyDeviceUID) == uid }
}

func listDevices() {
    let def = defaultDevice(kAudioHardwarePropertyDefaultInputDevice)
    var out: [[String: Any]] = []
    for d in allDevices() where inputChannelCount(d) > 0 {
        out.append([
            "uid": stringProp(d, kAudioDevicePropertyDeviceUID) ?? "",
            "name": stringProp(d, kAudioObjectPropertyName) ?? "?",
            "channels": inputChannelCount(d),
            "default": d == def,
        ])
    }
    emit(["type": "devices", "inputs": out])
}

// MARK: - Recorder

final class Recorder {
    let me: WavWriter
    let them: WavWriter
    let t0: Double
    let micUID: String?

    // microphone
    private var engine = AVAudioEngine()
    private var micResampler: Resampler?
    private var lastMic = nowSeconds()
    private var micWarned = false
    private var micRunning = false

    // system audio
    private let ioQueue = DispatchQueue(label: "saghi.tap.io", qos: .userInteractive)
    private var tapID: AudioObjectID = 0
    private var aggID: AudioObjectID = 0
    private var procID: AudioDeviceIOProcID?
    private var tapResampler: Resampler?
    private var tapFormat: AVAudioFormat?
    private var lastTap = nowSeconds()
    private var tapWarned = false
    private var tapRunning = false

    private var timers: [DispatchSourceTimer] = []
    private var outputListener: AudioObjectPropertyListenerBlock?
    private let stateQueue = DispatchQueue(label: "saghi.state")
    private var stopped = false

    init(dir: String, mic: String?) throws {
        t0 = nowSeconds()
        me = try WavWriter(path: dir + "/me.wav", t0: t0)
        them = try WavWriter(path: dir + "/them.wav", t0: t0)
        micUID = mic
    }

    func start() {
        startMic()
        startTap()
        watchOutputDevice()
        schedule(0.1) { [self] in sendLevels() }
        schedule(1.0) { [self] in monitor() }
        schedule(5.0) { [self] in me.checkpoint(); them.checkpoint() }
    }

    private func schedule(_ every: Double, _ block: @escaping () -> Void) {
        let t = DispatchSource.makeTimerSource(queue: stateQueue)
        t.schedule(deadline: .now() + every, repeating: every)
        t.setEventHandler(handler: block)
        t.resume()
        timers.append(t)
    }

    private func sendLevels() {
        emit(["type": "level", "t": ((nowSeconds() - t0) * 10).rounded() / 10, "me": Double(me.takePeak()), "them": Double(them.takePeak())])
    }

    private func monitor() {
        let now = nowSeconds()
        if micRunning, now - lastMic > 2.0, !micWarned {
            micWarned = true
            warn("mic-gone", "no microphone audio for 2 s")
        } else if now - lastMic <= 2.0, micWarned {
            micWarned = false
            emit(["type": "info", "code": "mic-back"])
        }
        if !micRunning { restartMicIfPossible() }
        if tapRunning, now - lastTap > 3.0, !tapWarned {
            tapWarned = true
            warn("no-system-audio", "no system audio callbacks for 3 s")
        } else if tapRunning, now - lastTap <= 3.0, tapWarned {
            tapWarned = false
            emit(["type": "info", "code": "system-audio-back"])
        }
    }

    // MARK: mic (AVAudioEngine, no voice processing)

    private func startMic() {
        let input = engine.inputNode
        // Voice processing is deliberately NOT enabled: it ducks other apps
        // and silenced the user's mic in Zoom for the other side.
        if let uid = micUID {
            guard let dev = deviceForUID(uid), var id = Optional(dev), let au = input.audioUnit else {
                warn("mic-gone", "requested microphone not found: using default")
                return startMicDefault()
            }
            AudioUnitSetProperty(au, kAudioOutputUnitProperty_CurrentDevice, kAudioUnitScope_Global, 0, &id, UInt32(MemoryLayout<AudioObjectID>.size))
        }
        startMicDefault()
    }

    private func startMicDefault() {
        let input = engine.inputNode
        let fmt = input.outputFormat(forBus: 0)
        guard fmt.sampleRate > 0, fmt.channelCount > 0 else {
            warn("mic-gone", "no usable microphone input format")
            micRunning = false
            return
        }
        input.removeTap(onBus: 0)
        input.installTap(onBus: 0, bufferSize: 4096, format: fmt) { [weak self] buf, when in
            guard let self = self else { return }
            if self.micResampler == nil || !self.micResampler!.matches(buf.format) {
                self.micResampler = Resampler(from: buf.format)
            }
            guard let rs = self.micResampler else { return }
            let host = when.isHostTimeValid ? when.hostTime : mach_absolute_time()
            self.lastMic = nowSeconds()
            self.me.append(rs.convert(buf), host: host)
        }
        NotificationCenter.default.removeObserver(self, name: .AVAudioEngineConfigurationChange, object: engine)
        NotificationCenter.default.addObserver(forName: .AVAudioEngineConfigurationChange, object: engine, queue: nil) { [weak self] _ in
            guard let self = self else { return }
            warn("device-changed", "audio configuration changed (mic)")
            self.micRunning = false
            self.stateQueue.async { self.restartMicIfPossible() }
        }
        do {
            try engine.start()
            micRunning = true
            lastMic = nowSeconds()
        } catch {
            micRunning = false
            warn("mic-gone", "cannot start microphone: \(error.localizedDescription)")
        }
    }

    private func restartMicIfPossible() {
        if stopped { return }
        engine.inputNode.removeTap(onBus: 0)
        engine.stop()
        engine = AVAudioEngine()
        micResampler = nil
        startMic()
    }

    // MARK: system audio (Core Audio process tap on an aggregate device)

    private func startTap() {
        var selfObj: AudioObjectID = 0
        var pid = getpid()
        var addr = AudioObjectPropertyAddress(mSelector: kAudioHardwarePropertyTranslatePIDToProcessObject, mScope: kAudioObjectPropertyScopeGlobal, mElement: kAudioObjectPropertyElementMain)
        var size = UInt32(MemoryLayout<AudioObjectID>.size)
        _ = AudioObjectGetPropertyData(AudioObjectID(kAudioObjectSystemObject), &addr, UInt32(MemoryLayout<pid_t>.size), &pid, &size, &selfObj)

        // Every process except this helper; muteBehavior unmuted: the user still hears the call.
        let desc = CATapDescription(stereoGlobalTapButExcludeProcesses: selfObj == 0 ? [] : [selfObj])
        desc.name = "saghi-capture"
        desc.isPrivate = true
        desc.muteBehavior = .unmuted

        var tap: AudioObjectID = 0
        var st = AudioHardwareCreateProcessTap(desc, &tap)
        guard st == noErr else {
            warn("no-system-audio", "cannot create the system audio tap (status \(st)); recording microphone only")
            return
        }
        tapID = tap

        guard var asbd: AudioStreamBasicDescription = getProp(tap, kAudioTapPropertyFormat, default: AudioStreamBasicDescription()),
              let fmt = AVAudioFormat(streamDescription: &asbd) else {
            warn("no-system-audio", "cannot read the tap format")
            stopTap()
            return
        }
        tapFormat = fmt

        guard let outDev = defaultDevice(kAudioHardwarePropertyDefaultOutputDevice),
              let outUID = stringProp(outDev, kAudioDevicePropertyDeviceUID) else {
            warn("no-system-audio", "no output device")
            stopTap()
            return
        }
        let aggUID = UUID().uuidString
        let dict: [String: Any] = [
            kAudioAggregateDeviceNameKey: "saghi-capture",
            kAudioAggregateDeviceUIDKey: aggUID,
            kAudioAggregateDeviceMainSubDeviceKey: outUID,
            kAudioAggregateDeviceIsPrivateKey: true,
            kAudioAggregateDeviceIsStackedKey: false,
            kAudioAggregateDeviceTapAutoStartKey: true,
            kAudioAggregateDeviceSubDeviceListKey: [[kAudioSubDeviceUIDKey: outUID]],
            kAudioAggregateDeviceTapListKey: [[
                kAudioSubTapDriftCompensationKey: true,
                kAudioSubTapUIDKey: desc.uuid.uuidString,
            ]],
        ]
        var agg: AudioObjectID = 0
        st = AudioHardwareCreateAggregateDevice(dict as CFDictionary, &agg)
        guard st == noErr else {
            warn("no-system-audio", "cannot create the aggregate device (status \(st))")
            stopTap()
            return
        }
        aggID = agg

        tapResampler = Resampler(from: fmt)
        st = AudioDeviceCreateIOProcIDWithBlock(&procID, agg, ioQueue) { [weak self] _, inData, inTime, _, _ in
            guard let self = self, let rs = self.tapResampler, let fmt = self.tapFormat else { return }
            guard let buf = AVAudioPCMBuffer(pcmFormat: fmt, bufferListNoCopy: inData, deallocator: nil) else { return }
            self.lastTap = nowSeconds()
            let host = inTime.pointee.mHostTime
            self.them.append(rs.convert(buf), host: host == 0 ? mach_absolute_time() : host)
        }
        guard st == noErr, procID != nil else {
            warn("no-system-audio", "cannot create the audio IO proc (status \(st))")
            stopTap()
            return
        }
        st = AudioDeviceStart(agg, procID)
        guard st == noErr else {
            warn("no-system-audio", "cannot start the system audio tap (status \(st))")
            stopTap()
            return
        }
        tapRunning = true
        lastTap = nowSeconds()
    }

    private func stopTap() {
        tapRunning = false
        if aggID != 0, let p = procID {
            AudioDeviceStop(aggID, p)
            AudioDeviceDestroyIOProcID(aggID, p)
        }
        procID = nil
        if aggID != 0 { AudioHardwareDestroyAggregateDevice(aggID); aggID = 0 }
        if tapID != 0 { AudioHardwareDestroyProcessTap(tapID); tapID = 0 }
    }

    private func watchOutputDevice() {
        var addr = AudioObjectPropertyAddress(mSelector: kAudioHardwarePropertyDefaultOutputDevice, mScope: kAudioObjectPropertyScopeGlobal, mElement: kAudioObjectPropertyElementMain)
        let block: AudioObjectPropertyListenerBlock = { [weak self] _, _ in
            guard let self = self, !self.stopped else { return }
            warn("device-changed", "default output device changed; rebuilding the system audio tap")
            self.stateQueue.async {
                self.stopTap()
                self.startTap()
            }
        }
        outputListener = block
        AudioObjectAddPropertyListenerBlock(AudioObjectID(kAudioObjectSystemObject), &addr, stateQueue, block)
    }

    // MARK: stop

    func stop() {
        stateQueue.sync {
            if stopped { return }
            stopped = true
        }
        timers.forEach { $0.cancel() }
        engine.inputNode.removeTap(onBus: 0)
        engine.stop()
        stopTap()
        let wall = Int(((nowSeconds() - t0) * outRate).rounded())
        let total = max(wall, me.frameCount, them.frameCount)
        me.padTo(total)
        them.padTo(total)
        me.close()
        them.close()
        emit(["type": "stopped", "me_seconds": Double(me.frameCount) / outRate, "them_seconds": Double(them.frameCount) / outRate])
    }
}

// MARK: - Entry point

func argValue(_ name: String) -> String? {
    let a = CommandLine.arguments
    guard let i = a.firstIndex(of: name), i + 1 < a.count else { return nil }
    return a[i + 1]
}

func requireOS() {
    if !ProcessInfo.processInfo.isOperatingSystemAtLeast(OperatingSystemVersion(majorVersion: 14, minorVersion: 4, patchVersion: 0)) {
        fail("unsupported-os", "system audio capture needs macOS 14.4 or newer", exitCode: 2)
    }
}

func requireMicPermission() {
    switch AVCaptureDevice.authorizationStatus(for: .audio) {
    case .authorized: return
    case .notDetermined:
        let sem = DispatchSemaphore(value: 0)
        var ok = false
        AVCaptureDevice.requestAccess(for: .audio) { ok = $0; sem.signal() }
        sem.wait()
        if !ok { fail("mic-permission-denied", "Microphone permission denied (System Settings > Privacy & Security > Microphone)", exitCode: 3) }
    default:
        fail("mic-permission-denied", "Microphone permission denied (System Settings > Privacy & Security > Microphone)", exitCode: 3)
    }
}

var signalSources: [DispatchSourceSignal] = []
let args = CommandLine.arguments
guard args.count >= 2 else {
    FileHandle.standardError.write(Data("usage: saghi-capture record --dir DIR [--mic UID] [--seconds N] | devices\n".utf8))
    exit(64)
}

switch args[1] {
case "devices":
    listDevices()
    exit(0)

case "record":
    requireOS()
    guard let dir = argValue("--dir") else { fail("usage", "--dir DIR is required", exitCode: 64) }
    try? FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true)
    requireMicPermission()
    let recorder: Recorder
    do { recorder = try Recorder(dir: dir, mic: argValue("--mic")) } catch { fail("io", error.localizedDescription) }
    recorder.start()
    emit(["type": "started", "dir": dir])

    var finishing = false
    let finishLock = NSLock()
    func finish() {
        finishLock.lock()
        if finishing { finishLock.unlock(); return }
        finishing = true
        finishLock.unlock()
        recorder.stop()
        exit(0)
    }

    for sig in [SIGINT, SIGTERM] {
        signal(sig, SIG_IGN)
        let s = DispatchSource.makeSignalSource(signal: sig, queue: .global())
        s.setEventHandler { finish() }
        s.resume()
        signalSources.append(s)
    }
    Thread.detachNewThread {
        while let line = readLine() {
            if line.trimmingCharacters(in: .whitespacesAndNewlines) == "stop" { break }
        }
        finish()  // `stop` or EOF
    }
    if let secs = argValue("--seconds").flatMap(Double.init) {
        DispatchQueue.global().asyncAfter(deadline: .now() + secs) { finish() }
    }
    dispatchMain()

default:
    FileHandle.standardError.write(Data("unknown command \(args[1])\n".utf8))
    exit(64)
}
