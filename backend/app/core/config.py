"""Application settings: config.yaml (structure) + .env / environment (secrets, machine-specific URLs).

Precedence, highest first: init kwargs > environment variables > .env > config.yaml > defaults.
The config file is `APP_CONFIG` if set, otherwise `config.yaml` in the repository root.
"""

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    YamlConfigSettingsSource,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG = REPO_ROOT / "config.yaml"


def config_path() -> Path:
    return Path(os.environ.get("APP_CONFIG") or DEFAULT_CONFIG)


class Section(BaseModel):
    """Base for config sections: unknown keys are errors, so typos fail at startup."""

    model_config = ConfigDict(extra="forbid")


class VerifyConfig(Section):
    checkers: list[str] = ["grounding", "medical_safety", "pii_leak", "profile_leak"]


class RoutingConfig(Section):
    impl: str = "semantic"
    threshold: float = Field(0.6, ge=0, le=1)
    force_local_if_not_cloud_safe: bool = True
    stub_score: float = Field(0.0, ge=0, le=1)
    # the router has no privacy branch: privacy rules apply at the cloud gate (generate step)
    show_progress: bool = True
    enabled_methods: list[Literal["lr", "svm"]] = ["lr", "svm"]
    default_method: Literal["lr", "svm"] = "lr"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    model_dir: str = "data/routing/models"
    model_cache_dir: str | None = None
    local_files_only: bool = True  # download explicitly with app.routing.prepare
    uncertainty_margin: float = Field(0.08, ge=0, lt=0.5)
    evidence_required_threshold: float = Field(0.35, gt=0, lt=1)
    freshness_required_threshold: float = Field(0.35, gt=0, lt=1)
    ood_similarity_threshold: float = Field(0.25, ge=0, le=1)
    relevance_model: str = "cross-encoder/ms-marco-MiniLM-L6-v2"
    answerability_model: str = "cross-encoder/qnli-electra-base"
    relevance_threshold: float = Field(0.1, ge=0, le=1)  # Y22, see config.yaml
    answerability_threshold: float = Field(0.8, ge=0, le=1)
    current_source_max_age_days: int = Field(30, ge=1)
    max_evidence_windows: int = Field(32, ge=1, le=128)
    # V19: another router (a `@routers.register` name) for the courses of one type; empty: `impl` for all
    by_course_type: dict[str, str] = {}

    @model_validator(mode="after")
    def _methods(self):
        if not self.enabled_methods or len(set(self.enabled_methods)) != len(self.enabled_methods):
            raise ValueError("enabled_methods must be nonempty and unique")
        if self.default_method not in self.enabled_methods:
            raise ValueError("default_method must be enabled")
        return self


class RagConfig(Section):
    impl: str = "stub"
    k: int = Field(4, ge=1)
    materials_dir: str = "data/topics"  # instructor uploads: <materials_dir>/<topic>/ (relative to the repo)
    # S14: course indexes also store sentence embeddings (the router's local encoder) and retrieval adds a
    # semantic score, so paraphrased questions find their passage. Needs the model files of
    # `python -m app.routing.prepare`; without them retrieval stays lexical. Courses indexed while it was
    # off get embeddings with their next rebuild.
    semantic_retrieval: bool = True


class WebSearchConfig(Section):
    """Web search for cloud answers that need recent information (task T13; guide 4.5 step 6a). Chosen when
    the stack is deployed: `off` (never), `api` (a hosted search API, Tavily-compatible, key in
    `TAVILY_API_KEY`), `openai` (OpenAI's web_search tool, key in `OPENAI_API_KEY`) or `searxng` (the
    self-hosted SearXNG of the `searxng` Compose profile, no key)."""

    provider: Literal["off", "api", "openai", "searxng"] = "off"
    api_url: str = "https://api.tavily.com/search"
    # provider openai: the Responses API with its web_search tool; the model only searches and summarizes
    openai_url: str = "https://api.openai.com/v1/responses"
    openai_model: str = "gpt-6-luna"
    openai_timeout_s: float = Field(30, gt=0, le=120)
    searxng_url: str = "http://searxng:8080"
    max_results: int = Field(3, ge=1, le=10)
    max_chars: int = Field(1200, ge=200, le=5000)  # per result, after cleaning
    timeout_s: float = Field(8, gt=0, le=30)
    cache_hours: float = Field(24, ge=0, le=168)  # results per query, per process; 0 = no cache
    # sites searched per course type; a course type without a list uses `general`
    allowlist: dict[str, list[str]] = {}
    # SearXNG engines per course type (API-backed ones); none = default engines, one site: query per site
    searxng_engines: dict[str, list[str]] = {}


