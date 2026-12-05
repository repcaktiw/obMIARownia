from pathlib import Path
import tomllib
import pytest
from PIL import Image
from obmiarownia import __version__
from obmiarownia._version import __version__ as source_version
from obmiarownia.branding import APP_NAME, APP_USER_MODEL_ID, asset_path
from tools.windows_version import windows_version_info


def test_package_metadata_has_no_independent_version():
    config=tomllib.loads((Path(__file__).resolve().parents[1]/'pyproject.toml').read_text(encoding='utf-8'))
    assert __version__==source_version
    assert 'version' not in config['project']
    assert 'version' in config['project']['dynamic']
    assert config['tool']['setuptools']['dynamic']['version']['attr']=='obmiarownia._version.__version__'
    assert config['project']['name']=='obmiarownia'


@pytest.mark.parametrize('version',[source_version,'12.34.56'])
def test_windows_versions_derive_from_input(version):
    info=windows_version_info(version)
    expected=tuple(map(int,version.split('.')))+(0,)
    assert info.ffi.fileVersionMS==(expected[0]<<16)|expected[1]
    assert info.ffi.fileVersionLS==(expected[2]<<16)|expected[3]
    assert info.ffi.productVersionMS==info.ffi.fileVersionMS
    assert info.ffi.productVersionLS==info.ffi.fileVersionLS
    strings={entry.name:entry.val for entry in info.kids[0].kids[0].kids}
    assert strings['FileVersion']==version and strings['ProductVersion']==version
    assert strings['ProductName']==APP_NAME
    assert strings['OriginalFilename']==APP_NAME+'.exe'
    assert APP_USER_MODEL_ID=='obMIARownia.Desktop.Application'


def test_icons_have_small_and_high_dpi_sizes_and_transparency():
    with Image.open(asset_path('app.ico')) as image:
        assert {(n,n) for n in (16,20,24,32,40,48,64,96,128,256)}<=image.ico.sizes()
        assert image.convert('RGBA').getchannel('A').getextrema()==(0,255)
    with Image.open(asset_path('app.png')) as image:
        assert image.width==image.height
        assert image.getchannel('A').getextrema()==(0,255)
    with Image.open(asset_path('logo.png')) as image:
        assert image.width / image.height == pytest.approx(144/96)
        image.verify()
