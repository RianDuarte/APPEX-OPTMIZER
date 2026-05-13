$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = Join-Path $root '.venv\Scripts\python.exe'
$args = @('-m', 'debugpy', '--listen', '5678', '--wait-for-client', (Join-Path $root 'main.py'))
Start-Process -Verb RunAs -WindowStyle Hidden -FilePath $python -ArgumentList $args | Out-Null

for ($i = 0; $i -lt 240; $i++) {
	try {
		$ready = Test-NetConnection -ComputerName 127.0.0.1 -Port 5678 -InformationLevel Quiet -WarningAction SilentlyContinue
		if ($ready) { exit 0 }
	} catch {
	}
	Start-Sleep -Milliseconds 250
}

throw 'Elevated debug server did not open port 5678 in time.'
