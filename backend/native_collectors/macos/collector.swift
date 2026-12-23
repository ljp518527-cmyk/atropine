import Foundation
import Darwin
import IOKit
import Metal

// MARK: - Data Structures

struct SensorItem: Codable {
    let sensor_id: String
    let sensor_name: String
    let category: String
    let sensor_source: String
    let value: Double?
    let unit: String
    let timestamp: String
    let status: String
    let note: String?
}

struct MemoryBreakdownOut: Codable {
    let total_bytes: Int64
    let used_bytes: Int64
    let available_bytes: Int64
    let active_bytes: Int64
    let inactive_bytes: Int64
    let wired_bytes: Int64
    let compressed_bytes: Int64
    let swap_total_bytes: Int64
    let swap_used_bytes: Int64
    let ollama_process_bytes: Int64?
    let metal_max_working_set_bytes: Int64?
    let metal_current_allocated_bytes: Int64?
}

struct DeviceStaticOut: Codable {
    let model_identifier: String
    let cpu_model: String
    let total_cores: Int
    let p_cores: Int
    let e_cores: Int
    let gpu_model: String
    let gpu_cores: Int?
    let cooling_type: String
    let total_memory_bytes: Int64
    let metal_max_working_set_bytes: Int64?
}

struct CollectorPayload: Codable {
    let timestamp: String
    let timestamp_ms: Int64
    let collector_backend: String
    let device_static: DeviceStaticOut
    let memory_breakdown: MemoryBreakdownOut
    let per_core_cpu_pct: [Double]
    let summary: [String: Double?]
    let thermal_pressure: String
    let sensors: [SensorItem]
}

// MARK: - Low-Level Helpers

func sysctlString(_ name: String) -> String {
    var size: Int = 0
    guard sysctlbyname(name, nil, &size, nil, 0) == 0, size > 0 else { return "" }
    var buf = [CChar](repeating: 0, count: size)
    guard sysctlbyname(name, &buf, &size, nil, 0) == 0 else { return "" }
    return String(cString: buf).trimmingCharacters(in: .whitespacesAndNewlines)
}

func sysctlInt64(_ name: String) -> Int64 {
    var val: Int64 = 0
    var size = MemoryLayout<Int64>.size
    if sysctlbyname(name, &val, &size, nil, 0) == 0 { return val }
    var val32: Int32 = 0
    var size32 = MemoryLayout<Int32>.size
    if sysctlbyname(name, &val32, &size32, nil, 0) == 0 { return Int64(val32) }
    return 0
}

struct DVFSPoint {
    let freqMHz: Double
    let voltV: Double
}

func readPmgrTable(property: String, isHz: Bool) -> [DVFSPoint] {
    let matching = IOServiceMatching("AppleARMIODevice")
    var iter: io_iterator_t = 0
    guard IOServiceGetMatchingServices(kIOMainPortDefault, matching, &iter) == KERN_SUCCESS else { return [] }
    defer { IOObjectRelease(iter) }

    var entry = IOIteratorNext(iter)
    while entry != 0 {
        defer {
            IOObjectRelease(entry)
            entry = IOIteratorNext(iter)
        }
        var nameBuf = [CChar](repeating: 0, count: 128)
        IORegistryEntryGetName(entry, &nameBuf)
        if String(cString: nameBuf) == "pmgr" {
            if let cfData = IORegistryEntryCreateCFProperty(entry, property as CFString, kCFAllocatorDefault, 0)?.takeRetainedValue() as? Data {
                var points: [DVFSPoint] = []
                let count = cfData.count / 8
                cfData.withUnsafeBytes { raw in
                    for i in 0..<count {
                        let fRaw = raw.load(fromByteOffset: i * 8, as: UInt32.self)
                        let vRaw = raw.load(fromByteOffset: i * 8 + 4, as: UInt32.self)
                        let mhz = isHz ? (Double(fRaw) / 1_000_000.0) : (Double(fRaw) / 1_000.0)
                        let volt = (vRaw > 100 && vRaw < 2000) ? (Double(vRaw) / 1000.0) : 0.0
                        points.append(DVFSPoint(freqMHz: mhz, voltV: volt))
                    }
                }
                return points
            }
        }
    }
    return []
}

func readMacModelAndGPUCores() -> (modelId: String, gpuCores: Int?, cooling: String) {
    var modelId = sysctlString("hw.model")
    let pe = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("IOPlatformExpertDevice"))
    if pe != 0 {
        if let d = IORegistryEntryCreateCFProperty(pe, "model" as CFString, kCFAllocatorDefault, 0)?.takeRetainedValue() as? Data,
           let s = String(data: d, encoding: .utf8)?.trimmingCharacters(in: CharacterSet(charactersIn: "\0 \n")) {
            if !s.isEmpty { modelId = s }
        }
        IOObjectRelease(pe)
    }

    var gpuCores: Int? = nil
    var iter: io_iterator_t = 0
    if IOServiceGetMatchingServices(kIOMainPortDefault, IOServiceMatching("AGXAccelerator"), &iter) == KERN_SUCCESS {
        let agx = IOIteratorNext(iter)
        if agx != 0 {
            if let num = IORegistryEntryCreateCFProperty(agx, "gpu-core-count" as CFString, kCFAllocatorDefault, 0)?.takeRetainedValue() as? NSNumber {
                gpuCores = num.intValue
            }
            IOObjectRelease(agx)
        }
        IOObjectRelease(iter)
    }

    let passiveModels: Set<String> = ["Mac16,12", "Mac16,13", "Mac15,12", "Mac15,13", "Mac14,2", "Mac14,15", "MacBookAir10,1"]
    let cooling = (passiveModels.contains(modelId) || modelId.contains("MacBookAir")) ? "passive" : "active"
    return (modelId.isEmpty ? "UnknownMac" : modelId, gpuCores, cooling)
}