class PrivacyConfig(Section):
    spacy_model: str = "en_core_web_lg"
    score_threshold: float = Field(0.5, ge=0, le=1)
    entities: list[str] = ["PERSON", "EMAIL_ADDRESS", "PHONE_NUMBER", "STUDENT_ID", "GRADE", "HEALTH_DETAIL",
                           "POSTAL_CODE", "HEALTH_CARD", "ID_NUMBER", "DATE_OF_BIRTH", "ADDRESS", "SECRET",
                           "INTERNAL_ADDRESS", "REPO_URL"]
    local_only_types: list[str] = ["HEALTH_DETAIL"]
    # a question with a local-only finding (a personal health detail): answer it locally (the code default, a
    # safe fallback), or let the local model rewrite it as a general question about a hypothetical person and
    # send only that rewrite (config.yaml: generalize since 20 Oct 2026, approved by the professor)
    health_detail_policy: Literal["local_only", "generalize"] = "local_only"
    # Beta: also keep local a question that identifies someone (name, student number, contact) AND mentions a
    # health topic, even if no personal health detail was found (app/privacy/policy.py; measured in E6)
    local_if_identified_health_topic: bool = False
    # before a question that may reveal health goes to the cloud, the local model checks the redacted text for
    # a personal health detail the rules missed (app/privacy/llm_check.py; fails closed). On by default since
    # Z22d: the deployment always has its trusted local model (vLLM, Z24)
    llm_check: bool = True
    allow_list: list[str] = []  # course staff names etc. that must never be redacted
    recognizers: list[str] | None = None  # custom recognizers to enable; None = all registered (E6 ablation)
    log_raw_text: Literal[False] = False  # privacy invariant 1: cannot be switched on


class SessionsConfig(Section):
    store: str = "database"
    history_turns: int = Field(6, ge=0)


class LevelsConfig(Section):
    basic_below: float = 0.40
    advanced_above: float = 0.70
    hysteresis: float = Field(0.05, ge=0, le=0.2)

    @model_validator(mode="after")
    def _ordered(self):
        if not 0 < self.basic_below < self.advanced_above < 1:
            raise ValueError("levels: need 0 < basic_below < advanced_above < 1")
        return self


class RecommenderConfig(Section):
    ready: float = 0.70
    mastered: float = 0.90


class BktDefaults(Section):
    p_init: float = Field(0.20, gt=0, lt=1)
    learn: float = Field(0.10, ge=0, lt=1)
    slip: float = Field(0.10, ge=0, lt=0.5)
    guess: float = Field(0.25, ge=0, lt=0.5)


class BktOverride(Section):
    """Per-level BKT parameters; unset fields fall back to bkt_defaults."""

    learn: float | None = Field(None, ge=0, lt=1)
    slip: float | None = Field(None, ge=0, lt=0.5)
    guess: float | None = Field(None, ge=0, lt=0.5)


class WeakLikelihood(Section):
    given_mastered: float = Field(0.30, gt=0, lt=1)
    given_not_mastered: float = Field(0.60, gt=0, lt=1)


class RuleConfig(Section):
    last_n: int = Field(5, ge=1)
    weak_penalty: float = Field(0.05, ge=0, le=0.5)


