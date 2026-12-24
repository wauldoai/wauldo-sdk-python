"""
Wauldo Python SDK

Client interfaces:
- AgentsClient — deployed agents: create, run, wait for or stream verified results
- HttpClient — REST API (OpenAI-compatible) for chat, embeddings, RAG, orchestrator
- MemoryClient, WorkflowsClient — agent memory and state-machine workflows
- AgentClient / AsyncAgentClient — MCP server (stdio JSON-RPC) for reasoning, planning, tools
"""

from .rag_access import MAX_DOCUMENT_GROUPS, MAX_GROUP_CHARS, MAX_READER_GROUPS
from .rag_filters import MAX_TAG_CHARS, MAX_TAGS
from .rag_messages import MAX_MESSAGE_CHARS, MAX_MESSAGES
from .document_scope import MAX_DOCUMENT_IDS
from .agents import (
    ALREADY_FINISHED_CONDITION,
    DEFAULT_WAIT_TIMEOUT_SEC,
    LONG_POLL_SEC,
    MAX_WAIT_SEC,
    RETRY_STATUSES,
    RETRY_STATUSES_IDEMPOTENT,
    STREAM_FALLBACK_TIMEOUT_SEC,
    WITHHELD_RESULT,
    AgentsClient,
)
from .agents_hitl import MAX_HITL_REASON_CHARS, PAUSED_EXPIRED_ERROR
from .agents_types import (
    STREAM_LAGGED,
    TERMINAL_CONDITIONS,
    TERMINAL_STATE_NAMES,
    Agent,
    AgentList,
    AgentPagination,
    AgentRevision,
    AgentRunResponse,
    CreateRevisionResponse,
    HitlResponse,
    ListRevisionsResponse,
    ShareResponse,
    StateTransition,
    Task,
    TaskClaim,
    TaskDecision,
    TaskStatus,
    TaskVerification,
    Verdict,
)
from .client import AgentClient, AsyncAgentClient
from .conversation import Conversation
from .exceptions import (
    AgentConnectionError,
    AgentTimeoutError,
    HttpError,
    RateLimitError,
    ServerError,
    TaskTimeoutError,
    ToolNotFoundError,
    UnsupportedOperationError,
    ValidationError,
    WauldoError,
)
from .http_client import HttpClient
from .http_types import (
    ChatMessage as HttpChatMessage,
    OrgAccountUsage,
    OrgUsageResponse,
    UsageResponse,
)
from .http_types import (
    ChatRequest,
    ChatResponse,
    CitationDetail,
    ClaimResult,
    EmbeddingResponse,
    FactCheckResponse,
    ModelList,
    OrchestratorResponse,
    RagAuditInfo,
    RagQueryResponse,
    RagSource,
    RoutingInfo,
    ProviderFallback,
    EntityCoverage,
    DocumentAccessResponse,
    RagUploadResponse,
    RelevanceResult,
    SourcesConflict,
    UploadFileResponse,
    VerifyCitationResponse,
)
from .history import HistoryClient
from .memory import MemoryClient
from .mock_client import MockHttpClient
from .models import (
    Chunk,
    ChunkResult,
    Concept,
    ConceptResult,
    GraphNode,
    KnowledgeGraphResult,
    PlanResult,
    PlanStep,
    ReasoningResult,
    RetrievalResult,
    ToolDefinition,
    ToolsListResult,
)
from .task_errors import TASK_ERROR_CODES, TaskErrorCode, TaskErrorInfo
from .task_verification import (
    ContractAttestation,
    HonestySignals,
    RaceCandidate,
    RaceResult,
)
from .workflows import WorkflowsClient

__version__ = "0.26.0"
__all__ = [
    # Deployed agents + tasks
    "AgentsClient",
    "Agent",
    "AgentList",
    "AgentPagination",
    "AgentRevision",
    "AgentRunResponse",
    "CreateRevisionResponse",
    "ListRevisionsResponse",
    "ShareResponse",
    "HitlResponse",
    "Task",
    "TaskStatus",
    "TaskVerification",
    "TaskClaim",
    "TaskDecision",
    "Verdict",
    "HonestySignals",
    "ContractAttestation",
    "RaceResult",
    "RaceCandidate",
    "StateTransition",
    "TaskErrorInfo",
    "TaskErrorCode",
    "TASK_ERROR_CODES",
    "TERMINAL_CONDITIONS",
    "TERMINAL_STATE_NAMES",
    "STREAM_LAGGED",
    "ALREADY_FINISHED_CONDITION",
    "WITHHELD_RESULT",
    "DEFAULT_WAIT_TIMEOUT_SEC",
    "LONG_POLL_SEC",
    "MAX_WAIT_SEC",
    "MAX_DOCUMENT_IDS",
    "MAX_MESSAGE_CHARS",
    "MAX_MESSAGES",
    "MAX_TAG_CHARS",
    "MAX_TAGS",
    "MAX_DOCUMENT_GROUPS",
    "MAX_GROUP_CHARS",
    "MAX_READER_GROUPS",
    "STREAM_FALLBACK_TIMEOUT_SEC",
    "RETRY_STATUSES",
    "RETRY_STATUSES_IDEMPOTENT",
    "PAUSED_EXPIRED_ERROR",
    "MAX_HITL_REASON_CHARS",
    "MemoryClient",
    "WorkflowsClient",
    # MCP Clients
    "AgentClient",
    "AsyncAgentClient",
    # HTTP Client
    "HttpClient",
    "HistoryClient",
    "MockHttpClient",
    "Conversation",
    "ChatRequest",
    "ChatResponse",
    "HttpChatMessage",
    "EmbeddingResponse",
    "ModelList",
    "UsageResponse",
    "OrgUsageResponse",
    "OrgAccountUsage",
    "OrchestratorResponse",
    "RagAuditInfo",
    "SourcesConflict",
    "RagQueryResponse",
    "RoutingInfo",
    "ProviderFallback",
    "EntityCoverage",
    "RagSource",
    "DocumentAccessResponse",
    "RagUploadResponse",
    # Fact-checking / Guard
    "FactCheckResponse",
    "ClaimResult",
    "RelevanceResult",
    "VerifyCitationResponse",
    "CitationDetail",
    "UploadFileResponse",
    # Exceptions
    "WauldoError",
    "AgentConnectionError",
    "AgentTimeoutError",
    "TaskTimeoutError",
    "HttpError",
    "RateLimitError",
    "ServerError",
    "ToolNotFoundError",
    "ValidationError",
    "UnsupportedOperationError",
    # MCP Models
    "ReasoningResult",
    "ConceptResult",
    "Concept",
    "ChunkResult",
    "Chunk",
    "RetrievalResult",
    "KnowledgeGraphResult",
    "PlanResult",
    "PlanStep",
    "GraphNode",
    "ToolDefinition",
    "ToolsListResult",
]
