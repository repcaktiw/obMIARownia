"""Build Windows resources from the application version, never another literal."""
import re


def windows_version_info(version):
    from PyInstaller.utils.win32.versioninfo import (
        VSVersionInfo,FixedFileInfo,StringFileInfo,StringTable,StringStruct,VarFileInfo,VarStruct,
    )
    if not re.fullmatch(r'\d+\.\d+\.\d+',version):
        raise ValueError('Wersja Windows wymaga formatu major.minor.patch.')
    parts=tuple(map(int,version.split('.')))+(0,)
    if any(part>65535 for part in parts):
        raise ValueError('Składnik wersji przekracza zakres zasobu Windows.')
    strings={'FileDescription':'obMIARownia — analiza objętości hałd',
             'FileVersion':version,'InternalName':'obMIARownia',
             'OriginalFilename':'obMIARownia.exe','ProductName':'obMIARownia','ProductVersion':version}
    return VSVersionInfo(
        ffi=FixedFileInfo(filevers=parts,prodvers=parts,mask=0x3f,flags=0,OS=0x40004,
                          fileType=1,subtype=0,date=(0,0)),
        kids=[StringFileInfo([StringTable('041504B0',[StringStruct(k,v) for k,v in strings.items()])]),
              VarFileInfo([VarStruct('Translation',[0x0415,1200])])])
