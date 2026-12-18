"""Actual ARF projected data plane, with verified-computation reuse."""
from .projected_candidate import ProjectedDataPlane
from .projected_source import ProjectedSQLSource
from .verified_reuse import ReuseLedger

class ReuseDataPlane(ProjectedDataPlane):
    def __init__(self,store,token,scope_prefix,key_path):
        super().__init__(store,token,scope_prefix,key_path,ledger_cls=ReuseLedger)

    def process(self,request):
        try:
            return super().process(request)
        finally:
            self.ledger.clear_snapshot()

class EqualReuseSource(ProjectedSQLSource):
    """Conventional fused direct source gets exactly the same reuse primitives."""
    def __init__(self,path,token,prefix,key_path):
        super().__init__(path,token,prefix,key_path,fused=True,ledger_cls=ReuseLedger)

    def process(self,request):
        try:
            return super().process(request)
        finally:
            self.ledger.clear_snapshot()
