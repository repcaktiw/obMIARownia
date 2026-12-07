"""Project state and GUI continuations without a desktop or local _DATA."""
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from obmiarownia.project_session import (
    ProjectSession, SaveOptions, prepare_project, calculate_project, save_session, source_description,
)
from obmiarownia.project_gui import ProjectPanelMixin
from obmiarownia.project_file import load_project, save_project, ProjectError
from obmiarownia.cross_section_ui import SectionRequest
from test_project_file import with_sources, result


def test_capture_hashes_selectors_and_boundary_origin_at_read_time(tmp_path):
    _,xml,_ = with_sources(tmp_path)
    request = SectionRequest(str(xml),0,str(xml),0,str(xml),1,step='5')
    prepared,context,paths = prepare_project(request)
    run,snapshot = calculate_project(prepared,context)
    assert len(context.files) == 1 and len(paths) == 1
    assert [s.element_index for s in context.selections] == [0,0,1]
    assert context.start.origin == context.end.origin == 'axis'
    assert snapshot.table.balance == run.table.balance == 200
    assert context.files[0].sha256
    request = replace(request,start='1.125',end='8.0830532')
    prepared,context,_ = prepare_project(request)
    assert context.start.origin == context.end.origin == 'user'
    assert context.end.value == 8.0830532


def test_source_change_during_preparation_fails_explicitly(tmp_path,monkeypatch):
    from obmiarownia import project_session as module
    _,xml,_ = with_sources(tmp_path)
    original = module.fingerprint
    count = 0
    def changed(path):
        nonlocal count
        count += 1
        return original(path) if count == 1 else ('0'*64,1)
    monkeypatch.setattr(module,'fingerprint',changed)
    with pytest.raises(ProjectError,match='zmienił'):
        prepare_project(SectionRequest(str(xml),0,str(xml),0,str(xml),1))


def test_late_open_save_and_calculation_never_replace_current_project(tmp_path):
    snapshot = result(tmp_path)
    path = tmp_path/'p.obmiar';save_project(path,snapshot)
    doc = load_project(path)
    state = ProjectSession();token = state.token
    state.changed()
    assert not state.opened(doc,token)
    assert not state.saved(doc,SaveOptions(),token)
    assert not state.calculated(snapshot,{},token)
    assert state.snapshot is None and state.dirty
    token = state.token;state.new()
    assert not state.opened(doc,token)
    assert state.opened(doc,state.token)
    assert not state.dirty and state.path == path
    state.changed()
    assert state.draft and not state.can_save and '*' in state.label()


@pytest.mark.parametrize('sources,cad',[(True,True),(True,False),(False,True)])
def test_save_and_save_as_preserve_groups_and_archival_bytes(tmp_path,sources,cad):
    snapshot,xml,dxf = with_sources(tmp_path)
    path = tmp_path/'p.obmiar'
    save_project(path,snapshot,include_sources=sources,include_cad=cad)
    doc = load_project(path)
    state = ProjectSession();state.opened(doc,state.token)
    assert state.options == SaveOptions(sources,cad)
    # External versions have changed: preserving project attachments must keep
    # the original verified archived bytes, not ingest those edits implicitly.
    xml.write_bytes(b'changed XML');dxf.write_bytes(b'changed CAD')
    for target in (path,tmp_path/'new/save_as.obmiar'):
        saved = save_session(target,state.snapshot,state.loaded,state.paths,state.options,overwrite=target.exists())
        assert state.saved(saved,state.options,state.token)
        assert {a.file_id for a in saved.attachments} == {a.file_id for a in doc.attachments}
        for attachment in doc.attachments:
            assert saved.read_attachment(attachment.file_id) == doc.read_attachment(attachment.file_id)
        doc = saved
    assert not state.dirty


