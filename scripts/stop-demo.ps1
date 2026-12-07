#requires -Version 5.1
<#
.SYNOPSIS
  Stop the demo servers started by scripts\demo.ps1.

.DESCRIPTION
  Kills whatever is listening on the demo ports (8000 backend, 3000 frontend),
  including child processes such as the Node server behind npm.

.PARAMETER Ports
  Ports to free. Defaults to 8000 and 3000.
#>
[CmdletBinding()]
param(
    [int[]]$Ports = @(8000, 3000)
)

$ErrorActionPreference = "Stop"
$stopped = @()

foreach ($port in $Ports) {
    $listeners = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue
    foreach ($listener in $listeners) {
        $processId = $listener.OwningProcess
        & taskkill.exe /PID $processId /T /F 2>&1 | Out-Null
        $stopped += "$port (pid $processId)"
    }
}

if ($stopped.Count -eq 0) {
    Write-Host "Nothing is listening on $($Ports -join ', ')."
} else {
    Write-Host ("Stopped: " + ($stopped -join ", "))
}
