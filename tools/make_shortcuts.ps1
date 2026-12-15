# Create "SubmittalSearch" shortcuts on the Desktop and in the Start menu that run start.ps1 without a console window.
$repo = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$start = Join-Path $repo 'start.ps1'
$ps = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$targets = @(
    (Join-Path ([Environment]::GetFolderPath('Desktop')) 'SubmittalSearch.lnk'),
    (Join-Path ([Environment]::GetFolderPath('Programs')) 'SubmittalSearch.lnk')
)
$sh = New-Object -ComObject WScript.Shell
foreach ($t in $targets) {
    $l = $sh.CreateShortcut($t)
    $l.TargetPath = $ps
    $l.Arguments = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$start`""
    $l.WorkingDirectory = $repo
    $l.IconLocation = "$env:SystemRoot\System32\imageres.dll,-5302"
    $l.Description = 'Open SubmittalSearch (local)'
    $l.Save()
    Write-Output "shortcut: $t"
}
