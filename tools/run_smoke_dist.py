import subprocess, time, os, json
root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
dist = os.path.join(root, 'dist')
results = {}
for name in ('AppexOptimizer.exe','LicenseGenerator.exe'):
    path = os.path.join(dist, name)
    res = {'path': path, 'exists': os.path.exists(path)}
    if not res['exists']:
        results[name] = res
        continue
    try:
        p = subprocess.Popen([path], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        time.sleep(3)
        alive = p.poll() is None
        res['started'] = True
        res['alive'] = alive
        if alive:
            p.terminate()
            time.sleep(1)
            if p.poll() is None:
                p.kill()
        else:
            res['exitcode'] = p.returncode
            out, err = p.communicate(timeout=1)
            res['stdout'] = out.decode(errors='ignore')
            res['stderr'] = err.decode(errors='ignore')
    except Exception as e:
        res['started'] = False
        res['error'] = str(e)
    results[name] = res
print(json.dumps(results, indent=2))