class CourseModelConfig(Section):
    """The course-level layered model (guide 4.10): how fast the course ability moves, and how far it shifts
    the starting estimate of a KC not practised yet (0 = plain BKT)."""

    ability_gain: float = Field(0.3, gt=0, le=1)
    ability_weight: float = Field(0.5, ge=0, le=1)


class LearnerConfig(Section):
    knowledge: str = "bkt"
    preference: str = "simple"
    weak_evidence: bool = True  # X11, see config.yaml
    personalize: bool = True  # False: every answer is unpersonalized (E3 "personalization off" condition)
    levels: LevelsConfig = LevelsConfig()
    recommender: RecommenderConfig = RecommenderConfig()
    bkt_defaults: BktDefaults = BktDefaults()
    bkt_by_level: dict[Literal["basic", "intermediate", "advanced"], BktOverride] = {}  # item level -> params
    weak_likelihood: WeakLikelihood = WeakLikelihood()
    rule: RuleConfig = RuleConfig()
    course_model: CourseModelConfig = CourseModelConfig()
    class_summary_min_group: int = Field(5, ge=1)
    instructor_individual_view: bool = False


class AuthConfig(Section):
    session_ttl_hours: float = Field(12, gt=0, le=24 * 30)
    cookie_name: str = "tutor_session"
    cookie_secure: bool = False
    min_password_length: int = Field(10, ge=8)
    max_failed_logins: int = Field(5, ge=1)
    lockout_minutes: float = Field(15, gt=0)


class ApiConfig(Section):
    # false: every /api/v1 route except /api/v1/health answers 404; the v2 frontend never uses API v1 (M2)
    v1_enabled: bool = True


class LocalLLMConfig(Section):
    """The deployment's own model on its OpenAI-compatible server (vLLM, VLLM_BASE_URL); thinking is always
    off (boundary test: loops, 5-7x latency) and structured answers follow their JSON schema."""
    model: str = "Qwen3.5-9B"  # the name the server lists under /models (vLLM --served-model-name)
    temperature: float = 0.2
    timeout_s: float = 120  # V13: a 2048-token answer takes 53 s at 8 at once and up to 127 s at 16
    max_tokens: int = Field(2048, ge=64)  # V22: 1024 cut long answers


class UnderstandLLMConfig(Section):
    model: str = "Qwen3.5-9B"
    timeout_s: float = 5


class CloudLLMConfig(Section):
    timeout_s: float = 60  # V13: long questions took up to 30 s with 8192
    max_tokens: int = 8192  # reasoning counts too: at 2000, 9 of 12 long questions were cut (V13)
    fallback_to_local: bool = True
    history_turns: int = Field(0, ge=0)
    audit_log: str | None = None  # E4: record every cloud request to this JSONL file (app/llm/audit.py)
    audit_echo: bool = False  # E4: answer cloud requests with a local echo instead of a provider


class ConnectionRulesConfig(Section):
    """Where a model connection may point (app/llm/ssrf.py, acceptance M-31). All three are known before the
    first start, so a deployment is protected from it on."""

    # the deployment's own services, refused for every connection (Compose and docker run names); the
    # backend's own host name is added at run time
    system_hosts: list[str] = ["db", "postgres", "api", "web", "worker", "proxy", "caddy", "prometheus",
                               "alertmanager", "grafana", "searxng", "backend", "frontend"]
    # hosts a trusted local connection may use (it receives original student text). Empty: the host of
    # VLLM_BASE_URL; empty and no VLLM_BASE_URL (development): any private address. Loopback only if listed.
    trusted_local_hosts: list[str] = []
    # networks never allowed, e.g. the VPC range of the database or other private services ("10.0.0.0/16")
    blocked_networks: list[str] = []


class LLMConfig(Section):
    local: LocalLLMConfig = LocalLLMConfig()
    understand: UnderstandLLMConfig = UnderstandLLMConfig()
    cloud: CloudLLMConfig = CloudLLMConfig()
    connections: ConnectionRulesConfig = ConnectionRulesConfig()


