"""Real ZIP/JSON round trips, analytic geometry, attachment and failure cases."""
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED

import pytest
from matplotlib.figure import Figure
from shapely.geometry import Polygon

from obmiarownia import project_file as F
from obmiarownia.earthworks_snapshot import (
    snapshot_from_run, SnapshotPresentation, SnapshotContext, BoundaryProvenance,
    FileReference, SourceSelection, AttachmentReference,
)
from obmiarownia.earthworks_process import run_earthworks
from obmiarownia.cross_section_view import draw_section
from obmiarownia.alignment import load_alignment
from obmiarownia.landxml import load, save
from obmiarownia.model import Mesh
from test_earthworks_snapshot import axis, boxes, walk, no_calculations_or_sources, DATA


def result(tmp_path, kind='flat'):
    a = axis(tmp_path)
    m, r = boxes([(-1,11,0,10)],lambda n:2), boxes([(-1,11,0,10)])
    start,end,step,window = 0,10,5,None
    if kind == 'cross':
        m,r = boxes([(-1,11,-3,2)],lambda n:-n),boxes([(-1,11,-3,2)])
        start,end,step = 5,6,1
    elif kind == 'zero':
        m = boxes([(-1,11,0,10)])
    elif kind == 'missing':
        m = boxes([(20,21,0,10)])
    elif kind == 'incomplete':
        r = boxes([(20,21,0,10)])
    elif kind == 'disjoint':
        m = boxes([(-1,11,-3,-1),(-1,11,1,3)],lambda n:3)
        r = boxes([(-1,11,-3,3)])
        start,end,step = 2,8,3
    elif kind == 'hole':
        g = json.loads((DATA/'reference-values.json').read_bytes())['proposed_small_fixtures']['internal_hole']
        m = Mesh('ring',g['measurement_outer_E_N_H']+g['measurement_inner_E_N_H'],g['faces_0based'],unit='meter')
        start,end,step = 5,6,1
    elif kind == 'extrap':
        m,r = boxes([(-1,11,0,10)],lambda n:10),boxes([(-1,11,2,8)],lambda n:3+n)
        start,end,step = 5,6,1
    elif kind == 'replacement':
        from test_profile_sampling import strip,combine
        m = combine(*(strip([s-.02,s+.02],[2.12,1.88]) for s in (5,6)))
        r = boxes([(-1,11,-10,10)])
        start,end,step = 5,6,1
    elif kind == 'clothoid':
        a = load_alignment(DATA/'clothoids/enter-ccw.xml')
        m,r = boxes([(-1000,1000,-1000,1000)],lambda n:2),boxes([(-1000,1000,-1000,1000)])
        start,end,step,window = a.info.station_start,a.station_end,50,(-10,10)
    return snapshot_from_run(run_earthworks(a,m,r,start,end,step,t_range=window))


def zip_data(path):
    with ZipFile(path) as archive:
        return {name:archive.read(name) for name in archive.namelist()}


def rewrite(path, mutate):
    data = zip_data(path)
    mutate(data)
    with ZipFile(path,'w',compression=ZIP_DEFLATED) as archive:
        for name,raw in data.items(): archive.writestr(name,raw)


def alter_snapshot(data, change):
    raw = json.loads(data[F.SNAPSHOT_PATH])
    change(raw['data'])
    data[F.SNAPSHOT_PATH] = json.dumps(raw,ensure_ascii=False).encode()
    manifest = json.loads(data['manifest.json'])
    manifest['snapshot']['sha256'] = sha256(data[F.SNAPSHOT_PATH]).hexdigest()
    manifest['snapshot']['size_bytes'] = len(data[F.SNAPSHOT_PATH])
    data['manifest.json'] = json.dumps(manifest).encode()