// MARK: - Ollama Process Footprint via libproc

@_silgen_name("proc_listallpids")
func proc_listallpids(_ buffer: UnsafeMutableRawPointer?, _ buffersize: Int32) -> Int32

@_silgen_name("proc_pidpath")
func proc_pidpath(_ pid: Int32, _ buffer: UnsafeMutableRawPointer?, _ buffersize: UInt32) -> Int32

func collectOllamaProcessFootprintBytes() -> Int64? {
    let estCount = proc_listallpids(nil, 0)
    guard estCount > 0 else { return nil }
    var pids = [Int32](repeating: 0, count: Int(estCount) * 2)
    let actualBytes = pids.withUnsafeMutableBytes { ptr in
        proc_listallpids(ptr.baseAddress, Int32(ptr.count))
    }
    guard actualBytes > 0 else { return nil }
    let pidCount = Int(actualBytes)

    var totalFootprint: UInt64 = 0
    var matchedAny = false
    var pathBuf = [CChar](repeating: 0, count: 4096)

    for i in 0..<min(pidCount, pids.count) {
        let pid = pids[i]
        if pid <= 0 { continue }
        let len = proc_pidpath(pid, &pathBuf, UInt32(pathBuf.count))
        if len <= 0 { continue }
        let path = String(cString: pathBuf).lowercased()
        if path.hasSuffix("/ollama") || path.contains("ollama") && (path.contains("llama") || path.contains("runner")) || path.hasSuffix("/llama-server") {
            var rusage = rusage_info_v4()
            let res = withUnsafeMutablePointer(to: &rusage) {
                $0.withMemoryRebound(to: rusage_info_t?.self, capacity: 1) { rPtr in
                    proc_pid_rusage(pid, RUSAGE_INFO_V4, rPtr)
                }
            }
            if res == 0 {
                matchedAny = true
                totalFootprint += rusage.ri_phys_footprint
            }
        }
    }
    return matchedAny ? Int64(totalFootprint) : nil
}

// MARK: - Native Collector Engine

final class MacOSNativeCollector {
    let isoFormatter: ISO8601DateFormatter
    let metalDevice: MTLDevice?
    let staticInfo: DeviceStaticOut
    let eTable: [DVFSPoint]
    let pTable: [DVFSPoint]
    let gpuTable: [DVFSPoint]

    // Mach CPU ticks delta state
    var prevCpuTicks: [(user: UInt32, sys: UInt32, idle: UInt32, nice: UInt32)] = []

    // IOHID dynamic symbols
    typealias CreateClientFn = @convention(c) (CFAllocator?) -> CFTypeRef?
    typealias SetMatchingFn = @convention(c) (CFTypeRef, CFDictionary) -> Void
    typealias CopyServicesFn = @convention(c) (CFTypeRef) -> CFArray?
    typealias CopyPropFn = @convention(c) (CFTypeRef, CFString) -> CFTypeRef?
    typealias CopyEventFn = @convention(c) (CFTypeRef, Int64, Int32, Int64) -> CFTypeRef?
    typealias GetFloatFn = @convention(c) (CFTypeRef, Int32) -> Double

    var hidCreate: CreateClientFn?
    var hidMatch: SetMatchingFn?
    var hidServices: CopyServicesFn?
    var hidProp: CopyPropFn?
    var hidEvent: CopyEventFn?
    var hidFloat: GetFloatFn?

    // IOReport dynamic symbols & persistent subscription
    typealias CopyGrpFn = @convention(c) (CFString?, CFString?, UInt64, UInt64, UInt64) -> CFMutableDictionary?
    typealias MergeFn = @convention(c) (CFMutableDictionary, CFMutableDictionary, CFTypeRef?) -> Void
    typealias SubFn = @convention(c) (UnsafeMutableRawPointer?, CFMutableDictionary, UnsafeMutablePointer<Unmanaged<CFMutableDictionary>?>?, UInt64, CFTypeRef?) -> UnsafeMutableRawPointer?
    typealias SampleFn = @convention(c) (UnsafeMutableRawPointer, CFMutableDictionary, CFTypeRef?) -> Unmanaged<CFDictionary>?
    typealias DeltaFn = @convention(c) (CFDictionary, CFDictionary, CFTypeRef?) -> Unmanaged<CFDictionary>?
    typealias IterFn = @convention(c) (CFDictionary, @convention(block) (CFDictionary) -> Int32) -> Void
    typealias StrFn = @convention(c) (CFDictionary) -> Unmanaged<CFString>?
    typealias IntFn = @convention(c) (CFDictionary, Int32) -> Int64
    typealias CntFn = @convention(c) (CFDictionary) -> Int32
    typealias StNameFn = @convention(c) (CFDictionary, Int32) -> Unmanaged<CFString>?
    typealias StResFn = @convention(c) (CFDictionary, Int32) -> Int64

