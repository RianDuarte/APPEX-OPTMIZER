import subprocess
import time
import json

# Simplified test script: avoid nested quoting by using triple-quoted Python strings
steps = [
    ("powercfg_list",    "powercfg -list"),
    ("cpu_throttle",     "powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMIN 100; powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMAX 100; powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMIN 100; powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMAX 100; powercfg /setactive SCHEME_CURRENT"),
    ("cstate_disable",   "powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR CSTATE 0; powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR CSTATE 0; powercfg /setactive SCHEME_CURRENT"),
    ("core_parking",     "powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR CPMINCORES 100; powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR CPMINCORES 100; powercfg /setactive SCHEME_CURRENT"),
    ("usb_poll",         "powershell -Command Set-ItemProperty -Path HKLM:\\SYSTEM\\CurrentControlSet\\Services\\usbhid\\Parameters -Name PollInterval -Type DWord -Value 1 -Force"),
    ("usb_selective",    "powercfg /setacvalueindex SCHEME_CURRENT SUB_USB USBSELECTIVE 0; powercfg /setdcvalueindex SCHEME_CURRENT SUB_USB USBSELECTIVE 0; powercfg /setactive SCHEME_CURRENT"),
    ("mouse_raw",        "powershell -Command Set-ItemProperty -Path 'HKCU:\\Control Panel\\Mouse' -Name MouseSpeed -Value 0 -Force"),
    ("game_dvr",         "powershell -Command Set-ItemProperty -Path 'HKCU:\\System\\GameConfigStore' -Name GameDVR_Enabled -Type DWord -Value 0 -Force"),
    ("multimedia",       "powershell -Command Set-ItemProperty -Path 'HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile' -Name SystemResponsiveness -Type DWord -Value 0 -Force"),
    ("tcp_tweak",        "powershell -Command $ifs = Get-ChildItem 'HKLM:\\SYSTEM\\CurrentControlSet\\Services\\Tcpip\\Parameters\\Interfaces' -ErrorAction SilentlyContinue; foreach ($i in $ifs) { Set-ItemProperty -Path $i.PSPath -Name TCPNoDelay -Type DWord -Value 1 -Force -ErrorAction SilentlyContinue; Set-ItemProperty -Path $i.PSPath -Name TcpAckFrequency -Type DWord -Value 1 -Force -ErrorAction SilentlyContinue }"),
    ("power_throttle",   "powershell -Command New-Item -Path 'HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Power\\PowerThrottling' -Force | Out-Null; Set-ItemProperty -Path 'HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Power\\PowerThrottling' -Name PowerThrottlingOff -Type DWord -Value 1 -Force"),
    ("menu_delays",      "powershell -Command Set-ItemProperty -Path 'HKCU:\\Control Panel\\Desktop' -Name MenuShowDelay -Type DWord -Value 0 -Force; Set-ItemProperty -Path 'HKCU:\\Control Panel\\Desktop' -Name ForegroundLockTimeout -Type DWord -Value 0 -Force"),
]

ok = 0
warns = []
for desc, cmd in steps:
    print(f"Executing: {desc}")
    try:
        p = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', cmd], capture_output=True, text=True, timeout=40)
        rc = p.returncode
        out = (p.stdout or '').strip()
        err = (p.stderr or '').strip()
        if rc == 0:
            ok += 1
            print("  OK\n")
        else:
            warns.append((desc, err or out or str(rc)))
            print(f"  FAIL: rc={rc} err={err or out}\n")
    except Exception as e:
        warns.append((desc, str(e)))
        print(f"  EXC: {e}\n")
    time.sleep(0.3)

print('\nSummary:')
print(f"  ok_count={ok} total={len(steps)}")
if warns:
    print('  warnings:')
    for d,e in warns:
        print(f"    - {d}: {e}")
else:
    print('  no warnings')

with open('test_apply_result.json','w',encoding='utf-8') as f:
    json.dump({'ok':ok,'total':len(steps),'warnings': [ {'desc':d,'err':e} for d,e in warns]}, f, ensure_ascii=False, indent=2)

print('\nWrote test_apply_result.json')