@pytest.mark.parametrize('kind,cut,fill',[
    ('flat',0,20),('cross',2,4.5),('zero',0,0),('missing',0,0),
    ('incomplete',None,None),('disjoint',0,12),('hole',0,60),
    ('extrap',4.5,24.5),('replacement',0,4.12),('clothoid',0,40),
])
def test_round_trip_physical_results_geometry_and_full_diagnostics(tmp_path,monkeypatch,kind,cut,fill):
    original = result(tmp_path,kind)
    no_calculations_or_sources(monkeypatch)
    (tmp_path/'axis.xml').unlink()
    path = tmp_path/'saved.obmiar'
    F.save_project(path,original)
    loaded = F.load_project(path)
    snap = loaded.snapshot
    assert snap == original
    assert tuple(walk(snap))
    view = SnapshotPresentation(snap)
    assert view.table_values(0) == SnapshotPresentation(original).table_values(0)
    assert snap.diagnostics == original.diagnostics and snap.issues == original.issues
    for saved,source in zip(snap.sections,original.sections,strict=True):
        assert saved.station.hex() == source.station.hex()
        assert saved.profile_spans_3d('measurement') == source.profile_spans_3d('measurement')
        assert saved.comparison == source.comparison
        assert saved.sampling == source.sampling
    if cut is None:
        assert view.table is None and not snap.complete
        assert view.section(0).comparison.uncompared_ranges
    else:
        assert view.section(0).areas.cut_area == pytest.approx(cut,abs=1e-10)
        assert view.section(0).areas.fill_area == pytest.approx(fill,abs=1e-10)
        for category,area in [('cut',cut),('fill',fill)]:
            assert sum(Polygon(r.vertices).area for r in snap.sections[0].comparison.regions
                       if r.kind == category) == pytest.approx(area,abs=1e-10)
        assert snap.table.balance == original.table.balance
        assert snap.table.rows[0].interval is None
    if kind == 'replacement':
        assert [s.geometry_frame.station for s in snap.sections] == [4.99,5.99]
        assert snap.table.rows[1].interval.distance == 1
    if kind == 'missing': assert snap.sections[0].areas.measurement_missing
    if kind == 'zero': assert not snap.sections[0].areas.measurement_missing
    if kind == 'clothoid': assert snap.axis.segments[0].radius_start is None
    if kind == 'flat': assert snap.table.total_fill_volume == 200
    draw_section(Figure().add_subplot(),view.section(0))


def with_sources(tmp_path):
    m,r = boxes([(-1,11,0,10)],lambda n:2),boxes([(-1,11,0,10)])
    m.name,r.name = 'pomiar','odniesienie'
    xml = tmp_path/'one.xml'
    save(xml,[m,r])
    text = xml.read_text(encoding='utf-8')
    text = text.replace('</LandXML>','<Alignments><Alignment name="test" staStart="0" length="10"><CoordGeom>'
        '<Line length="10"><Start>0 0</Start><End>0 10</End></Line></CoordGeom></Alignment></Alignments></LandXML>')
    xml.write_text(text,encoding='utf-8')
    cad = tmp_path/'edited.dxf'
    cad.write_bytes(b'0\nSECTION\n2\nENTITIES\n0\nENDSEC\n0\nEOF\n')
    run = run_earthworks(load_alignment(xml),load(xml,index=0),load(xml,index=1),0,10,5)
    context = SnapshotContext(BoundaryProvenance(0,'axis',0),BoundaryProvenance(10,'axis',10),
        tuple(FileReference(key,path.name,path.name,sha256(path.read_bytes()).hexdigest(),path.stat().st_size)
              for key,path in [('xml',xml),('cad',cad)]),
        (SourceSelection('axis','xml',0,'test'),SourceSelection('measurement','xml',0,'pomiar'),
         SourceSelection('reference','xml',1,'odniesienie')),
        (AttachmentReference('xml','source_landxml'),AttachmentReference('cad','cad_edited')))
    return snapshot_from_run(run,context=context),xml,cad


