"""Snapshot presentation without Mesh/XML; physical, independently known cases."""
from dataclasses import asdict, fields, is_dataclass, replace, FrozenInstanceError
import gc
import hashlib
import json
from pathlib import Path
import weakref

import pytest
from matplotlib.figure import Figure
from matplotlib.collections import PolyCollection
from shapely.geometry import Polygon

from obmiarownia.alignment import load_alignment
from obmiarownia.earthworks_process import run_earthworks
from obmiarownia.model import Mesh
from obmiarownia.cross_section_view import draw_section
from obmiarownia.cross_section_ui import table_values
from obmiarownia.earthworks_snapshot import (
    snapshot_from_run, SnapshotPresentation, SnapshotError, BoundaryProvenance,
    SnapshotContext, FileReference, SourceSelection, AttachmentReference,
)
from obmiarownia.landxml import SurfaceInfo
from reference_categories import stage2_categories


DATA = Path(__file__).parent/'data/cross_sections'


def axis(tmp_path, length=10):
    path = tmp_path/'axis.xml'
    path.write_text('<LandXML><Units><Metric linearUnit="meter"/></Units><Alignments>'
        f'<Alignment name="test" staStart="0" length="{length}"><CoordGeom>'
        f'<Line length="{length}"><Start>0 0</Start><End>0 {length}</End></Line>'
        '</CoordGeom></Alignment></Alignments></LandXML>', encoding='utf-8')
    return load_alignment(path)


def boxes(items, height=lambda n:0):
    points, faces = [], []
    for e0, e1, n0, n1 in items:
        i = len(points)
        points.extend((e,n,height(n)) for e,n in ((e0,n0),(e1,n0),(e1,n1),(e0,n1)))
        faces.extend(((i,i+1,i+2),(i,i+2,i+3)))
    return Mesh('analytic', points, faces, unit='meter')