def test_new_cad_is_archived_without_import_or_geometry_change(tmp_path):
    snapshot,xml,cad = with_sources(tmp_path)
    extra = tmp_path/'new.dxf';extra.write_bytes(b'opaque CAD attachment')
    saved = save_session(tmp_path/'p.obmiar',snapshot,None,{'xml':str(xml),'cad':str(cad)},
        SaveOptions(True,True,(str(extra),)),overwrite=False)
    assert saved.snapshot.sections == snapshot.sections and saved.snapshot.table == snapshot.table
    assert len(saved.attachments) == 3
    assert any(saved.read_attachment(a.file_id) == b'opaque CAD attachment' for a in saved.attachments)


def test_source_descriptions_and_embedded_only_limitation(tmp_path):
    snapshot,xml,_ = with_sources(tmp_path)
    path = tmp_path/'p.obmiar';save_project(path,snapshot,include_sources=True)
    xml.unlink()
    doc = load_project(path)
    text = source_description(doc)
    assert 'brakujące' in text and 'zgodna kopia w projekcie' in text
    assert 'nie jest jeszcze podłączone' in text
    assert doc.snapshot.table.balance == 200


class Label:
    def configure(self,**kw):self.value = kw


class AppJobs:
    busy = False
    def __init__(self):self.status = Label();self.jobs = []
    def start_job(self,text,function,done,on_error):self.jobs.append((function,done,on_error))
    def finish(self):
        function,done,error = self.jobs.pop(0)
        try:value = function()
        except Exception as exc:error(exc)
        else:done(value)
    def after_idle(self,action):action()


class Panel(ProjectPanelMixin):
    def __init__(self):
        self.project = ProjectSession();self.app = AppJobs()
        self.ui_state = SimpleNamespace(run=None)
        self.installed = None;self.error = None
    def install_project(self,document):self.installed = document
    def project_error(self,error,token):
        if token == self.project.token:self.error = error
    def project_caption(self):pass
    def update_details(self):pass
    def capture_project_ui(self):
        from copy import copy
        return copy(self.project),self.installed
    def restore_project_ui(self,previous):self.project,self.installed = previous


@pytest.mark.parametrize('answer',[None,False,True])
def test_unsaved_guard_cancel_discard_or_save_continuation(tmp_path,monkeypatch,answer):
    from obmiarownia import project_gui
    p = Panel();p.project.snapshot = result(tmp_path);p.project.dirty = True
    calls = []
    monkeypatch.setattr(project_gui.messagebox,'askyesnocancel',lambda *a,**k:answer)
    monkeypatch.setattr(p,'save_project',lambda **kw:calls.append('save') or kw['after_saved']())
    p.guard_project(lambda:calls.append('continue'))
    assert calls == ([] if answer is None else ['continue'] if answer is False else ['save','continue'])


def test_failed_or_cancelled_open_keeps_dirty_old_session(tmp_path,monkeypatch):
    from obmiarownia import project_gui
    p = Panel();p.project.snapshot = result(tmp_path);p.project.dirty = True
    previous = p.project.snapshot
    monkeypatch.setattr(project_gui.messagebox,'askyesnocancel',lambda *a,**kw:False)
    p.open_project(tmp_path/'missing.obmiar');p.app.finish()
    assert p.error and p.project.snapshot is previous and p.project.dirty and p.installed is None
    monkeypatch.setattr(project_gui.filedialog,'askopenfilename',lambda **kw:'')
    p.open_project()
    assert not p.app.jobs and p.project.snapshot is previous


def test_late_open_callback_is_ignored(tmp_path):
    p = Panel();path = tmp_path/'p.obmiar';save_project(path,result(tmp_path))
    p.open_project(path)
    p.project.new()
    p.app.finish()
    assert p.installed is None and p.project.snapshot is None