@pytest.mark.parametrize('xml_flag,cad_flag',[(False,False),(False,True),(True,False),(True,True)])
def test_independent_attachment_options_one_xml_multiple_roles_and_missing_sources(tmp_path,monkeypatch,xml_flag,cad_flag):
    snap,xml,cad = with_sources(tmp_path)
    raw_xml,raw_cad = xml.read_bytes(),cad.read_bytes()
    path = tmp_path/'project.obmiar'
    F.save_project(path,snap,include_sources=xml_flag,include_cad=cad_flag)
    doc = F.load_project(path)
    assert {a.file_id for a in doc.attachments} == ({'xml'} if xml_flag else set())|({'cad'} if cad_flag else set())
    assert len(doc.sources) == 1 and doc.sources[0].roles == ('axis','measurement','reference')
    assert doc.sources[0].external_status == 'matching'
    assert [s.element_index for s in doc.snapshot.inputs.selections] == [0,0,1]
    assert doc.snapshot.table.total_fill_volume == 200
    if xml_flag: assert doc.read_attachment('xml') == raw_xml
    if cad_flag: assert doc.read_attachment('cad') == raw_cad
    xml.unlink(); cad.unlink()
    no_calculations_or_sources(monkeypatch)
    doc = F.load_project(path)
    assert doc.sources[0].external_status == 'missing'
    assert doc.sources[0].usable_copy == ('embedded' if xml_flag else None)
    assert doc.snapshot.table.balance == 200
    if xml_flag: assert doc.read_attachment('xml') == raw_xml
    if cad_flag: assert doc.read_attachment('cad') == raw_cad


def test_changed_sources_are_reported_and_never_attached_as_original(tmp_path):
    snap,xml,_ = with_sources(tmp_path)
    path = tmp_path/'project.obmiar'
    F.save_project(path,snap)
    before = path.read_bytes()
    xml.write_bytes(b'changed source')
    assert F.load_project(path).sources[0].external_status == 'changed'
    with pytest.raises(F.ProjectError,match='zmienione'):
        F.save_project(path,snap,include_sources=True,overwrite=True)
    assert path.read_bytes() == before
    assert not list(tmp_path.glob('.obmiar-*'))


def test_missing_context_fingerprint_and_source_are_not_guessed(tmp_path):
    snap = result(tmp_path)
    with pytest.raises(F.ProjectError,match='SnapshotContext'):
        F.save_project(tmp_path/'unknown.obmiar',snap,include_sources=True)
    snap,xml,_ = with_sources(tmp_path)
    files = tuple(replace(f,sha256=None) if f.file_id == 'xml' else f for f in snap.inputs.files)
    missing_hash = replace(snap,inputs=replace(snap.inputs,files=files))
    with pytest.raises(F.ProjectError,match='fingerprintu'):
        F.save_project(tmp_path/'unknown.obmiar',missing_hash,include_sources=True)
    xml.unlink()
    with pytest.raises(F.ProjectError,match='Brak pliku'):
        F.save_project(tmp_path/'unknown.obmiar',snap,include_sources=True)


def test_moved_project_save_as_rebases_sources_and_preserves_embedded_copies(tmp_path):
    folder = tmp_path/'original';folder.mkdir()
    snap,xml,cad = with_sources(folder)
    first = folder/'a.obmiar'
    F.save_project(first,snap,include_sources=True,include_cad=True)
    doc = F.load_project(first)
    second = tmp_path/'other/deeper/b.obmiar'
    F.save_project(second,doc,include_sources=True,include_cad=True)
    loaded = F.load_project(second)
    assert loaded.sources[0].external_status == 'matching'
    assert loaded.snapshot.inputs.files[0].relative_path == '../../original/one.xml'
    assert loaded.sources[0].external_path == xml.resolve()
    xml.unlink();cad.unlink()
    third = tmp_path/'third/c.obmiar'
    F.save_project(third,loaded,include_sources=True,include_cad=True)
    moved = tmp_path/'moved';moved.mkdir()
    shutil.copyfile(third,moved/'c.obmiar')
    reopened = F.load_project(moved/'c.obmiar')
    assert reopened.sources[0].usable_copy == 'embedded'
    assert reopened.snapshot.table.balance == 200
    assert reopened.read_attachment('xml') == doc.read_attachment('xml')


def test_cross_volume_relative_failure_records_no_absolute_fallback(tmp_path,monkeypatch):
    snap,xml,_ = with_sources(tmp_path)
    def cross_volume(*args): raise ValueError('different Windows drives')
    monkeypatch.setattr(F.os.path,'relpath',cross_volume)
    path = tmp_path/'a.obmiar'
    F.save_project(path,snap,include_sources=True,file_paths={'xml':xml})
    doc = F.load_project(path)
    assert all(f.relative_path is None for f in doc.snapshot.inputs.files)
    assert doc.sources[0].external_status == 'missing' and doc.sources[0].usable_copy == 'embedded'