    var ioSampleFn: SampleFn?
    var ioDeltaFn: DeltaFn?
    var ioIterFn: IterFn?
    var ioGrpFn: StrFn?
    var ioSubGrpFn: StrFn?
    var ioNameFn: StrFn?
    var ioUnitFn: StrFn?
    var ioIntFn: IntFn?
    var ioStCntFn: CntFn?
    var ioStNameFn: StNameFn?
    var ioStResFn: StResFn?

    var ioSubscription: UnsafeMutableRawPointer?
    var ioSubbedChannels: CFMutableDictionary?
    var prevIOSample: CFDictionary?
    var prevIOSampleTime: TimeInterval = 0

    init() {
        isoFormatter = ISO8601DateFormatter()
        isoFormatter.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        isoFormatter.timeZone = TimeZone.current

        metalDevice = MTLCreateSystemDefaultDevice()
        let cpuBrand = sysctlString("machdep.cpu.brand_string")
        let pCores = Int(sysctlInt64("hw.perflevel0.physicalcpu"))
        let eCores = Int(sysctlInt64("hw.perflevel1.physicalcpu"))
        let totalCores = Int(sysctlInt64("hw.ncpu"))
        let totalMem = sysctlInt64("hw.memsize")
        let (modelId, gpuCores, cooling) = readMacModelAndGPUCores()
        let maxWS = metalDevice.map { Int64($0.recommendedMaxWorkingSetSize) }

        staticInfo = DeviceStaticOut(
            model_identifier: modelId,
            cpu_model: cpuBrand.isEmpty ? "Apple Silicon" : cpuBrand,
            total_cores: totalCores,
            p_cores: pCores,
            e_cores: eCores,
            gpu_model: metalDevice?.name.appending(" Integrated GPU") ?? "\(cpuBrand) Integrated GPU",
            gpu_cores: gpuCores,
            cooling_type: cooling,
            total_memory_bytes: totalMem,
            metal_max_working_set_bytes: maxWS
        )

        eTable = readPmgrTable(property: "voltage-states1-sram", isHz: false)
        pTable = readPmgrTable(property: "voltage-states5-sram", isHz: false)
        gpuTable = readPmgrTable(property: "voltage-states9", isHz: true)

        setupIOHID()
        setupIOReport()

        // Prime delta baselines
        _ = sampleMachPerCoreCPU()
        if let sub = ioSubscription, let sd = ioSubbedChannels, let sFn = ioSampleFn {
            prevIOSample = sFn(sub, sd, nil)?.takeRetainedValue()
            prevIOSampleTime = Date().timeIntervalSince1970
        }
    }

    private func setupIOHID() {
        guard let h = dlopen("/System/Library/Frameworks/IOKit.framework/IOKit", RTLD_NOW),
              let p1 = dlsym(h, "IOHIDEventSystemClientCreate"),
              let p2 = dlsym(h, "IOHIDEventSystemClientSetMatching"),
              let p3 = dlsym(h, "IOHIDEventSystemClientCopyServices"),
              let p4 = dlsym(h, "IOHIDServiceClientCopyProperty"),
              let p5 = dlsym(h, "IOHIDServiceClientCopyEvent"),
              let p6 = dlsym(h, "IOHIDEventGetFloatValue") else { return }
        hidCreate = unsafeBitCast(p1, to: CreateClientFn.self)
        hidMatch = unsafeBitCast(p2, to: SetMatchingFn.self)
        hidServices = unsafeBitCast(p3, to: CopyServicesFn.self)
        hidProp = unsafeBitCast(p4, to: CopyPropFn.self)
        hidEvent = unsafeBitCast(p5, to: CopyEventFn.self)
        hidFloat = unsafeBitCast(p6, to: GetFloatFn.self)
    }

    private func setupIOReport() {
        guard let hr = dlopen("/usr/lib/libIOReport.dylib", RTLD_NOW),
              let pCopy = dlsym(hr, "IOReportCopyChannelsInGroup"),
              let pMerge = dlsym(hr, "IOReportMergeChannels"),
              let pSub = dlsym(hr, "IOReportCreateSubscription"),
              let pSamp = dlsym(hr, "IOReportCreateSamples"),
              let pDelta = dlsym(hr, "IOReportCreateSamplesDelta"),
              let pIter = dlsym(hr, "IOReportIterate"),
              let pGrp = dlsym(hr, "IOReportChannelGetGroup"),
              let pSGrp = dlsym(hr, "IOReportChannelGetSubGroup"),
              let pNam = dlsym(hr, "IOReportChannelGetChannelName"),
              let pUni = dlsym(hr, "IOReportChannelGetUnitLabel"),
              let pInt = dlsym(hr, "IOReportSimpleGetIntegerValue"),
              let pCnt = dlsym(hr, "IOReportStateGetCount"),
              let pStN = dlsym(hr, "IOReportStateGetNameForIndex"),
              let pStR = dlsym(hr, "IOReportStateGetResidency") else { return }

        let copyGrp = unsafeBitCast(pCopy, to: CopyGrpFn.self)
        let merge = unsafeBitCast(pMerge, to: MergeFn.self)
        let createSub = unsafeBitCast(pSub, to: SubFn.self)
        ioSampleFn = unsafeBitCast(pSamp, to: SampleFn.self)
        ioDeltaFn = unsafeBitCast(pDelta, to: DeltaFn.self)
        ioIterFn = unsafeBitCast(pIter, to: IterFn.self)
        ioGrpFn = unsafeBitCast(pGrp, to: StrFn.self)
        ioSubGrpFn = unsafeBitCast(pSGrp, to: StrFn.self)
        ioNameFn = unsafeBitCast(pNam, to: StrFn.self)
        ioUnitFn = unsafeBitCast(pUni, to: StrFn.self)
        ioIntFn = unsafeBitCast(pInt, to: IntFn.self)
        ioStCntFn = unsafeBitCast(pCnt, to: CntFn.self)
        ioStNameFn = unsafeBitCast(pStN, to: StNameFn.self)
        ioStResFn = unsafeBitCast(pStR, to: StResFn.self)

        if let base = copyGrp("Energy Model" as CFString, nil, 0, 0, 0) {
            if let g = copyGrp("GPU Stats" as CFString, nil, 0, 0, 0) { merge(base, g, nil) }
            if let c = copyGrp("CPU Stats" as CFString, nil, 0, 0, 0) { merge(base, c, nil) }
            var subbed: Unmanaged<CFMutableDictionary>?
            if let sub = createSub(nil, base, &subbed, 0, nil), let sd = subbed?.takeRetainedValue() {
                ioSubscription = sub
                ioSubbedChannels = sd
            }
        }
    }