def no_calculations_or_sources(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('Mesh/XML/calculation used by snapshot adapter or presentation')
    from obmiarownia import alignment, landxml, earthworks_process, terrain_profile
    from obmiarownia import earthworks_table, profile_comparison
    monkeypatch.setattr(Mesh, '__post_init__', forbidden)
    for module, name in ((alignment,'load_alignment'), (landxml,'load'), (landxml,'metadata'),
                         (landxml,'events'), (earthworks_process,'run_earthworks'),
                         (terrain_profile,'intersect_tin'), (earthworks_table,'build_earthworks_table'),
                         (profile_comparison,'compare_profiles')):
        monkeypatch.setattr(module, name, forbidden)


def walk(value):
    yield value
    if is_dataclass(value):
        assert value.__dataclass_params__.frozen
        for field in fields(value):
            yield from walk(getattr(value, field.name))
    elif type(value) is tuple:
        for child in value:
            yield from walk(child)
    else:
        assert value is None or type(value) in (str,int,float,bool)


def test_detached_geometry_table_diagnostics_no_mesh_no_xml(tmp_path, monkeypatch):
    def create():
        m = boxes([(-1,11,-3,5)], lambda n:4+n)
        m.notes.append('Oryginalna informacja źródłowa; bez skracania.')
        r = boxes([(-1,11,-10,10)])
        run = run_earthworks(axis(tmp_path), m, r, 0, 10, 5)
        before = asdict(run.sections[1].comparison)
        expected_row = table_values(run, 1)
        refs = weakref.ref(m), weakref.ref(r), weakref.ref(run)
        no_calculations_or_sources(monkeypatch)
        # XML is gone before adaptation, not merely before presentation.
        (tmp_path/'axis.xml').unlink()
        snapshot = snapshot_from_run(run)
        m.notes.append('Zmiana po wykonaniu snapshotu nie może do niego przeniknąć.')
        return snapshot, before, expected_row, refs
    snap, expected, expected_row, refs = create()
    gc.collect()
    assert all(ref() is None for ref in refs)
    assert all(not isinstance(v, Mesh) for v in walk(snap))
    view = SnapshotPresentation(snap)
    s = view.section(1)
    assert asdict(s.comparison) == expected
    assert view.table_values(1) == expected_row
    assert s.frame.center_en == (5,0) and s.frame.normal_en == (0,-1)
    assert s.areas.cut_area == 0 and s.areas.fill_area == 40
    assert view.table.total_fill_volume == 400 and view.table.balance == 400
    assert view.table.rows[0].interval is None
    assert view.table.rows[1].interval.distance == 5
    profile_points = [(p.t,p.h) for f in s.measurement_profile.fragments for p in f.points]
    assert profile_points[0] == (-5,9) and profile_points[-1] == (3,1)
    assert s.profile_spans_3d('measurement')[0][1] == (5,5,9)
    assert Polygon(s.comparison.regions[0].vertices).area == 40
    assert snap.measurement.notes == ('Oryginalna informacja źródłowa; bez skracania.',)
    details = view.details(1)
    assert details.incoming_interval == view.table.rows[1].interval
    assert details.outgoing_interval == view.table.rows[2].interval
    assert details.section.diagnostics == s.diagnostics
    # Existing view can consume the saved section without a fake run or GUI.
    fig = Figure(); ax = fig.add_subplot()
    draw_section(ax, s)
    polygon_collection, = [c for c in ax.collections if isinstance(c, PolyCollection)]
    assert Polygon(polygon_collection.get_paths()[0].vertices).area == 40
    assert ax.get_xlabel() == 'Domiar [m]' and not ax.xaxis_inverted()
    with pytest.raises(FrozenInstanceError):
        s.status = 'other'


@pytest.mark.parametrize('swap', [False, True])
def test_crossing_profiles_both_categories_balance_and_geometry(tmp_path, swap):
    m = boxes([(-1,11,-3,2)], lambda n:-n)
    r = boxes([(-1,11,-3,2)])
    if swap: m,r = r,m
    snap = snapshot_from_run(run_earthworks(axis(tmp_path),m,r,5,6,1))
    s = snap.sections[0]
    expected_cut, expected_fill = (4.5,2) if swap else (2,4.5)
    assert s.areas.cut_area == expected_cut and s.areas.fill_area == expected_fill
    assert snap.table.total_cut_volume == expected_cut
    assert snap.table.total_fill_volume == expected_fill
    assert snap.table.balance == expected_fill-expected_cut
    for kind, area in [('cut',expected_cut), ('fill',expected_fill)]:
        region, = [r for r in s.comparison.regions if r.kind == kind]
        assert region.vertices[0] == region.vertices[-1]
        assert Polygon(region.vertices).area == area
    assert s.comparison.intersection_points == ((0,0),)


@pytest.mark.parametrize('missing', [False, True])
def test_valid_zero_is_distinct_from_missing_measurement(tmp_path, missing):
    m = boxes([(20,21,0,1)] if missing else [(-1,11,0,1)])
    r = boxes([(-1,11,0,1)])
    snap = snapshot_from_run(run_earthworks(axis(tmp_path),m,r,2,8,3))
    assert snap.complete and snap.table.balance == 0
    assert snap.table.total_cut_volume == snap.table.total_fill_volume == 0
    for s in snap.sections:
        assert s.areas.cut_area == s.areas.fill_area == 0
        assert s.areas.measurement_missing is missing
        assert s.status == ('measurement_missing' if missing else 'valid')
        assert any(n.code == 'missing_measurement' for n in s.diagnostics) is missing
    for row in snap.table.rows[1:]:
        assert any(d.diagnostic.code == 'missing_measurement' for d in row.interval.diagnostics) is missing
        if missing:
            assert {d.section_index for d in row.interval.diagnostics} == {
                snap.table.rows.index(row)-1, snap.table.rows.index(row)}


def test_incomplete_preserves_partial_geometry_all_issues_and_no_table(tmp_path, monkeypatch):
    run = run_earthworks(axis(tmp_path),boxes([(-1,11,0,10)],lambda n:2),
                         boxes([(20,21,0,10)]),2,8,3)
    expected = run.issues, run.diagnostics, run.layout.notices
    no_calculations_or_sources(monkeypatch)
    snap = snapshot_from_run(run)
    view = SnapshotPresentation(snap)
    assert not snap.complete and view.table is None
    assert (snap.issues,snap.diagnostics,snap.layout.notices) == expected
    assert all(s.status == 'incomplete' and s.areas is None for s in snap.sections)
    assert view.section(1).measurement_profile.fragments
    assert view.section(1).comparison.uncompared_ranges
    assert view.details(1).incoming_interval is view.details(1).outgoing_interval is None
    assert view.table_values(1)[3:8] == ('—',)*5
    assert 'Niepełny' in view.table_values(1)[-2]


def test_disjoint_fragments_gap_and_both_interval_alerts(tmp_path):
    run = run_earthworks(axis(tmp_path),boxes([(-1,11,-3,-1),(-1,11,1,3)],lambda n:3),
                         boxes([(-1,11,-3,3)]),2,8,3)
    snap = snapshot_from_run(run)
    s = snap.sections[1]
    assert s.status == 'measurement_disconnected' and s.areas.fill_area == 12
    assert s.comparison.measurement_ranges == ((-3,-1),(1,3))
    assert len(s.measurement_profile.fragments) == 2
    assert any(g.kind == 'disconnected' for g in s.measurement_profile.gaps)
    assert not any(span.origin == 'gap_bridge' for span in s.comparison.measurement_spans)
    assert len(s.comparison.regions) == 2 and snap.table.total_fill_volume == 72
    assert all(any(d.section_index == 1 and 'disconnected_measurement' in d.diagnostic.code
                   for d in interval.diagnostics) for interval in
               (SnapshotPresentation(snap).details(1).incoming_interval,
                SnapshotPresentation(snap).details(1).outgoing_interval))


def test_internal_hole_keeps_raw_profiles_bridge_and_supports(tmp_path):
    golden = stage2_categories(json.loads((DATA/'reference-values.json').read_bytes()))
    case = golden['proposed_small_fixtures']['internal_hole']
    m = Mesh('ring',case['measurement_outer_E_N_H']+case['measurement_inner_E_N_H'],
             case['faces_0based'],unit='meter')
    run = run_earthworks(axis(tmp_path),m,boxes([(-1,11,0,10)]),5,6,1)
    snap = snapshot_from_run(run)
    s = snap.sections[0]
    assert s.areas.fill_area == 60 and s.areas.cut_area == 0
    assert s.measurement_profile.gaps[0].kind == 'internal_hole'
    assert all(span.origin == 'tin' for f in s.measurement_profile.fragments for span in f.spans)
    bridge, = [span for span in s.comparison.measurement_spans if span.origin == 'gap_bridge']
    assert (bridge.start.t,bridge.start.h,bridge.end.t,bridge.end.h) == (-6,8,-4,4)
    assert any(t.action == 'bridged' for t in s.comparison.gap_treatments)
    assert s.comparison.regions == run.sections[0].comparison.regions
    assert s.profile_spans_3d('measurement') == run.sections[0].profile_spans_3d('measurement')


def test_extrapolation_geometry_slope_anchors_and_classification(tmp_path):
    run = run_earthworks(axis(tmp_path),boxes([(-1,11,0,10)],lambda n:10),
                         boxes([(-1,11,2,8)],lambda n:3+n),5,6,1)
    snap = snapshot_from_run(run)
    c = snap.sections[0].comparison
    assert c.cut_area == 4.5 and c.fill_area == 24.5
    assert snap.table.balance == 20
    left,right = c.reference_extensions
    assert left.side == 'left' and right.side == 'right'
    assert left.slope == right.slope == -1
    assert (left.span.start.t,left.span.start.h,right.span.end.t,right.span.end.h) == (-10,13,0,3)
    assert left.source_span.origin == right.source_span.origin == 'tin'
    assert c.reference_extensions == run.sections[0].comparison.reference_extensions
    assert any(n.code.startswith('reference:extrapolated_') for n in c.diagnostics)


def test_replacement_nominal_actual_candidates_and_exact_volume_stations(tmp_path):
    from test_profile_sampling import strip, combine
    m = combine(*(strip([s-.02,s+.02],[2.12,1.88]) for s in (5,6)))
    run = run_earthworks(axis(tmp_path),m,boxes([(-1,11,-10,10)]),5,6,1)
    snap = snapshot_from_run(run)
    assert [s.station for s in snap.sections] == [5,6]
    assert [s.geometry_frame.station for s in snap.sections] == [4.99,5.99]
    assert snap.table.rows[1].interval.distance == 1
    assert snap.table.total_fill_volume == pytest.approx(4.12,abs=1e-12)
    for saved, original in zip(snap.sections,run.sections,strict=True):
        assert saved.sampling == original.sampling and saved.sampling is not original.sampling
        assert saved.sampling.reason == 'boundary_width'
        assert saved.sampling.width_gain == original.sampling.width_gain
        assert all(start[0] == end[0] == saved.geometry_frame.station
                   for _,start,end,_ in saved.profile_spans_3d('measurement'))
        assert saved.measurement_profile.frame is saved.reference_profile.frame is saved.geometry_frame
    assert any(d.diagnostic.code == 'profile_replaced' for d in snap.table.rows[1].interval.diagnostics)


def test_unrecoverable_point_contact_is_retained(tmp_path):
    contact = Mesh('contact',[(10,0,3),(11,-1,3),(11,1,3)],[(0,1,2)],unit='meter')
    snap = snapshot_from_run(run_earthworks(axis(tmp_path),contact,boxes([(-1,11,-10,10)]),9,10,1))
    s = snap.sections[-1]
    assert s.status == 'measurement_missing' and s.sampling.reason == 'not_found'
    point, = s.measurement_profile.isolated_points
    assert (point.t,point.h) == (0,3)
    assert set(s.sampling.skipped_offsets) == {i/1000 for i in range(1,11)}
    assert s.areas.cut_area == s.areas.fill_area == 0


def test_profile_error_has_original_message_and_no_fabricated_geometry(tmp_path):
    m = boxes([(-1,11,0,10),(-1,11,0,10)],lambda n:3)
    run = run_earthworks(axis(tmp_path),m,boxes([(-1,11,0,10)]),5,6,1)
    snap = snapshot_from_run(run)
    assert not snap.complete and snap.issues == run.issues
    assert snap.sections[0].measurement_profile is None
    assert snap.sections[0].status == 'error' and snap.sections[0].issues


def test_exact_context_selectors_same_source_multiple_roles_and_independent_attachments(tmp_path):
    end = 8.0830532
    run = run_earthworks(axis(tmp_path),boxes([(-1,11,0,1)],lambda n:2),
                         boxes([(-1,11,0,1)]),1.125,end,2.1)
    # Fingerprints are supplied facts, not read from the filesystem by adapter.
    source = FileReference('xml','both.xml','data/both.xml','a'*64,123)
    cad = FileReference('cad','both.dxf',None,'b'*64,456)
    context = SnapshotContext(BoundaryProvenance(1.125,'user',0,'1,125','1,13'),
        BoundaryProvenance(end,'api',10), (source,cad), (
            SourceSelection('axis','xml',0,'test'),
            SourceSelection('measurement','xml',4,'analytic',SurfaceInfo(4,'analytic',4,2)),
            SourceSelection('reference','xml',7,'analytic',SurfaceInfo(7,'analytic',4,2))), (
            AttachmentReference('xml','source_landxml'),AttachmentReference('cad','cad_edited')))
    snap = snapshot_from_run(run,context=context)
    assert snap.inputs == context
    assert snap.provenance_limitations == ()
    assert snap.settings.end == snap.sections[-1].station == end
    assert snap.sections[-1].station_text == '8.0830532'
    assert snap.inputs.start.value == 1.125 and snap.inputs.start.displayed_text == '1,13'
    assert [s.element_index for s in snap.inputs.selections] == [0,4,7]
    assert [a.role for a in snap.inputs.attachments] == ['source_landxml','cad_edited']
    assert snap.sections[0].binding.geometry_origin == snap.sections[0].binding.areas_origin == 'engine'
    assert len({s.section_id for s in snap.sections}) == len(snap.sections)
    assert snapshot_from_run(run).sections[0].section_id != snap.sections[0].section_id
    # All numeric leaves are JSON-compatible; no codec/file format claimed yet.
    assert json.dumps(asdict(snap),allow_nan=False)


def test_missing_context_does_not_infer_axis_origin_or_surface_index(tmp_path):
    snap = snapshot_from_run(run_earthworks(axis(tmp_path),boxes([(-1,11,0,1)]),
                                          boxes([(-1,11,0,1)]),0,10,5))
    assert snap.inputs.start.origin == snap.inputs.end.origin == 'unknown'
    assert snap.inputs.selections[0].element_index == 0
    assert snap.inputs.selections[1].element_index is None
    assert len(snap.provenance_limitations) == 3


@pytest.mark.parametrize('which',['boundary','axis_origin','hash','file_id','role','selector','attachment','nan'])
def test_invalid_context_fails_explicitly(tmp_path,which):
    run = run_earthworks(axis(tmp_path),boxes([(-1,11,0,1)]),boxes([(-1,11,0,1)]),2,8,3)
    context = SnapshotContext(BoundaryProvenance(2,'api',0),BoundaryProvenance(8,'api',10))
    if which == 'boundary': context = replace(context,start=BoundaryProvenance(3,'api'))
    if which == 'axis_origin': context = replace(context,start=BoundaryProvenance(2,'axis'))
    if which == 'hash': context = replace(context,files=(FileReference('xml','f.xml',sha256='bad'),))
    if which == 'file_id': context = replace(context,files=(FileReference('x','a'),FileReference('x','b')))
    if which == 'role': context = replace(context,selections=(SourceSelection('unknown',None,0,'test'),))
    if which == 'selector': context = replace(context,selections=(SourceSelection('axis',None,1,'test'),))
    if which == 'attachment': context = replace(context,attachments=(AttachmentReference('absent','cad_edited'),))
    if which == 'nan': context = replace(context,start=BoundaryProvenance(2,'api',entered_text=float('nan')))
    with pytest.raises(SnapshotError): snapshot_from_run(run,context=context)


@pytest.mark.parametrize('index',[-1,True,100,'0'])
def test_invalid_presentation_index(tmp_path,index):
    snap = snapshot_from_run(run_earthworks(axis(tmp_path),boxes([(-1,11,0,1)]),boxes([(-1,11,0,1)]),2,8,3))
    with pytest.raises(SnapshotError): SnapshotPresentation(snap).details(index)


@pytest.mark.parametrize('case,model,width',[
    ('synt1_flat','synt1_102.xml',20),('synt1_A','synt1_modelA.xml',200),('synt1_V','synt1_modelV.xml',200),
])
def test_portable_synt1_independent_golden_table_and_shapes(tmp_path,case,model,width):
    from test_earthworks_process import axis_file,source_model
    raw = (DATA/'reference-values.json').read_bytes()
    assert hashlib.sha256(raw).hexdigest() == '4abf51d907b24ce7cb0acf03777cd422c59d308c38efa31ea11c12340693c455'
    golden = stage2_categories(json.loads(raw))
    run = run_earthworks(load_alignment(axis_file('synt1')),source_model(model),source_model('synt1_odniesienie.xml'),
                         0,750,250,mode='from_start',t_range=(-width,width))
    snap = snapshot_from_run(run)
    total = golden['volumes'][case]['total']
    assert snap.table.total_cut_volume == pytest.approx(float(total['cut']),abs=.01,rel=0)
    assert snap.table.total_fill_volume == pytest.approx(float(total['fill']),abs=.01,rel=0)
    assert snap.axis.info.profiles == run.axis.info.profiles
    assert snap.axis.info.profiles  # populated catalogue, not an empty check
    for s in snap.sections:
        expected = golden['sections'][f'{case}_{int(s.station)}']['areas']
        for kind in ('cut','fill'):
            area = sum(Polygon(r.vertices).area for r in s.comparison.regions if r.kind == kind)
            assert area == pytest.approx(float(expected[kind]),abs=1e-4,rel=0)


def test_synt2_bisector_reasons_and_saved_golden_volume():
    from test_earthworks_process import axis_file,source_model
    golden = stage2_categories(json.loads((DATA/'reference-values.json').read_bytes()))
    run = run_earthworks(load_alignment(axis_file('synt2')),source_model('synt2_A.xml'),
        source_model('synt2_B.xml'),50,150,100,mode='from_start',include_vertices=True,t_range=(-20,20))
    snap = snapshot_from_run(run)
    assert [s.station for s in snap.sections] == [50,100.318563,150]
    assert snap.table.total_cut_volume == pytest.approx(
        float(golden['volumes']['synt2_fixed_with_bend']['total']['cut']),abs=.01,rel=0)
    assert snap.table.balance == -snap.table.total_cut_volume
    bend = snap.sections[1]
    assert bend.frame.normal_en == run.sections[1].frame.normal_en
    assert {'segment_start','segment_end'} <= {r.kind for r in bend.frame.reasons}
    assert asdict(bend.comparison) == asdict(run.sections[1].comparison)


@pytest.mark.parametrize('name', ['enter-ccw.xml','exit-cw.xml'])
def test_clothoid_source_parameters_and_infinite_radius_are_representable(name):
    a = load_alignment(DATA/'clothoids'/name)
    m = boxes([(-1000,1000,-1000,1000)],lambda n:2)
    run = run_earthworks(a,m,boxes([(-1000,1000,-1000,1000)]),a.info.station_start,a.station_end,50)
    snap = snapshot_from_run(run)
    from math import isinf
    for saved, original in zip(snap.axis.segments,a.segments,strict=True):
        assert saved.kind == 'clothoid'
        for field in ('start','end','pi','rotation','length','attributes','elements'):
            assert getattr(saved,field) == getattr(original,field)
        for field in ('radius_start','radius_end'):
            expected = getattr(original,field)
            assert getattr(saved,field) == (None if isinf(expected) else expected)
    assert json.dumps(asdict(snap),allow_nan=False)
    assert all(not isinstance(v,Mesh) for v in walk(snap))


def test_arc_metadata_source_profiles_and_center_without_xml():
    a = load_alignment(DATA/'arcs/real1-first-arc.xml')
    # Large finite source plane covers the real-coordinate arc; no local data.
    e,n = a.segments[0].start.e,a.segments[0].start.n
    m = boxes([(e-10000,e+10000,n-10000,n+10000)],lambda n:2)
    r = boxes([(e-10000,e+10000,n-10000,n+10000)])
    run = run_earthworks(a,m,r,a.info.station_start,a.station_end,1000,t_range=(-10,10))
    snap = snapshot_from_run(run)
    segment = snap.axis.segments[0]
    assert segment.kind == 'arc' and segment.center == a.segments[0].center
    assert segment.pi == a.segments[0].pi and segment.radius == a.segments[0].radius
    assert snap.axis.info.profiles == a.info.profiles
    assert snap.axis.info.attributes == a.info.attributes
    assert snap.axis.notices == a.notices
    assert snap.sections[0].areas.fill_area == pytest.approx(40,abs=1e-8)


def test_original_diagnostics_keep_duplicates_text_and_numeric_details(tmp_path):
    from obmiarownia.earthworks_table import SectionDiagnostic
    from obmiarownia.terrain_profile import ProfileNotice
    run = run_earthworks(axis(tmp_path),boxes([(-1,11,0,1)]),boxes([(-1,11,0,1)]),2,8,3)
    s = run.sections[0]
    message = 'Oryginalny pikietaż; pełne szczegóły.\nDrugi wiersz — bez zamiany terminów.'
    diagnostic = SectionDiagnostic('exact_message',message)
    notice = ProfileNotice('height_agreement',message,(0,1),1.23456789012345e-9)
    p = replace(s.measurement_profile,notices=(*s.measurement_profile.notices,notice))
    run = replace(run,sections=(replace(s,measurement_profile=p,
        diagnostics=(*s.diagnostics,diagnostic,diagnostic)),*run.sections[1:]))
    saved = snapshot_from_run(run).sections[0]
    assert saved.diagnostics[-2:] == (diagnostic,diagnostic)
    assert saved.measurement_profile.notices[-1] == notice
    assert saved.measurement_profile.notices[-1].delta_m.hex() == notice.delta_m.hex()


@pytest.mark.parametrize('bad',[float('nan'),float('inf'),float('-inf')])
def test_nonfinite_top_level_result_is_not_silently_recorded(tmp_path,bad):
    run = run_earthworks(axis(tmp_path),boxes([(-1,11,0,1)]),boxes([(-1,11,0,1)]),2,8,3)
    with pytest.raises(SnapshotError,match='skończonych'):
        snapshot_from_run(replace(run,elapsed_seconds=bad))
    with pytest.raises(SnapshotError,match='skończonych'):
        snapshot_from_run(replace(run,table=replace(run.table,total_fill_volume=bad)))
