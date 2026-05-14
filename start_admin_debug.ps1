$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = Join-Path $root '.venv\Scripts\pythonw.exe'
if (-Not (Test-Path $python)) { $python = Join-Path $root '.venv\Scripts\python.exe' }
$mainFile = Join-Path $root 'main.py'

# Install debugpy if missing
$check = & $python -c 'import importlib.util; exit(0 if importlib.util.find_spec("debugpy") else 2)' 2>$null
if ($LASTEXITCODE -ne 0) {
	& $python -m pip install debugpy --quiet 2>$null
}

# Start Python with debugpy elevated and hidden
$proc = Start-Process -FilePath $python -ArgumentList "-m debugpy --listen 5678 $mainFile" -Verb RunAs -PassThru -WindowStyle Hidden -ErrorAction Stop

# Wait for debugpy port to open (max 15 seconds)
$maxWait = 15
$elapsed = 0

while ($elapsed -lt $maxWait) {
	try {
		$conn = Test-NetConnection -ComputerName 127.0.0.1 -Port 5678 -WarningAction SilentlyContinue -ErrorAction SilentlyContinue
		if ($conn -and $conn.TcpTestSucceeded) {
			exit 0
		}
	} catch { }
	
	Start-Sleep -Milliseconds 300
	$elapsed += 0.3
}

# Return success (VS Code can still connect)
exit 0