    func sampleMachPerCoreCPU() -> [Double] {
        var numCPUsU: natural_t = 0
        var cpuInfo: processor_info_array_t?
        var numCpuInfo: mach_msg_type_number_t = 0
        let kr = host_processor_info(mach_host_self(), PROCESSOR_CPU_LOAD_INFO, &numCPUsU, &cpuInfo, &numCpuInfo)
        guard kr == KERN_SUCCESS, let info = cpuInfo else { return [] }
        defer {
            let size = vm_size_t(numCpuInfo) * vm_size_t(MemoryLayout<integer_t>.size)
            vm_deallocate(mach_task_self_, vm_address_t(bitPattern: info), size)
        }

        let count = Int(numCPUsU)
        var current: [(user: UInt32, sys: UInt32, idle: UInt32, nice: UInt32)] = []
        var pcts: [Double] = []

        for i in 0..<count {
            let base = i * Int(CPU_STATE_MAX)
            let u = UInt32(bitPattern: info[base + Int(CPU_STATE_USER)])
            let s = UInt32(bitPattern: info[base + Int(CPU_STATE_SYSTEM)])
            let id = UInt32(bitPattern: info[base + Int(CPU_STATE_IDLE)])
            let ni = UInt32(bitPattern: info[base + Int(CPU_STATE_NICE)])
            current.append((u, s, id, ni))

            if i < prevCpuTicks.count {
                let p = prevCpuTicks[i]
                let du = u &- p.user
                let ds = s &- p.sys
                let did = id &- p.idle
                let dni = ni &- p.nice
                let tot = du + ds + did + dni
                let active = du + ds + dni
                pcts.append(tot > 0 ? (Double(active) / Double(tot) * 100.0) : 0.0)
            } else {
                pcts.append(0.0)
            }
        }
        prevCpuTicks = current
        return pcts
    }

    func sampleVirtualMemory() -> MemoryBreakdownOut {
        var pageSize: vm_size_t = 16384
        host_page_size(mach_host_self(), &pageSize)
        let ps = Int64(pageSize)

        var vmStat = vm_statistics64()
        var count = mach_msg_type_number_t(MemoryLayout<vm_statistics64_data_t>.size / MemoryLayout<integer_t>.size)
        let kr = withUnsafeMutablePointer(to: &vmStat) {
            $0.withMemoryRebound(to: integer_t.self, capacity: Int(count)) {
                host_statistics64(mach_host_self(), HOST_VM_INFO64, $0, &count)
            }
        }

        let total = staticInfo.total_memory_bytes
        var active: Int64 = 0
        var inactive: Int64 = 0
        var wired: Int64 = 0
        var compressed: Int64 = 0
        var freeBytes: Int64 = 0

        if kr == KERN_SUCCESS {
            active = Int64(vmStat.active_count) * ps
            inactive = Int64(vmStat.inactive_count) * ps
            wired = Int64(vmStat.wire_count) * ps
            compressed = Int64(vmStat.compressor_page_count) * ps
            freeBytes = Int64(vmStat.free_count) * ps
        }

        let avail = min(total, freeBytes + inactive)
        let used = max(0, total - avail)

        // Swap via vm.swapusage
        var swapUsage = xsw_usage()
        var swapSize = MemoryLayout<xsw_usage>.size
        var swapTotal: Int64 = 0
        var swapUsed: Int64 = 0
        if sysctlbyname("vm.swapusage", &swapUsage, &swapSize, nil, 0) == 0 {
            swapTotal = Int64(swapUsage.xsu_total)
            swapUsed = Int64(swapUsage.xsu_used)
        }

        let ollamaBytes = collectOllamaProcessFootprintBytes()
        let maxWS = metalDevice.map { Int64($0.recommendedMaxWorkingSetSize) }
        let curMetal = metalDevice.map { Int64($0.currentAllocatedSize) }

        return MemoryBreakdownOut(
            total_bytes: total,
            used_bytes: used,
            available_bytes: avail,
            active_bytes: active,
            inactive_bytes: inactive,
            wired_bytes: wired,
            compressed_bytes: compressed,
            swap_total_bytes: swapTotal,
            swap_used_bytes: swapUsed,
            ollama_process_bytes: ollamaBytes,
            metal_max_working_set_bytes: maxWS,
            metal_current_allocated_bytes: curMetal
        )
    }