def test_fresh_python_process_opens_without_xml_or_original_run(tmp_path):
    snap = result(tmp_path)
    path = tmp_path/'fresh.obmiar'
    F.save_project(path,snap)
    (tmp_path/'axis.xml').unlink()
    program = ('from obmiarownia.project_file import load_project; import sys; '
               'from obmiarownia.earthworks_snapshot import SnapshotPresentation; '
               'p=load_project(sys.argv[1]); v=SnapshotPresentation(p.snapshot); '
               'print(v.table.balance, v.section(1).frame.center_en)')
    completed = subprocess.run([sys.executable,'-c',program,str(path)],capture_output=True,text=True,check=True)
    assert completed.stdout.strip() == '200.0 (5.0, 0.0)'


@pytest.mark.parametrize('damage',['required_missing','required_hash','invalid_json','duplicate_key','nan','invalid_utf8'])
def test_required_damage_fails_without_partial_result(tmp_path,damage):
    path = tmp_path/'a.obmiar';F.save_project(path,result(tmp_path))
    def mutate(data):
        if damage == 'required_missing': del data[F.SNAPSHOT_PATH]
        elif damage == 'required_hash': data[F.SNAPSHOT_PATH] += b' '
        else:
            raw = {'invalid_json':b'{','duplicate_key':b'{"kind":1,"kind":2}',
                   'nan':b'{"kind":NaN}','invalid_utf8':b'\xff'}[damage]
            data[F.SNAPSHOT_PATH] = raw
            manifest = json.loads(data['manifest.json'])
            manifest['snapshot'].update(sha256=sha256(raw).hexdigest(),size_bytes=len(raw))
            data['manifest.json'] = json.dumps(manifest).encode()
    rewrite(path,mutate)
    with pytest.raises(F.ProjectError): F.load_project(path)


@pytest.mark.parametrize('change',[
    lambda d:d.update(module='other'),
    lambda d:d.update(schema_version=True),
    lambda d:d['sections'][0]['data'].update(section_id='not-a-uuid'),
    lambda d:d['sections'][1]['data'].update(section_id=d['sections'][0]['data']['section_id']),
    lambda d:d['sections'][0]['data'].update(station_text='0.00'),
    lambda d:d['table']['data'].update(balance=999),
    lambda d:d['inputs']['data']['selections'][0]['data'].update(file_id='absent'),
    lambda d:d['sections'][0]['data']['geometry_frame']['data'].update(center_en=[999,999]),
])
def test_checked_schema_and_references_even_with_recomputed_hash(tmp_path,change):
    path = tmp_path/'a.obmiar';F.save_project(path,result(tmp_path))
    rewrite(path,lambda data:alter_snapshot(data,change))
    with pytest.raises(F.ProjectError): F.load_project(path)


@pytest.mark.parametrize('missing',[False,True])
@pytest.mark.parametrize('role',['xml','cad'])
def test_optional_attachment_damage_is_isolated(tmp_path,missing,role):
    snap,xml,_ = with_sources(tmp_path)
    path = tmp_path/'a.obmiar';F.save_project(path,snap,include_cad=role=='cad',include_sources=role=='xml')
    def mutate(data):
        member = json.loads(data['manifest.json'])['attachments'][0]['path']
        if missing: del data[member]
        else: data[member] = b'damaged CAD'
    rewrite(path,mutate)
    if role == 'xml':xml.unlink()
    doc = F.load_project(path)
    assert doc.snapshot.table.balance == 200 and doc.warnings
    assert not doc.attachments[0].available
    with pytest.raises(F.ProjectError):doc.read_attachment(role)


def test_unknown_version_is_never_overwritten(tmp_path):
    snap = result(tmp_path);path = tmp_path/'a.obmiar';F.save_project(path,snap)
    def mutate(data):
        m = json.loads(data['manifest.json']);m['version'] = 999
        data['manifest.json'] = json.dumps(m).encode()
    rewrite(path,mutate)
    original = path.read_bytes()
    with pytest.raises(F.UnsupportedProjectVersion): F.load_project(path)
    with pytest.raises(F.UnsupportedProjectVersion): F.save_project(path,snap,overwrite=True)
    assert path.read_bytes() == original


