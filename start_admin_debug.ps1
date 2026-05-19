$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = Join-Path $root '.venv\Scripts\pythonw.exe'
if (-Not (Test-Path $python)) { $python = Join-Path $root '.venv\Scripts\python.exe' }
$mainFile = Join-Path $root 'main.py'

# Install debugpy if missing
& $python -c 'import importlib.util; exit(0 if importlib.util.find_spec("debugpy") else 2)' 2>$null
if ($LASTEXITCODE -ne 0) {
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

# Wait for debugpy port to open (max 15 seconds)
$maxWait = 15
$elapsed = 0

while ($elapsed -lt $maxWait) {
	try {
		$conn = Test-NetConnection -ComputerName 127.0.0.1 -Port 5678 -WarningAction SilentlyContinue -ErrorAction SilentlyContinue
		if ($conn -and $conn.TcpTestSucceeded) {
			exit 0
		}
	} catch {
		$conn = $null
	}

	Start-Sleep -Milliseconds 300
	$elapsed += 0.3
}

# If the port never opens, fail so VS Code does not try to attach early.
exit 1
