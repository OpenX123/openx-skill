$ErrorActionPreference = 'Stop'
$entry = Join-Path $PSScriptRoot 'scripts/setup.py'
foreach ($name in @('python', 'py', 'python3')) {
    foreach ($exe in @(Get-Command -Name $name -CommandType Application -All -ErrorAction SilentlyContinue)) {
        if ($exe.Source -match '\\Microsoft\\WindowsApps\\python3?\.exe$') { continue }
        $prefix = @()
        if ($name -eq 'py') { $prefix = @('-3') }
        & $exe.Source @prefix -c 'import sys; sys.exit(sys.version_info < (3,11))'
        if ($LASTEXITCODE -eq 0) {
            & $exe.Source @prefix -B -X utf8 $entry @args
            exit $LASTEXITCODE
        }
    }
}
Write-Error 'OpenX 需要 Python 3.11 或更高版本。请安装并确保能运行 python、py -3 或 python3。'
exit 2