@pytest.mark.parametrize('stage',['write','verify','replace'])
def test_atomic_save_preserves_previous_project_on_failure(tmp_path,monkeypatch,stage):
    snap = result(tmp_path);path = tmp_path/'a.obmiar';F.save_project(path,snap)
    old = path.read_bytes()
    def fail(*args,**kwargs):raise OSError('simulated disk/lock failure')
    if stage == 'write':monkeypatch.setattr(F.ZipFile,'writestr',fail)
    elif stage == 'verify':monkeypatch.setattr(F,'load_project',fail)
    else:monkeypatch.setattr(F.os,'replace',fail)
    with pytest.raises(F.ProjectError,match='poprzedni'):
        F.save_project(path,snap,overwrite=True)
    assert path.read_bytes() == old
    assert not list(tmp_path.glob('.obmiar-*'))


@pytest.mark.parametrize('name',['../escaped','/absolute','C:/drive','bad\\path','attachments//empty','attachments/./dot'])
def test_dangerous_member_names_rejected_without_extraction(tmp_path,name):
    path = tmp_path/'a.obmiar';F.save_project(path,result(tmp_path))
    rewrite(path,lambda data:data.update({name:b'payload'}))
    # ZipFile's Windows writer can normalize backslash to a safe slash;
    # that unlisted member must still be rejected.
    with pytest.raises(F.ProjectError,match='ścieżka|spoza manifestu'):
        F.load_project(path)
    assert not (tmp_path.parent/'escaped').exists()


def test_limits_bad_zip_and_overwrite_guard(tmp_path,monkeypatch):
    snap = result(tmp_path);path = tmp_path/'a.obmiar';F.save_project(path,snap)
    with pytest.raises(FileExistsError):F.save_project(path,snap)
    monkeypatch.setattr(F,'MAX_SNAPSHOT_BYTES',20)
    with pytest.raises(F.ProjectError,match='limit'):
        F.load_project(path)
    invalid = tmp_path/'invalid.obmiar';invalid.write_bytes(b'not a zip')
    with pytest.raises(F.ProjectError):F.load_project(invalid)


def test_relocation_with_external_files_and_no_attachments(tmp_path):
    original = tmp_path/'old'; original.mkdir()
    snap,xml,cad = with_sources(original)
    F.save_project(original/'p.obmiar',snap)
    moved = tmp_path/'moved';moved.mkdir()
    for path in (xml,cad,original/'p.obmiar'):
        shutil.copyfile(path,moved/path.name)
    xml.unlink();cad.unlink()
    loaded = F.load_project(moved/'p.obmiar')
    assert loaded.sources[0].external_status == 'matching'
    assert loaded.sources[0].external_path == (moved/'one.xml').resolve()


def test_manifest_missing_duplicate_member_and_unknown_type(tmp_path):
    path = tmp_path/'p.obmiar';snap = result(tmp_path)
    F.save_project(path,snap)
    rewrite(path,lambda data: data.pop('manifest.json'))
    with pytest.raises(F.ProjectError):F.load_project(path)
    F.save_project(tmp_path/'q.obmiar',snap)
    path = tmp_path/'q.obmiar'
    raw = zip_data(path)[F.SNAPSHOT_PATH]
    with pytest.warns(UserWarning,match='Duplicate'):
        with ZipFile(path,'a') as archive:archive.writestr(F.SNAPSHOT_PATH,raw)
    with pytest.raises(F.ProjectError,match='powtórzona'):F.load_project(path)
    path = tmp_path/'r.obmiar';F.save_project(path,snap)
    def unknown(data):
        raw = json.loads(data[F.SNAPSHOT_PATH]);raw['kind'] = 'os.system'
        data[F.SNAPSHOT_PATH] = json.dumps(raw).encode()
        manifest = json.loads(data['manifest.json'])
        manifest['snapshot'].update(sha256=sha256(data[F.SNAPSHOT_PATH]).hexdigest(),size_bytes=len(data[F.SNAPSHOT_PATH]))
        data['manifest.json'] = json.dumps(manifest).encode()
    rewrite(path,unknown)
    with pytest.raises(F.ProjectError,match='rekord'):F.load_project(path)


