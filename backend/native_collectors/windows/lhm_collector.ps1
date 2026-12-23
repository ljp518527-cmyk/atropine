# Atropine 1.0 Windows Native Sensor Helper (LibreHardwareMonitor WMI + PerfCounters)
# Restricted local stdout JSON emitter — invoked by backend/hardware/adapters/windows.py
$ErrorActionPreference = "SilentlyContinue"

$out = @{
    lhm_available = $false
    sensors = @()
}

$lhm = Get-CimInstance -Namespace "root/LibreHardwareMonitor" -ClassName "Sensor"
if (-not $lhm) {
    $lhm = Get-CimInstance -Namespace "root/OpenHardwareMonitor" -ClassName "Sensor"
}

if ($lhm) {
    $out.lhm_available = $true
    foreach ($s in $lhm) {
        $out.sensors += @{
            identifier = [string]$s.Identifier
            name       = [string]$s.Name
            type       = [string]$s.SensorType
            value      = [double]$s.Value
        }
    }
}

$out | ConvertTo-Json -Compress -Depth 4
