param(
    [Parameter(Mandatory = $true)][string]$File,
    [Parameter(Mandatory = $true)][long]$TotalBytes,
    [int]$IntervalSeconds = 60,
    [string]$ExitFile
)

$gib = 1GB

function Get-Size([string]$path) {
    if (Test-Path -LiteralPath $path) { return (Get-Item -LiteralPath $path).Length }
    return 0
}

function Write-ProgressLine([long]$size, [double]$rate, [double]$average, [string]$note) {
    $pct = [math]::Min(100.0, 100.0 * $size / $TotalBytes)
    $filled = [int][math]::Round($pct / 100.0 * 30)
    $bar = ("#" * $filled).PadRight(30, "-")
    $eta = "--:--:--"
    if ($rate -gt 0.01) {
        $eta = "{0:hh\:mm\:ss}" -f [TimeSpan]::FromSeconds(($TotalBytes - $size) / $rate)
    }
    $line = "[{0:HH:mm:ss}] [{1}] {2:N2} / {3:N2} GiB ({4:N1}%)  {5:N1} MiB/s  ETA {6}  avg {7:N1} MiB/s" -f `
        (Get-Date), $bar, ($size / $gib), ($TotalBytes / $gib), $pct, ($rate / 1MB), $eta, ($average / 1MB)
    if ($note) { $line = "$line  $note" }
    $width = 120
    try {
        $w = $Host.UI.RawUI.WindowSize.Width
        if ($w -gt 0) { $width = $w }
    } catch {}
    if ($line.Length -ge $width) { $line = $line.Substring(0, $width - 1) }
    Write-Host -NoNewline ("`r" + $line.PadRight($width - 1))
}

$firstSize = Get-Size $File
$firstTime = Get-Date
$prevSize = $firstSize
$prevTime = $firstTime
$stallTicks = 0

Write-Host ("file:   {0}" -f $File)
Write-Host ("target: {0} bytes ({1:N2} GiB), report every {2} s" -f $TotalBytes, ($TotalBytes / $gib), $IntervalSeconds)
Write-ProgressLine $firstSize 0 0 ""

while ($true) {
    $waited = 0
    $exited = $false
    while ($waited -lt $IntervalSeconds) {
        Start-Sleep -Seconds 1
        $waited++
        if ($ExitFile -and (Test-Path -LiteralPath $ExitFile)) { $exited = $true; break }
    }

    $size = Get-Size $File
    $now = Get-Date
    $secs = ($now - $prevTime).TotalSeconds
    if ($secs -lt 1) { $secs = 1 }
    $rate = ($size - $prevSize) / $secs
    $average = 0.0
    $totalSecs = ($now - $firstTime).TotalSeconds
    if ($totalSecs -ge 1) { $average = ($size - $firstSize) / $totalSecs }

    $note = ""
    if ($size -eq $prevSize) {
        $stallTicks++
        $note = "no growth for $([int]($stallTicks * $IntervalSeconds)) s"
    } else {
        $stallTicks = 0
    }

    if ($exited) {
        $code = (Get-Content -LiteralPath $ExitFile -Raw).Trim()
        if ($code -eq "0" -and $size -eq $TotalBytes) {
            Write-ProgressLine $size $average $average "DOWNLOAD FINISHED, curl exit code 0"
        } else {
            Write-ProgressLine $size $average $average "DOWNLOAD STOPPED, curl exit code $code, expected $TotalBytes bytes"
        }
        Write-Host ""
        break
    }

    Write-ProgressLine $size $rate $average $note
    $prevSize = $size
    $prevTime = $now
}
