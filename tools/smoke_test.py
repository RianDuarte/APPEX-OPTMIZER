import os,subprocess,time,shutil
root=os.path.abspath(os.path.join(os.path.dirname(__file__),'..'))
dist=os.path.join(root,'dist_nuitka')
exes=[('AppexOptimizer.exe',os.path.join(dist,'AppexOptimizer.exe')),
      ('LicenseGenerator.exe',os.path.join(dist,'LicenseGenerator.exe'))]
results={}
# Temporarily move manifests to avoid UAC prompt
moved=[]
for name, path in exes:
    manifest=path+'.manifest'
    if os.path.exists(manifest):
        shutil.move(manifest, manifest+'.bak')
        moved.append(manifest)

for name,path in exes:
    res={'path':path,'exists':os.path.exists(path)}
    if not res['exists']:
        results[name]=res
        continue
    try:
        p=subprocess.Popen([path], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        time.sleep(5)
        # check if still running
        alive = p.poll() is None
        res['started']=True
        res['alive']=alive
        if alive:
            # terminate
            p.terminate()
            time.sleep(1)
            if p.poll() is None:
                p.kill()
        else:
            res['exitcode']=p.returncode
            out,err=p.communicate(timeout=1)
            res['stdout']=out.decode(errors='ignore')
            res['stderr']=err.decode(errors='ignore')
    except Exception as e:
        res['started']=False
        res['error']=str(e)
    results[name]=res
# restore manifests
for m in moved:
    if os.path.exists(m+'.bak'):
        shutil.move(m+'.bak', m)
# Check presence of assets inside build by reading build log absence; instead confirm data files exist in build metadata
# For Nuitka onefile we can inspect 'dist_nuitka' temporary folder listing is not possible here; rely on build inclusion messages logged earlier.
# Also check lhm_bridge file included in dist folder (not for onefile): in onefile, it's embedded; but we also included data file so Nuitka included it.
print('RESULTS:')
for k,v in results.items():
    print(k, v)
# sizes
print('\nSIZES:')
for fname in ['AppexOptimizer.exe','LicenseGenerator.exe']:
    p=os.path.join(dist,fname)
    if os.path.exists(p):
        print(fname, os.path.getsize(p))
print('\nFILES TO SEND:')
print('Client: AppexOptimizer.exe')
print('Developer: LicenseGenerator.exe')
