import os
from .core import Settings
try:
    from celery import Celery
    celery_app=Celery("codeatlas",broker=Settings.REDIS_URL,backend=Settings.REDIS_URL)
    celery_app.conf.task_serializer="json"; celery_app.conf.accept_content=["json"]
    @celery_app.task(bind=True)
    def clone_and_analyze_repository(self, repo_id, job_id, url, branch, token):
        from .main import _clone_and_analyze
        _clone_and_analyze(repo_id, job_id, url, branch, token)

    @celery_app.task(bind=True,max_retries=2)
    def analyze_repository(self, repo_id, job_id):
        from .services.analysis_service import run_analysis
        try: run_analysis(repo_id,job_id)
        except Exception as e: raise self.retry(exc=e,countdown=5)
except Exception:
    celery_app=None
