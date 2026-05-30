import os,shutil
root=os.path.dirname(os.path.abspath(__file__))
root=os.path.abspath(os.path.join(root,'..'))
dist=os.path.join(root,'dist_nuitka')
print('dist dir:', dist)
# rename/copy executables
if os.path.exists(os.path.join(dist,'main.exe')):
    shutil.copyfile(os.path.join(dist,'main.exe'),os.path.join(dist,'AppexOptimizer.exe'))
    print('copied AppexOptimizer.exe')
if os.path.exists(os.path.join(dist,'license_generator_gui.exe')):
    shutil.copyfile(os.path.join(dist,'license_generator_gui.exe'),os.path.join(dist,'LicenseGenerator.exe'))
    print('copied LicenseGenerator.exe')
# copy assets
assets_src=os.path.join(root,'assets')
if os.path.exists(assets_src):
    shutil.copytree(assets_src, os.path.join(dist,'assets'), dirs_exist_ok=True)
    print('copied assets')
# copy lhm_bridge
lhm_src=os.path.join(root,'tools','lhm_bridge','publish','lhm_bridge.exe')
if os.path.exists(lhm_src):
    destdir=os.path.join(dist,'tools','lhm_bridge','publish')
    os.makedirs(destdir,exist_ok=True)
    shutil.copy(lhm_src, os.path.join(destdir,'lhm_bridge.exe'))
    print('copied lhm_bridge')
# write manifests
manifest='''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">
    <trustInfo xmlns="urn:schemas-microsoft-com:asm.v3">
        <security>
            <requestedPrivileges>
                <requestedExecutionLevel level="requireAdministrator" uiAccess="false"/>
            </requestedPrivileges>
        </security>
    </trustInfo>
</assembly>
'''
for name in ('AppexOptimizer.exe.manifest','LicenseGenerator.exe.manifest'):
    open(os.path.join(dist,name),'w',encoding='utf-8').write(manifest)
    print('wrote', name)
# print sizes
for fname in ('main.exe','AppexOptimizer.exe','license_generator_gui.exe','LicenseGenerator.exe'):
    p=os.path.join(dist,fname)
    if os.path.exists(p):
        print(p, os.path.getsize(p))
print('done')
