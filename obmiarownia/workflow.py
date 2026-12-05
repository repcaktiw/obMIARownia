"""State invalidation independent of Tk, covered by unit tests."""
from dataclasses import dataclass


@dataclass
class Workflow:
    revision: int = 0
    analysis_revision: int = -1
    analysis: object = None
    result: object = None

    def invalidate(self):
        self.revision += 1
        self.analysis_revision = -1
        self.analysis = None
        self.result = None

    def set_analysis(self, analysis, revision):
        if revision != self.revision:
            return False
        self.analysis = analysis
        self.analysis_revision = revision
        self.result = None
        return True

    @property
    def ready(self):
        return self.analysis is not None and self.analysis_revision == self.revision and self.analysis.can_calculate
