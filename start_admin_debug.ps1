param(
	[switch]$StartMain
)

if (-not $StartMain) {
	Write-Host "start_admin_debug.ps1 executado sem -StartMain; nao iniciando main.py."
	exit 0
}

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = Join-Path $root '.venv\Scripts\pythonw.exe'
if (-Not (Test-Path $python)) { $python = Join-Path $root '.venv\Scripts\python.exe' }
$mainFile = Join-Path $root 'main.py'
if ($python -like '*\Scripts\pythonw.exe') {
	$siteDebugpy = Join-Path (Split-Path (Split-Path $python -Parent) -Parent) 'Lib\site-packages\debugpy'
} else {
	$siteDebugpy = Join-Path (Split-Path (Split-Path $python -Parent) -Parent) 'Lib\site-packages\debugpy'
}

# Clean previous debugpy sessions for this workspace/port to avoid
# "Server[pid=...] is already being debugged" conflicts on re-run.
try {
	$procs = Get-CimInstance Win32_Process -Filter "name='python.exe' OR name='pythonw.exe'" -ErrorAction SilentlyContinue
	foreach ($p in $procs) {
		$cmd = [string]$p.CommandLine
		if ($cmd -and $cmd -match 'debugpy' -and $cmd -match '127\.0\.0\.1:5678' -and $cmd -match 'main\.py') {
			try {
				Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
			} catch { }
		}
	}
} catch { }

try {
	$conn = Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort 5678 -ErrorAction SilentlyContinue |
		Select-Object -First 1
	if ($conn -and $conn.OwningProcess) {
		try {
			Stop-Process -Id $conn.OwningProcess -Force -ErrorAction SilentlyContinue
		} catch { }
	}
} catch { }


# Install debugpy if missing
if (-Not (Test-Path $siteDebugpy)) {
	& $python -m pip install debugpy --quiet 2>$null
}

# Start Python with debugpy elevated and hidden
Start-Process -FilePath $python -ArgumentList @(
	'-m',
	'debugpy',
	'--listen',
	'127.0.0.1:5678',
	'--wait-for-client',
	$mainFile
) -Verb RunAs -PassThru -WindowStyle Hidden -ErrorAction Stop

# Wait for debugpy port to open (max 6 seconds)
$maxWait = 6
$elapsed = 0.0

function Test-DebugPort {
	try {
		$client = New-Object System.Net.Sockets.TcpClient
		$client.Connect('127.0.0.1', 5678)
		$client.Close()
		return $true
	} catch {
		return $false
	}
}

while ($elapsed -lt $maxWait) {
	if (Test-DebugPort) {
		exit 0
	}

	Start-Sleep -Milliseconds 200
	$elapsed += 0.2
}

# If the port never opens, fail so VS Code does not try to attach early.
exit 1