class ContentConfig(Section):
    dir: str = "content/topics"  # YAML seed of the demo course (imported once, task Z4)
    # Status of seed items and misconceptions without `reviewed_by`: draft (invisible to students) by default;
    # "active" only for demos and tests with fictional students.
    seed_status: Literal["draft", "active"] = "draft"

    @model_validator(mode="before")
    @classmethod
    def _removed_settings(cls, data):
        if isinstance(data, dict) and "serve_unreviewed" in data:
            raise ValueError("content.serve_unreviewed was removed (task Z4): only active content is served. "
                             "Remove CONTENT__SERVE_UNREVIEWED from .env; for a demo with unreviewed content "
                             "set CONTENT__SEED_STATUS=active before the demo course is first created.")
        return data


class SettingsApplyLimits(Section):
    """Live component switch (course-structure.md section 6.5)."""

    poll_seconds: float = Field(5.0, gt=0, le=60)
    apply_timeout_seconds: float = Field(120.0, gt=0, le=3600)


class ModelLimits(Section):
    """Per model connection (task Z6): requests at the same time, and the wait for a free slot."""

    max_concurrent: int = Field(8, ge=1, le=256)  # V13: the lab vLLM's KV cache holds about 8 answers
    queue_timeout_seconds: float = Field(60.0, gt=0, le=600)


class AccountLimits(Section):
    """Enrollment (course-structure.md 3.1, 3.3; task Z9)."""

    # e-mail domains a roster import and an activation accept (lower-case); demo accounts use demo.invalid
    # (a reserved name, never a real mailbox; joining still needs an invitation and a roster entry)
    allowed_email_domains: list[str] = ["uottawa.ca", "demo.invalid"]
    invite_code_length: int = Field(10, ge=8, le=32)
    invite_expiry_days: float = Field(120, gt=0, le=730)
    join_attempts_per_hour: int = Field(20, ge=1, le=10_000)  # per client address, for POST /auth/join
    login_failures_per_hour: int = Field(30, ge=1, le=10_000)  # per client address, v1 and v2 login (Z10)
    max_roster_rows: int = Field(2000, ge=1, le=100_000)
    max_roster_bytes: int = Field(1_000_000, ge=1_000, le=50_000_000)


class ContentLimits(Section):
    max_import_bytes: int = Field(5_000_000, ge=1_000, le=200_000_000)  # content ZIP upload (task Z9)


class CourseLimits(Section):
    export_retention_hours: int = Field(72, ge=1, le=24 * 365)  # end-of-term export download (task Z9)


class UsageLimits(Section):
    """Per student and course (guide 4.4, task Z10). Hard caps: a course value can only lower them."""

    questions_per_minute: int = Field(6, ge=1, le=1000)
    questions_per_day: int = Field(200, ge=1, le=100_000)
    cloud_calls_per_day: int = Field(50, ge=0, le=100_000)


class LimitsConfig(Section):
    settings: SettingsApplyLimits = SettingsApplyLimits()
    models: ModelLimits = ModelLimits()
    accounts: AccountLimits = AccountLimits()
    content: ContentLimits = ContentLimits()
    courses: CourseLimits = CourseLimits()
    usage: UsageLimits = UsageLimits()


