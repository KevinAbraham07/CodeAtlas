from sqlalchemy import Column, String, Text, Integer, Boolean, BigInteger, JSON, DateTime, ForeignKey, UniqueConstraint, Index
from sqlalchemy.orm import relationship
from .db import Base, VectorType, new_id
from .core import now

class User(Base):
    __tablename__="users"
    id=Column(String,primary_key=True,default=new_id); email=Column(String(320),unique=True,nullable=False,index=True)
    password_hash=Column(Text,nullable=True); created_at=Column(DateTime(timezone=True),default=now)
    repositories=relationship("Repository",back_populates="owner",cascade="all, delete-orphan")

class Repository(Base):
    __tablename__="repositories"
    id=Column(String,primary_key=True,default=new_id); user_id=Column(String,ForeignKey("users.id",ondelete="CASCADE"),nullable=False,index=True)
    name=Column(String(255),nullable=False); source_type=Column(String(20),nullable=False)  # github|zip
    source_url=Column(Text,nullable=True); branch=Column(String(255),nullable=True); commit_sha=Column(String(64),nullable=True)
    status=Column(String(20),default="pending",index=True); storage_path=Column(Text,nullable=True)
    llm_enabled=Column(Boolean,default=True,nullable=False)  # per-repo AI consent (profiles/chat/report/embeddings)
    llm_calls_total=Column(Integer,default=0,nullable=False); llm_tokens_total=Column(Integer,default=0,nullable=False)
    error=Column(Text,nullable=True); created_at=Column(DateTime(timezone=True),default=now)
    owner=relationship("User",back_populates="repositories")
    files=relationship("RepoFile",back_populates="repository",cascade="all, delete-orphan")
    jobs=relationship("AnalysisJob",back_populates="repository",cascade="all, delete-orphan")
    dependencies=relationship("Dependency",back_populates="repository",cascade="all, delete-orphan")

class AnalysisJob(Base):
    __tablename__="analysis_jobs"
    id=Column(String,primary_key=True,default=new_id); repository_id=Column(String,ForeignKey("repositories.id",ondelete="CASCADE"),nullable=False,index=True)
    status=Column(String(20),default="queued",index=True); stage=Column(String(100),default="queued"); progress=Column(Integer,default=0)
    error_details=Column(JSON,nullable=True); started_at=Column(DateTime(timezone=True),nullable=True); completed_at=Column(DateTime(timezone=True),nullable=True)
    created_at=Column(DateTime(timezone=True),default=now)
    repository=relationship("Repository",back_populates="jobs")

class RepoFile(Base):
    __tablename__="files"; __table_args__=(UniqueConstraint("repository_id","path",name="uq_repo_path"),)
    id=Column(String,primary_key=True,default=new_id); repository_id=Column(String,ForeignKey("repositories.id",ondelete="CASCADE"),nullable=False,index=True)
    path=Column(Text,nullable=False); language=Column(String(50),nullable=False); file_type=Column(String(50),default="source")
    size_bytes=Column(BigInteger,default=0); content_hash=Column(String(128),nullable=True)
    is_supported=Column(Boolean,default=False); analysis_status=Column(String(30),default="pending")
    symbols=Column(JSON,default=list); external_imports=Column(JSON,default=list); parse_error=Column(Text,nullable=True)
    repository=relationship("Repository",back_populates="files")
    profile=relationship("FileProfile",uselist=False,cascade="all, delete-orphan",back_populates="file")
    chunks=relationship("CodeChunk",cascade="all, delete-orphan",back_populates="file")

class FileProfile(Base):
    __tablename__="file_profiles"
    id=Column(String,primary_key=True,default=new_id); file_id=Column(String,ForeignKey("files.id",ondelete="CASCADE"),nullable=False,unique=True)
    purpose=Column(Text,nullable=True); contribution=Column(Text,nullable=True); responsibilities=Column(JSON,default=list)
    architectural_role=Column(String(100),nullable=True); evidence=Column(JSON,default=list); profile_version=Column(String(20),default="1.0")
    generation_method=Column(String(30),default="deterministic"); created_at=Column(DateTime(timezone=True),default=now)
    file=relationship("RepoFile",back_populates="profile")

class Dependency(Base):
    __tablename__="dependencies"
    __table_args__=(UniqueConstraint("repository_id","source_file_id","target_file_id","relationship_type",name="uq_edge"), Index("ix_dep_target","target_file_id"), Index("ix_dep_source","source_file_id"))
    id=Column(String,primary_key=True,default=new_id); repository_id=Column(String,ForeignKey("repositories.id",ondelete="CASCADE"),nullable=False,index=True)
    source_file_id=Column(String,ForeignKey("files.id",ondelete="CASCADE"),nullable=False)
    target_file_id=Column(String,ForeignKey("files.id",ondelete="CASCADE"),nullable=True)
    target_path=Column(Text,nullable=True); raw_specifier=Column(Text,nullable=True)
    relationship_type=Column(String(30),nullable=False)  # IMPORTS|REEXPORTS|DYNAMIC_IMPORT|REFERENCES
    resolution_status=Column(String(20),nullable=False)  # RESOLVED|UNRESOLVED|AMBIGUOUS|EXTERNAL|DYNAMIC
    source_line=Column(Integer,nullable=True)
    repository=relationship("Repository",back_populates="dependencies")

class CodeChunk(Base):
    __tablename__="code_chunks"
    id=Column(String,primary_key=True,default=new_id); file_id=Column(String,ForeignKey("files.id",ondelete="CASCADE"),nullable=False,index=True)
    content=Column(Text,nullable=False); start_line=Column(Integer,nullable=False); end_line=Column(Integer,nullable=False)
    embedding=Column(VectorType,nullable=True)
    file=relationship("RepoFile",back_populates="chunks")

class ChatSession(Base):
    __tablename__="chat_sessions"
    id=Column(String,primary_key=True,default=new_id); repository_id=Column(String,ForeignKey("repositories.id",ondelete="CASCADE"),nullable=False,index=True)
    user_id=Column(String,ForeignKey("users.id",ondelete="CASCADE"),nullable=False); created_at=Column(DateTime(timezone=True),default=now)
    messages=relationship("ChatMessage",cascade="all, delete-orphan",back_populates="session")

class ChatMessage(Base):
    __tablename__="chat_messages"
    id=Column(String,primary_key=True,default=new_id); session_id=Column(String,ForeignKey("chat_sessions.id",ondelete="CASCADE"),nullable=False,index=True)
    role=Column(String(20),nullable=False); content=Column(Text,nullable=False); citations=Column(JSON,default=list); created_at=Column(DateTime(timezone=True),default=now)
    session=relationship("ChatSession",back_populates="messages")