def test_save_failure_cancel_and_stale_completion_do_not_mark_saved(tmp_path,monkeypatch):
    from obmiarownia import project_gui
    p = Panel();p.project.snapshot = result(tmp_path);p.project.dirty = True
    called = []
    monkeypatch.setattr(project_gui.filedialog,'asksaveasfilename',lambda **kw:'')
    p.save_project(after_saved=lambda:called.append(1))
    assert not p.app.jobs and p.project.dirty
    original = project_gui.save_session
    def failed(*args,**kw):raise OSError('disk error')
    monkeypatch.setattr(project_gui,'save_session',failed)
    p.save_project(path=tmp_path/'a.obmiar',options=SaveOptions(),after_saved=lambda:called.append(1))
    p.app.finish()
    assert p.project.dirty and p.project.path is None and p.error and not called
    monkeypatch.setattr(project_gui,'save_session',original)
    p.save_project(path=tmp_path/'a.obmiar',options=SaveOptions())
    p.project.changed();p.app.finish()
    assert p.project.dirty and p.project.path is None


def test_attachment_group_removal_requires_confirmation(tmp_path,monkeypatch):
    from obmiarownia import project_gui
    snapshot,_,_ = with_sources(tmp_path)
    path = tmp_path/'p.obmiar';save_project(path,snapshot,include_sources=True,include_cad=True)
    p = Panel();p.project.opened(load_project(path),p.project.token)
    monkeypatch.setattr(project_gui.messagebox,'askyesno',lambda *a,**kw:False)
    p.save_project(path=tmp_path/'other.obmiar',options=SaveOptions(False,False))
    assert not p.app.jobs and p.project.options == SaveOptions(True,True)


def test_draft_cannot_be_saved_as_if_it_were_calculated(tmp_path,monkeypatch):
    from obmiarownia import project_gui
    p = Panel();p.project.snapshot = result(tmp_path);p.project.changed()
    notices = []
    monkeypatch.setattr(project_gui.messagebox,'showinfo',lambda *a,**kw:notices.append(a))
    p.save_project(path=tmp_path/'p.obmiar',options=SaveOptions())
    assert notices and not p.app.jobs and p.project.dirty


def test_unsaved_continuation_waits_for_real_successful_save(tmp_path,monkeypatch):
    from obmiarownia import project_gui
    p = Panel();p.project.snapshot = result(tmp_path);p.project.dirty = True
    path = tmp_path/'saved.obmiar';continued = []
    monkeypatch.setattr(project_gui.messagebox,'askyesnocancel',lambda *a,**kw:True)
    monkeypatch.setattr(project_gui.filedialog,'asksaveasfilename',lambda **kw:str(path))
    monkeypatch.setattr(p,'project_options',lambda accepted:accepted(SaveOptions()))
    p.guard_project(lambda:continued.append(True))
    assert not continued and p.project.dirty
    p.app.finish()
    assert continued == [True] and not p.project.dirty and p.project.path == path


def test_cancelled_attachment_dialog_does_not_continue_destructive_action(tmp_path,monkeypatch):
    from obmiarownia import project_gui
    p = Panel();p.project.snapshot = result(tmp_path);p.project.dirty = True
    continued = []
    monkeypatch.setattr(project_gui.messagebox,'askyesnocancel',lambda *a,**kw:True)
    monkeypatch.setattr(project_gui.filedialog,'asksaveasfilename',lambda **kw:str(tmp_path/'p.obmiar'))
    monkeypatch.setattr(p,'project_options',lambda accepted:None)
    p.guard_project(lambda:continued.append(True))
    assert not continued and not p.app.jobs and p.project.dirty


def test_presentation_error_rolls_back_project_commit(tmp_path,monkeypatch):
    p = Panel();old = result(tmp_path);p.project.snapshot = old
    path = tmp_path/'p.obmiar';save_project(path,result(tmp_path))
    def failed(*args):raise ValueError('plot unavailable')
    monkeypatch.setattr(p,'install_project',failed)
    p.open_project(path);p.app.finish()
    assert p.project.snapshot is old and p.project.loaded is None
    assert p.error and p.installed is None