class CourseConfig(Section):
    topics: list[str]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        # SECTION__FIELD overrides one config.yaml value, e.g. PRIVACY__SPACY_MODEL=en_core_web_sm or
        # CONTENT__SEED_STATUS=active (the demo)
        env_nested_delimiter="__",
    )

    # --- from config.yaml
    pipeline: list[str] = []
    post_response: list[str] = []
    verify: VerifyConfig = VerifyConfig()
    routing: RoutingConfig = RoutingConfig()
    rag: RagConfig = RagConfig()
    privacy: PrivacyConfig = PrivacyConfig()
    websearch: WebSearchConfig = WebSearchConfig()
    sessions: SessionsConfig = SessionsConfig()
    learner: LearnerConfig = LearnerConfig()
    limits: LimitsConfig = LimitsConfig()
    auth: AuthConfig = AuthConfig()
    api: ApiConfig = ApiConfig()
    llm: LLMConfig = LLMConfig()
    content: ContentConfig = ContentConfig()
    courses: dict[str, CourseConfig] = {}

    # --- from the environment / .env
    # the deployment's trusted local model server (vLLM): OpenAI-compatible API root ending in /v1, and the
    # key its --api-key expects; without a URL the local model is unavailable (a model connection can add one)
    vllm_base_url: str | None = None
    vllm_key: SecretStr | None = None
    # the proxy's address (Caddy): a domain name means HTTPS; read here only for the startup check M3
    site_address: str | None = None
    cloud_base_url: str = "https://api.openai.com/v1"
    cloud_api_key: SecretStr | None = None
    # the .env cloud model's API (v7 Y13): Chat Completions (`openai_compat`: OpenAI, DeepSeek, Kimi, ...) or
    # OpenAI's Responses API; and its reasoning setting (`default` sends none; see app/llm/openai_compat.py)
    cloud_kind: Literal["openai_compat", "openai_responses"] = "openai_compat"
    cloud_reasoning: Literal["default", "off", "low", "medium", "high"] = "default"
    # web search keys, one per provider: TAVILY_API_KEY for `api`, OPENAI_API_KEY for `openai`
    tavily_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    websearch_api_key: SecretStr | None = None  # old name of TAVILY_API_KEY, still read for `api`
    settings_encryption_key: SecretStr | None = None  # Fernet key for API keys of model connections (Z6)
    cloud_model: str | None = None
    instructor_username: str | None = None
    instructor_initial_password: SecretStr | None = None
    # PostgreSQL URL without the password (libpq reads PGPASSWORD); required, see docs/DATABASE.md
    database_url: str | None = None
    database_pooled: bool = True  # False: one connection per use (tests and short-lived tools)
    pgpassword: SecretStr | None = None  # PGPASSWORD: the database password, kept out of DATABASE_URL
    # course materials, indexes, exports: courses/<id>/... (course-structure.md 7); relative to the repository
    data_dir: str = "var"

    def data_path(self) -> Path:
        p = Path(self.data_dir)
        return p if p.is_absolute() else REPO_ROOT / p

    @field_validator(
        "cloud_api_key", "cloud_model", "instructor_username", "instructor_initial_password", "pgpassword",
        "settings_encryption_key", "tavily_api_key", "openai_api_key", "websearch_api_key", "vllm_key",
        "vllm_base_url", mode="before",
    )
    @classmethod
    def _empty_is_none(cls, v):
        return None if isinstance(v, str) and not v.strip() else v

    @field_validator("database_url", mode="before")
    @classmethod
    def _empty_db_is_none(cls, v):
        return None if isinstance(v, str) and not v.strip() else v

    @property
    def cloud_enabled(self) -> bool:
        return self.cloud_api_key is not None and bool(self.cloud_model)

    def topics(self, course_id: str = "default") -> list[str]:
        course = self.courses.get(course_id)
        return list(course.topics) if course else []

    def materials_dir(self, topic: str) -> Path:
        p = Path(self.rag.materials_dir)
        return (p if p.is_absolute() else REPO_ROOT / p) / topic

    def content_dir(self) -> Path:
        p = Path(self.content.dir)
        return p if p.is_absolute() else REPO_ROOT / p

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        yaml_settings = YamlConfigSettingsSource(
            settings_cls, yaml_file=config_path(), yaml_file_encoding="utf-8"
        )
        return init_settings, env_settings, dotenv_settings, yaml_settings, file_secret_settings


@lru_cache
def get_settings() -> Settings:
    path = config_path()
    if not path.exists():
        raise FileNotFoundError(f"config file not found: {path} (set APP_CONFIG or create config.yaml)")
    return Settings()