    func sampleIOHIDTemperatures(nowIso: String) -> (dieTemps: [Double], nandTemp: Double?, battTemp: Double?, sensors: [SensorItem]) {
        var dieTemps: [Double] = []
        var nandTemp: Double? = nil
        var battTemp: Double? = nil
        var items: [SensorItem] = []

        guard let createFn = hidCreate,
              let matchFn = hidMatch,
              let servicesFn = hidServices,
              let propFn = hidProp,
              let eventFn = hidEvent,
              let floatFn = hidFloat,
              let client = createFn(kCFAllocatorDefault) else {
            return (dieTemps, nandTemp, battTemp, items)
        }

        let match = ["PrimaryUsagePage": 0xff00, "PrimaryUsage": 5] as CFDictionary
        matchFn(client, match)
        guard let arr = servicesFn(client) as? [AnyObject] else {
            return (dieTemps, nandTemp, battTemp, items)
        }

        var seenNames: Set<String> = []
        for s in arr {
            let rawName = (propFn(s as CFTypeRef, "Product" as CFString) as? String) ?? "unknown"
            if seenNames.contains(rawName) { continue }
            guard let ev = eventFn(s as CFTypeRef, 15, 0, 0) else { continue }
            let val = floatFn(ev, 15 << 16)
            if val <= 0.5 || val >= 135.0 { continue }

            seenNames.insert(rawName)
            let lower = rawName.lowercased()
            if lower.contains("tdie") {
                dieTemps.append(val)
                let cleanId = "temp_" + lower.replacingOccurrences(of: " ", with: "_")
                items.append(SensorItem(
                    sensor_id: cleanId,
                    sensor_name: "SoC Die (\(rawName))",
                    category: "temperature",
                    sensor_source: "iohid",
                    value: val,
                    unit: "C",
                    timestamp: nowIso,
                    status: "valid",
                    note: nil
                ))
            } else if lower.contains("nand") {
                nandTemp = val
            } else if lower.contains("battery") || lower.contains("gas gauge") {
                battTemp = val
            }
        }
        return (dieTemps, nandTemp, battTemp, items)
    }

    func sampleSmartBattery(nowIso: String) -> (dcVolt: Double?, dcCurr: Double?, sysPowerW: Double?, battVolt: Double?, battCurr: Double?, battPct: Double?) {
        let svc = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("AppleSmartBattery"))
        guard svc != 0 else { return (nil, nil, nil, nil, nil, nil) }
        defer { IOObjectRelease(svc) }

        var props: Unmanaged<CFMutableDictionary>?
        guard IORegistryEntryCreateCFProperties(svc, &props, kCFAllocatorDefault, 0) == KERN_SUCCESS,
              let dict = props?.takeRetainedValue() as? [String: Any] else {
            return (nil, nil, nil, nil, nil, nil)
        }

        var dcV: Double? = nil
        var dcA: Double? = nil
        var sysW: Double? = nil

        if let tele = dict["PowerTelemetryData"] as? [String: Any] {
            if let mv = tele["SystemVoltageIn"] as? NSNumber, mv.doubleValue > 0 {
                dcV = mv.doubleValue / 1000.0
            }
            if let ma = tele["SystemCurrentIn"] as? NSNumber, ma.doubleValue >= 0 {
                dcA = ma.doubleValue / 1000.0
            }
            if let mw = (tele["SystemLoad"] as? NSNumber) ?? (tele["SystemPowerIn"] as? NSNumber), mw.doubleValue > 0 {
                sysW = mw.doubleValue / 1000.0
            }
        }