def test_explicit_paths_allow_new_location_without_altering_fingerprint(tmp_path):
    snap,xml,_ = with_sources(tmp_path)
    relocated = tmp_path/'renamed.xml'
    shutil.copyfile(xml,relocated);xml.unlink()
    path = tmp_path/'new/p.obmiar'
    F.save_project(path,snap,include_sources=True,file_paths={'xml':relocated},source_base_dir=tmp_path)
    doc = F.load_project(path)
    assert doc.sources[0].external_status == 'matching'
    assert doc.snapshot.inputs.files[0].relative_path == '../renamed.xml'
    assert doc.snapshot.inputs.files[0].sha256 == snap.inputs.files[0].sha256


def test_binary_fingerprints_can_be_disabled_for_completely_offline_view(tmp_path,monkeypatch):
    snap,_,_ = with_sources(tmp_path)
    path = tmp_path/'p.obmiar';F.save_project(path,snap)
    def forbidden(*args):raise AssertionError('external file read')
    monkeypatch.setattr(F,'_file_fingerprint',forbidden)
    doc = F.load_project(path,check_sources=False)
    assert doc.sources[0].external_status == 'not_checked'
    assert doc.snapshot.table.balance == 200


def test_newer_snapshot_inside_known_container_is_not_overwritten(tmp_path):
    snap = result(tmp_path);path = tmp_path/'p.obmiar';F.save_project(path,snap)
    rewrite(path,lambda data:alter_snapshot(data,lambda d:d.update(schema_version=3)))
    raw = path.read_bytes()
    with pytest.raises(F.UnsupportedProjectVersion):F.load_project(path)
    with pytest.raises(F.UnsupportedProjectVersion):F.save_project(path,snap,overwrite=True)
    assert path.read_bytes() == raw


def test_interrupted_write_cleans_temporary_file_and_preserves_old_project(tmp_path,monkeypatch):
    snap = result(tmp_path);path = tmp_path/'p.obmiar';F.save_project(path,snap)
    raw = path.read_bytes()
    def interrupt(*args,**kwargs):raise KeyboardInterrupt()
    monkeypatch.setattr(F.ZipFile,'writestr',interrupt)
    with pytest.raises(KeyboardInterrupt):F.save_project(path,snap,overwrite=True)
    assert path.read_bytes() == raw and not list(tmp_path.glob('.obmiar-*'))


def test_full_precision_end_coordinates_areas_and_irregular_last_interval(tmp_path):
    end, height = 112.0830532, 1.2345678901234567
    a = axis(tmp_path,length=end)
    m,r = boxes([(-1,114,-2,3)],lambda n:height),boxes([(-1,114,-2,3)])
    snap = snapshot_from_run(run_earthworks(a,m,r,0,end,20))
    path = tmp_path/'precision.obmiar';F.save_project(path,snap)
    loaded = F.load_project(path).snapshot
    assert loaded.sections[-1].station.hex() == end.hex()
    assert loaded.sections[-1].station_text == '112.0830532'
    assert SnapshotPresentation(loaded).table_values(6)[0] == '0+112.08'
    assert loaded.table.rows[-1].interval.distance.hex() == (end-100).hex()
    assert loaded.table.total_fill_volume.hex() == snap.table.total_fill_volume.hex()
    assert loaded.table.total_fill_volume == pytest.approx(height*5*end,abs=1e-10)
    for saved,source in zip(loaded.sections,snap.sections,strict=True):
        assert saved.areas.fill_area.hex() == source.areas.fill_area.hex()
        assert saved.profile_spans_3d('measurement') == source.profile_spans_3d('measurement')


def test_unreadable_external_source_does_not_destroy_stored_result(tmp_path,monkeypatch):
    snap,_,_ = with_sources(tmp_path)
    path = tmp_path/'p.obmiar';F.save_project(path,snap,include_sources=True)
    def denied(*args):raise PermissionError('source is locked')
    monkeypatch.setattr(F,'_file_fingerprint',denied)
    loaded = F.load_project(path)
    assert loaded.sources[0].external_status == 'unreadable'
    assert loaded.sources[0].usable_copy == 'embedded'
    assert loaded.snapshot.table.total_fill_volume == 200
