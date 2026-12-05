"""Read-only verification of the built PE version and exact icon resources."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pefile
from obmiarownia import __version__
from obmiarownia.branding import APP_NAME, asset_path


def verify(executable):
    raw=asset_path('app.ico').read_bytes()
    count=struct.unpack_from('<H',raw,4)[0]
    expected=[]
    for i in range(count):
        width,height,_,_,_,_,size,offset=struct.unpack_from('<BBBBHHII',raw,6+i*16)
        expected.append((width or 256,height or 256,raw[offset:offset+size]))
    image=pefile.PE(str(executable))
    icons={};groups=[]
    for resource in image.DIRECTORY_ENTRY_RESOURCE.entries:
        if resource.id not in (3,14):
            continue
        for item in resource.directory.entries:
            entry=item.directory.entries[0].data.struct
            data=image.get_data(entry.OffsetToData,entry.Size)
            if resource.id==3:
                icons[item.id]=data
            else:
                groups.append(data)
    expected_hashes=Counter(hashlib.sha256(data).hexdigest() for _,_,data in expected)
    matching=False
    for group in groups:
        n=struct.unpack_from('<H',group,4)[0]
        ids=[struct.unpack_from('<BBBBHHIH',group,6+i*14)[-1] for i in range(n)]
        if Counter(hashlib.sha256(icons[i]).hexdigest() for i in ids)==expected_hashes:
            matching=True
    assert matching,'Ikony w EXE nie odpowiadają dostarczonemu plikowi ICO'
    strings={}
    for block in image.FileInfo:
        for section in block:
            if section.Key==b'StringFileInfo':
                for table in section.StringTable:
                    strings.update({k.decode('utf-8'):v.decode('utf-8') for k,v in table.entries.items()})
    assert strings['FileVersion']==__version__ and strings['ProductVersion']==__version__
    assert strings['ProductName']==APP_NAME and strings['OriginalFilename']==APP_NAME+'.exe'
    fixed=image.VS_FIXEDFILEINFO[0]
    numbers=tuple(map(int,__version__.split('.')))+(0,)
    assert (fixed.FileVersionMS>>16,fixed.FileVersionMS&65535,fixed.FileVersionLS>>16,fixed.FileVersionLS&65535)==numbers
    image.close()
    return {'version':__version__,'windows_strings':strings,'icon_frames_match':True,
            'icon_sizes':[(w,h) for w,h,_ in expected],
            'exe_sha256':hashlib.sha256(Path(executable).read_bytes()).hexdigest()}


if __name__=='__main__':
    result=verify(Path('dist/obMIARownia.exe'))
    folder=Path('output/branding');folder.mkdir(parents=True,exist_ok=True)
    (folder/'exe-resources.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print('EXE version and all icon frames verified:',result['version'])