        var bV: Double? = nil
        if let mv = dict["Voltage"] as? NSNumber, mv.doubleValue > 0 {
            bV = mv.doubleValue / 1000.0
        }
        var bA: Double? = nil
        if let ma = (dict["InstantAmperage"] as? NSNumber) ?? (dict["Amperage"] as? NSNumber) {
            bA = ma.doubleValue / 1000.0
        }
        var pct: Double? = nil
        if let cur = dict["CurrentCapacity"] as? NSNumber, let mx = dict["MaxCapacity"] as? NSNumber, mx.doubleValue > 0 {
            pct = (cur.doubleValue / mx.doubleValue) * 100.0
        }
        return (dcV, dcA, sysW, bV, bA, pct)
    }

    func sampleIOReportMetrics() -> (
        cpuPowerW: Double?,
        gpuPowerW: Double?,
        anePowerW: Double?,
        gpuUtilPct: Double?,
        gpuFreqMHz: Double?,
        gpuVoltV: Double?,
        pFreqMHz: Double?,
        pVoltV: Double?,
        eFreqMHz: Double?,
        eVoltV: Double?
    ) {
        guard let sub = ioSubscription,
              let sd = ioSubbedChannels,
              let sFn = ioSampleFn,
              let dFn = ioDeltaFn,
              let iterFn = ioIterFn,
              let gGrp = ioGrpFn,
              let gSub = ioSubGrpFn,
              let gNam = ioNameFn,
              let gUni = ioUnitFn,
              let gInt = ioIntFn,
              let stCnt = ioStCntFn,
              let stNam = ioStNameFn,
              let stRes = ioStResFn else {
            return (nil, nil, nil, nil, nil, nil, nil, nil, nil, nil)
        }

        let now = Date().timeIntervalSince1970
        guard let curSample = sFn(sub, sd, nil)?.takeRetainedValue() else {
            return (nil, nil, nil, nil, nil, nil, nil, nil, nil, nil)
        }
        defer {
            prevIOSample = curSample
            prevIOSampleTime = now
        }

        guard let prev = prevIOSample else {
            return (nil, nil, nil, nil, nil, nil, nil, nil, nil, nil)
        }
        let dt = max(0.05, now - prevIOSampleTime)
        guard let delta = dFn(prev, curSample, nil)?.takeRetainedValue() else {
            return (nil, nil, nil, nil, nil, nil, nil, nil, nil, nil)
        }

        var cpuJ: Double = 0
        var hasCpuE = false
        var gpuJ: Double = 0
        var hasGpuE = false
        var aneJ: Double = 0
        var hasAneE = false

        var gpuUtil: Double? = nil
        var gpuFreq: Double? = nil
        var gpuVolt: Double? = nil

        var pFreqAccum: Double = 0
        var pVoltAccum: Double = 0
        var pSamples: Int = 0

        var eFreqAccum: Double = 0
        var eVoltAccum: Double = 0
        var eSamples: Int = 0

        let eTbl = self.eTable
        let pTbl = self.pTable
        let gTbl = self.gpuTable

        iterFn(delta) { item in
            let grp = (gGrp(item)?.takeUnretainedValue() as String?) ?? ""
            let sgrp = (gSub(item)?.takeUnretainedValue() as String?) ?? ""
            let nm = (gNam(item)?.takeUnretainedValue() as String?) ?? ""
            let unit = ((gUni(item)?.takeUnretainedValue() as String?) ?? "").trimmingCharacters(in: .whitespaces)

            if grp == "Energy Model" {
                let raw = Double(gInt(item, 0))
                if raw > 0 {
                    let scale: Double
                    switch unit {
                    case "nJ": scale = 1e-9
                    case "uJ", "µJ": scale = 1e-6
                    case "mJ": scale = 1e-3
                    default: scale = 1e-3
                    }
                    let joules = raw * scale
                    if nm == "CPU Energy" {
                        cpuJ += joules
                        hasCpuE = true
                    } else if nm == "GPU Energy" {
                        gpuJ += joules
                        hasGpuE = true
                    } else if nm.hasPrefix("ANE") {
                        aneJ += joules
                        hasAneE = true
                    }
                }
            } else if grp == "GPU Stats" && sgrp == "GPU Performance States" && nm == "GPUPH" {
                let cnt = stCnt(item)
                var totalRes: Double = 0
                var activeRes: Double = 0
                var weightedFreq: Double = 0
                var weightedVolt: Double = 0

                for i in 0..<cnt {
                    let sn = (stNam(item, i)?.takeUnretainedValue() as String?) ?? ""
                    let r = Double(max(0, stRes(item, i)))
                    totalRes += r
                    if sn != "OFF" && sn != "IDLE" && r > 0 {
                        activeRes += r
                        if Int(i) < gTbl.count {
                            weightedFreq += r * gTbl[Int(i)].freqMHz
                            weightedVolt += r * gTbl[Int(i)].voltV
                        }
                    }
                }
                if totalRes > 0 {
                    gpuUtil = (activeRes / totalRes) * 100.0
                }
                if activeRes > 0 {
                    gpuFreq = weightedFreq / activeRes
                    if weightedVolt > 0 { gpuVolt = weightedVolt / activeRes }
                } else if gTbl.count > 1 {
                    gpuFreq = 0.0
                }
            } else if grp == "CPU Stats" && (sgrp == "CPU Core Performance States" || sgrp == "CPU Complex Performance States") {
                if nm == "PCPM" || nm.hasPrefix("PCPU") {
                    let cnt = stCnt(item)
                    var actRes: Double = 0
                    var wFreq: Double = 0
                    var wVolt: Double = 0
                    for i in 1..<cnt {
                        let r = Double(max(0, stRes(item, i)))
                        let tblIdx = Int(i - 1)
                        if r > 0 && tblIdx < pTbl.count {
                            actRes += r
                            wFreq += r * pTbl[tblIdx].freqMHz
                            wVolt += r * pTbl[tblIdx].voltV
                        }
                    }
                    if actRes > 0 {
                        pFreqAccum += (wFreq / actRes)
                        pVoltAccum += (wVolt / actRes)
                        pSamples += 1
                    }
                } else if nm == "ECPM" || nm.hasPrefix("ECPU") {
                    let cnt = stCnt(item)
                    var actRes: Double = 0
                    var wFreq: Double = 0
                    var wVolt: Double = 0
                    for i in 1..<cnt {
                        let r = Double(max(0, stRes(item, i)))
                        let tblIdx = Int(i - 1)
                        if r > 0 && tblIdx < eTbl.count {
                            actRes += r
                            wFreq += r * eTbl[tblIdx].freqMHz
                            wVolt += r * eTbl[tblIdx].voltV
                        }
                    }
                    if actRes > 0 {
                        eFreqAccum += (wFreq / actRes)
                        eVoltAccum += (wVolt / actRes)
                        eSamples += 1
                    }
                }
            }
            return 0
        }

        return (
            hasCpuE ? (cpuJ / dt) : nil,
            hasGpuE ? (gpuJ / dt) : nil,
            hasAneE ? (aneJ / dt) : nil,
            gpuUtil,
            gpuFreq,
            gpuVolt,
            pSamples > 0 ? (pFreqAccum / Double(pSamples)) : nil,
            pSamples > 0 ? (pVoltAccum / Double(pSamples)) : nil,
            eSamples > 0 ? (eFreqAccum / Double(eSamples)) : nil,
            eSamples > 0 ? (eVoltAccum / Double(eSamples)) : nil
        )
    }

    func collectSnapshot() -> CollectorPayload {
        let now = Date()
        let nowIso = isoFormatter.string(from: now)
        let nowMs = Int64(now.timeIntervalSince1970 * 1000.0)

        let perCore = sampleMachPerCoreCPU()
        let cpuTotal = perCore.isEmpty ? 0.0 : (perCore.reduce(0, +) / Double(perCore.count))
        let mem = sampleVirtualMemory()
        let memPct = mem.total_bytes > 0 ? (Double(mem.used_bytes) / Double(mem.total_bytes) * 100.0) : 0.0

        let (dieTemps, nandTemp, battTemp, rawDieSensors) = sampleIOHIDTemperatures(nowIso: nowIso)
        let socTempAvg = dieTemps.isEmpty ? nil : (dieTemps.reduce(0, +) / Double(dieTemps.count))
        let socTempMax = dieTemps.max()

        let (dcV, dcA, sysPowerW, battV, battA, battPct) = sampleSmartBattery(nowIso: nowIso)
        let io = sampleIOReportMetrics()

        let thermalRaw = ProcessInfo.processInfo.thermalState
        let thermalStr: String
        switch thermalRaw {
        case .nominal: thermalStr = "nominal"
        case .fair: thermalStr = "fair"
        case .serious: thermalStr = "serious"
        case .critical: thermalStr = "critical"
        @unknown default: thermalStr = "nominal"
        }

        var sensors: [SensorItem] = []

        func addSensor(_ id: String, _ name: String, _ cat: String, _ src: String, _ val: Double?, _ unit: String, unavailReason: String? = nil, permDenied: Bool = false) {
            if let v = val {
                sensors.append(SensorItem(sensor_id: id, sensor_name: name, category: cat, sensor_source: src, value: v, unit: unit, timestamp: nowIso, status: "valid", note: nil))
            } else {
                sensors.append(SensorItem(
                    sensor_id: id,
                    sensor_name: name,
                    category: cat,
                    sensor_source: src,
                    value: nil,
                    unit: unit,
                    timestamp: nowIso,
                    status: permDenied ? "permission_denied" : "unavailable",
                    note: unavailReason
                ))
            }
        }

        // Utilization
        addSensor("cpu_total_utilization", "CPU Total Utilization", "utilization", "mach_host_processor_info", cpuTotal, "%")
        addSensor("gpu_active_utilization", "GPU Active Residency", "utilization", "ioreport", io.gpuUtilPct, "%", unavailReason: "IOReport GPU channel unavailable")
        addSensor("memory_utilization", "Unified Memory Used Ratio", "memory", "mach_vm_info64", memPct, "%")

        // Frequencies
        addSensor("cpu_p_cluster_freq", "CPU P-Cluster Frequency", "frequency", "ioreport_pmgr", io.pFreqMHz, "MHz", unavailReason: "P-Cluster idle or table unavailable")
        addSensor("cpu_e_cluster_freq", "CPU E-Cluster Frequency", "frequency", "ioreport_pmgr", io.eFreqMHz, "MHz", unavailReason: "E-Cluster idle or table unavailable")
        addSensor("gpu_clock_freq", "GPU Core Frequency", "frequency", "ioreport_pmgr", io.gpuFreqMHz, "MHz", unavailReason: "GPU frequency state unavailable")

        // Temperatures
        addSensor("soc_temperature_avg", "SoC Die Average Temp", "temperature", "iohid", socTempAvg, "C", unavailReason: "No IOHID tdie sensors")
        addSensor("soc_temperature_max", "SoC Die Hotspot Temp", "temperature", "iohid", socTempMax, "C", unavailReason: "No IOHID tdie sensors")
        addSensor("nand_ssd_temperature", "NVMe NAND Temperature", "temperature", "iohid", nandTemp, "C", unavailReason: "NAND thermal sensor unavailable")
        addSensor("battery_temperature", "Battery Gas Gauge Temp", "temperature", "iohid", battTemp, "C", unavailReason: "Battery thermal sensor unavailable")

        // Power
        addSensor("system_total_power", "System Total Power", "power", "smart_battery_telemetry", sysPowerW, "W", unavailReason: "PowerTelemetryData unavailable")
        addSensor("gpu_package_power", "GPU Package Power", "power", "ioreport", io.gpuPowerW, "W", unavailReason: "GPU Energy channel zero or unavailable")
        addSensor(
            "cpu_package_power",
            "CPU Package Power",
            "power",
            "ioreport",
            io.cpuPowerW,
            "W",
            unavailReason: "Gated in unprivileged user space on M4 macOS 27.4 (requires privileged powermetrics)",
            permDenied: io.cpuPowerW == nil
        )
        addSensor("ane_package_power", "Apple Neural Engine Power", "power", "ioreport", io.anePowerW, "W", unavailReason: "ANE idle (0 energy delta)")

        // Voltages & Currents
        addSensor("dc_in_voltage", "Adapter DC-In Voltage", "voltage", "smart_battery_telemetry", dcV, "V", unavailReason: "AC adapter disconnected or unsupported")
        addSensor("dc_in_current", "Adapter DC-In Current", "current", "smart_battery_telemetry", dcA, "A", unavailReason: "AC adapter disconnected or unsupported")
        addSensor("cpu_p_cluster_voltage", "CPU P-Cluster Core Voltage (DVFS)", "voltage", "ioreport_pmgr", io.pVoltV, "V", unavailReason: "DVFS voltage table unavailable")
        addSensor("cpu_e_cluster_voltage", "CPU E-Cluster Core Voltage (DVFS)", "voltage", "ioreport_pmgr", io.eVoltV, "V", unavailReason: "DVFS voltage table unavailable")
        addSensor("gpu_core_voltage", "GPU Core Voltage (DVFS)", "voltage", "ioreport_pmgr", io.gpuVoltV, "V", unavailReason: "GPU OFF or DVFS voltage unavailable")
        addSensor("battery_pack_voltage", "Battery Pack Voltage", "voltage", "smart_battery", battV, "V")
        addSensor("battery_pack_current", "Battery Pack Current", "current", "smart_battery", battA, "A")
        addSensor("battery_charge_pct", "Battery State of Charge", "battery", "smart_battery", battPct, "%")

        // Cooling Fan (Spec §3.2: Fanless MacBook Air must return unavailable, NEVER 0)
        if staticInfo.cooling_type == "passive" {
            addSensor(
                "cooling_fan_0_rpm",
                "System Cooling Fan",
                "fan",
                "apple_smc",
                nil,
                "RPM",
                unavailReason: "Passive cooling architecture (\(staticInfo.model_identifier) has no physical fan)"
            )
        } else {
            addSensor("cooling_fan_0_rpm", "System Cooling Fan", "fan", "apple_smc", nil, "RPM", unavailReason: "Active fan RPM key unmapped")
        }

        // Memory breakdown sensors (in GB for chart convenience)
        let gb = 1073741824.0
        addSensor("unified_memory_used_gb", "Unified Memory Used", "memory", "mach_vm_info64", Double(mem.used_bytes) / gb, "GB")
        addSensor("unified_memory_compressed_gb", "Compressed Memory", "memory", "mach_vm_info64", Double(mem.compressed_bytes) / gb, "GB")
        addSensor("swap_memory_used_gb", "Swap Used", "memory", "sysctl_vm", Double(mem.swap_used_bytes) / gb, "GB")
        if let ob = mem.ollama_process_bytes {
            addSensor("ollama_process_memory_gb", "Ollama Footprint Memory", "memory", "libproc_rusage", Double(ob) / gb, "GB")
        } else {
            addSensor("ollama_process_memory_gb", "Ollama Footprint Memory", "memory", "libproc_rusage", nil, "GB", unavailReason: "No active Ollama process detected")
        }

        addSensor("thermal_pressure_level", "Thermal Pressure Level (0-3)", "thermal", "foundation_processinfo", Double(thermalRaw.rawValue), "level")

        // Append individual SoC die thermistors (up to 16 sensors so sensor table is comprehensive)
        sensors.append(contentsOf: rawDieSensors.prefix(16))

        let summary: [String: Double?] = [
            "cpu_utilization_pct": cpuTotal,
            "gpu_utilization_pct": io.gpuUtilPct,
            "memory_used_pct": memPct,
            "soc_temp_c": socTempAvg,
            "cpu_temp_c": socTempMax,
            "gpu_temp_c": socTempAvg,
            "package_power_w": sysPowerW,
            "cpu_power_w": io.cpuPowerW,
            "gpu_power_w": io.gpuPowerW,
            "ane_power_w": io.anePowerW,
            "dc_in_voltage_v": dcV,
            "dc_in_current_a": dcA,
            "p_core_freq_mhz": io.pFreqMHz,
            "e_core_freq_mhz": io.eFreqMHz,
            "gpu_freq_mhz": io.gpuFreqMHz
        ]

        return CollectorPayload(
            timestamp: nowIso,
            timestamp_ms: nowMs,
            collector_backend: "swift_native_m4_collector",
            device_static: staticInfo,
            memory_breakdown: mem,
            per_core_cpu_pct: perCore,
            summary: summary,
            thermal_pressure: thermalStr,
            sensors: sensors
        )
    }
}

// MARK: - CLI Entrypoint

let args = CommandLine.arguments
let isStream = args.contains("--stream")
var intervalMs: Double = 1000.0
if let idx = args.firstIndex(of: "--interval-ms"), idx + 1 < args.count, let v = Double(args[idx + 1]) {
    intervalMs = max(250.0, min(10000.0, v))
}

let collector = MacOSNativeCollector()
let encoder = JSONEncoder()

if !isStream {
    Thread.sleep(forTimeInterval: 0.35)
    let snap = collector.collectSnapshot()
    if let data = try? encoder.encode(snap), let text = String(data: data, encoding: .utf8) {
        print(text)
    }
    exit(0)
} else {
    setbuf(stdout, nil)
    Thread.sleep(forTimeInterval: 0.35)
    while true {
        let loopStart = Date().timeIntervalSince1970
        let snap = collector.collectSnapshot()
        if let data = try? encoder.encode(snap), let text = String(data: data, encoding: .utf8) {
            print(text)
            fflush(stdout)
        }
        let elapsed = Date().timeIntervalSince1970 - loopStart
        let sleepSec = max(0.05, (intervalMs / 1000.0) - elapsed)
        Thread.sleep(forTimeInterval: sleepSec)
    }
}
