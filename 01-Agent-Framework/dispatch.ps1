param(
    [Parameter(Mandatory=$true)]
    [ValidatePattern('^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$')]
    [string]$Id,
    [switch]$AllowWrite,
    [switch]$CliMode
)
$ErrorActionPreference = 'Stop'
$cli = 'D:\ds\resources\runtime\cli\bin\dsh.cmd'
$job = Join-Path (Join-Path $PSScriptRoot 'tasks') $Id
$spec = Join-Path $job 'task.md'
$area = Join-Path $job 'workspace'
$reply = Join-Path $job 'reply.md'
$errors = Join-Path $job 'diagnostics.log'
$desktop = 'D:\ds\DeepSeek Harness.exe'
if (!(Test-Path -LiteralPath $area -PathType Container)) { throw "Missing workspace: $area" }
$handoff = Join-Path $job 'handoff.txt'
if ((Test-Path -LiteralPath $reply) -or (Test-Path -LiteralPath $errors) -or (Test-Path -LiteralPath $handoff) -or (Test-Path -LiteralPath (Join-Path $job 'review.md'))) { throw 'Use a new task ID for each attempt.' }
if (Get-ChildItem -LiteralPath (Join-Path $area 'deliverables') -Force) { throw 'Nonempty deliverables. Use a new task ID.' }
$brief = [IO.File]::ReadAllText($spec)
if ([string]::IsNullOrWhiteSpace($brief)) { throw 'Empty task.' }
$mode = if ($AllowWrite) { 'workspace-write' } else { 'read-only' }
$rules = [IO.File]::ReadAllText((Join-Path $PSScriptRoot 'DS.md'))
$task = "$rules`n`n---`nTask ID: $Id`nPermission: $mode`n`n$brief"
$utf8 = [Text.UTF8Encoding]::new($false)
if (!$CliMode) {
    if (!(Test-Path -LiteralPath $desktop -PathType Leaf)) { throw "Missing desktop: $desktop" }
    $template = [IO.File]::ReadAllText((Join-Path $PSScriptRoot 'desktop.txt'))
    $message = $template.Replace('{ID}', $Id).Replace('{MODE}', $mode).Trim()
    $stream = [IO.File]::Open($handoff, 'CreateNew', 'Write', 'None')
    try {
        $bytes = $utf8.GetBytes($message)
        $stream.Write($bytes,0,$bytes.Length)
    } finally { $stream.Dispose() }
    if (!(Get-Process -Name 'DeepSeek Harness' -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 })) {
        Start-Process -FilePath $desktop
    }
    Write-Output "Prepared, NOT submitted. Send this prompt in the experiment workspace: $handoff"
    Write-Output $message
    return
}
if (!(Test-Path -LiteralPath $cli -PathType Leaf)) { throw "Missing CLI: $cli" }
$process = New-Object System.Diagnostics.Process
$start = $process.StartInfo
$start.FileName = $env:ComSpec
$start.Arguments = '/d /s /c ""' + $cli + '" headless --permission-mode ' + $mode + ' -"'
$start.WorkingDirectory = $area
$start.UseShellExecute = $false
$start.CreateNoWindow = $true
$start.RedirectStandardInput = $true
$start.RedirectStandardOutput = $true
$start.RedirectStandardError = $true
$start.StandardOutputEncoding = $utf8
$start.StandardErrorEncoding = $utf8
$lock = [IO.File]::Open($errors, 'CreateNew', 'Write', 'Read')
try {
    Write-Output "Dispatching $Id to DS ($mode)..."
    [void]$process.Start()
    $answer = $process.StandardOutput.ReadToEndAsync()
    $log = $process.StandardError.BaseStream.CopyToAsync($lock)
    $data = $utf8.GetBytes($task)
    $process.StandardInput.BaseStream.Write($data, 0, $data.Length)
    $process.StandardInput.Close()
    $process.WaitForExit()
    $log.GetAwaiter().GetResult() | Out-Null
    $code = $process.ExitCode
    $body = $answer.GetAwaiter().GetResult()
    if ($code -ne 0 -or [string]::IsNullOrWhiteSpace($body)) {
        [IO.File]::WriteAllText((Join-Path $job 'failed.txt'), "Exit $code`n$body", $utf8)
        throw "Dispatch failed. See $errors and failed.txt."
    }
    [IO.File]::WriteAllText($reply, $body, $utf8)
    Write-Output "Ready for independent review: $reply"
} finally {
    $lock.Dispose()
    $process.Dispose()
}
