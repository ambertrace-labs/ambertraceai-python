"""AmbertraceAI Python SDK — convenience layer over the generated client."""

from __future__ import annotations

import importlib.resources
import os
import random
import re
import time
import urllib.parse
import warnings
from typing import Any, Callable, TypedDict, cast

import httpx

# Return-shape TypedDicts (additive typing only — see ambertraceai/responses.py).
# With ``from __future__ import annotations`` every annotation is a string, so
# these names are used purely for IDE autocomplete / type-checking and add no
# runtime cost; each convenience method still returns a plain dict / AttrDict.
# NB: named ``responses`` (not ``types``) so it never shadows the generated
# client's own ``ambertraceai/types.py`` (Unset/Response/File) at overlay time.
from .responses import (
    AgentPolicyStatus,
    AuthorResult,
    AuthorizeActionResult,
    BuildQuality,
    BuildQualityCheck,
    DatasetEnsureOut,
    DatasetOut,
    DecisionTable,
    DiscoveredRules,
    DiscoverySummary,
    DomainCreateOut,
    DomainDetail,
    DomainEnsureOut,
    DomainOut,
    FindDriversResult,
    ForecastOut,
    JobOut,
    NeurosymbolicComparison,
    PlatformOut,
    PlatformStatusOut,
    PredictResult,
    PredictionConfigOut,
    StalenessOut,
    ModelVersionOut,
    QualityReport,
    ResidualDiagnosis,
    SessionResult,
    StepResult,
    SymbolicForecastResult,
    QueryResult,
    VerifyPropertyResult,
)

# Sentinel for "no progress marker observed yet" so the first poll always counts
# as forward progress (distinct from any real status/progress tuple).
_UNSET = object()


class AttrDict(dict):
    """A ``dict`` that also exposes its keys as attributes.

    Returned by the convenience methods so a result is BOTH subscriptable
    (``result["id"]`` — the long-standing shape, unchanged) AND attribute-
    accessible (``result.id``) for IDE autocomplete / discoverability. Nested
    dicts are wrapped lazily on access, so ``result.platform.id`` works too.

    This is deliberately a plain ``dict`` subclass rather than a generated
    model class: every existing ``[...]`` access, ``.get(...)``, ``in`` test,
    ``json.dumps(...)`` and ``**spread`` keeps working byte-for-byte — the
    attribute access is purely additive and back-compatible.

    Note: a key whose name collides with a built-in ``dict`` method (``items``,
    ``keys``, ``values``, ``get``, ``update``, ...) resolves to the method on
    attribute access; read such a key via subscript (``d["items"]``).
    """

    def __getattr__(self, name: str) -> Any:
        try:
            value = self[name]
        except KeyError as exc:
            raise AttributeError(name) from exc
        return _wrap(value)

    def __setattr__(self, name: str, value: Any) -> None:
        self[name] = value

    def __delattr__(self, name: str) -> None:
        try:
            del self[name]
        except KeyError as exc:
            raise AttributeError(name) from exc


class PaginatedList(list):
    """A ``list`` of one server-side page that also carries the page metadata.

    Every paginated ``list()`` / ``search()`` returns one: iteration, ``len``,
    indexing and ``json.dumps`` behave exactly like the plain ``list`` they
    always were (``len(result)`` is the PAGE size), and the true collection size
    is on ``.total`` -- no second call, no guessing from ``len``::

        page = api.domains.list(limit=50)
        page.total, page.limit, page.offset   # e.g. 312, 50, 0
        more = page.offset + len(page) < page.total

    ``.pagination`` is the raw ``{"total", "limit", "offset"}`` dict. For code
    written against the raw response envelope, ``page["data"]`` (the items) and
    ``page["pagination"]`` also resolve.
    """

    def __init__(self, items: Any = (), *, pagination: dict | None = None):
        super().__init__(items)
        self.pagination: dict = dict(pagination or {})

    @property
    def total(self) -> int | None:
        return self.pagination.get("total")

    @property
    def limit(self) -> int | None:
        return self.pagination.get("limit")

    @property
    def offset(self) -> int | None:
        return self.pagination.get("offset")

    def __getitem__(self, key: Any) -> Any:
        if isinstance(key, str):
            if key == "data":
                return list(self)
            if key == "pagination":
                return self.pagination
        return super().__getitem__(key)


def _wrap(value: Any) -> Any:
    """Recursively wrap dicts as :class:`AttrDict` (lists element-wise).

    Idempotent and cheap: scalars pass through untouched, an existing
    ``AttrDict`` is returned as-is. A :class:`PaginatedList` keeps its page
    metadata.
    """
    if isinstance(value, AttrDict):
        return value
    if isinstance(value, dict):
        return AttrDict(value)
    if isinstance(value, PaginatedList):
        return PaginatedList([_wrap(v) for v in value], pagination=value.pagination)
    if isinstance(value, list):
        return [_wrap(v) for v in value]
    return value


def _render_property_answer(res: dict) -> str:
    """One-line answer for a ``verify_property`` result, built ONLY from its
    structured fields (``result`` / ``certified`` / ``search`` / ``witness`` /
    ``reason``) -- never from free text -- so it can never name a different verdict
    than ``result`` does."""
    result = res.get("result")
    search = res.get("search") or {}
    if result == "HOLDS":
        return (f"HOLDS (certified: {res.get('certified')}): the property holds for all "
                f"{search.get('space_size')} members of the space (bound "
                f"{search.get('bound')}); the enumeration was complete.")
    if result == "VIOLATED" and res.get("witness") is None:
        return (f"VIOLATED (certified: {res.get('certified')}): the claim fails for all "
                f"{search.get('space_size')} members of the declared space (no witness "
                f"exists; the enumeration was complete).")
    if result == "VIOLATED":
        return (f"VIOLATED (certified: {res.get('certified')}): counterexample "
                f"{res.get('witness')} -- re-certified; {search.get('space_size')} "
                f"members in the declared space.")
    if result == "ABSTAIN":
        return (f"ABSTAIN: no verdict ({res.get('reason')}); the space (size "
                f"{search.get('space_size')}, bound {search.get('bound')}) was not "
                f"decided -- this is NOT a pass.")
    return f"UNKNOWN result {result!r}: not a verdict."


def _stamp_property_answer(body: Any) -> "AttrDict":
    """Wrap a ``verify_property`` response as an :class:`AttrDict` and stamp the
    SDK-rendered ``answer`` (never overwriting a server-supplied key)."""
    out = AttrDict(body if isinstance(body, dict) else {})
    out.setdefault("answer", _render_property_answer(out))
    return out


# The id of a created job/platform arrives under different keys across the
# API's create/dispatch envelopes (`id`, `platform_id`, nested `platform.id`,
# `job_id`, `build_job.job.id`, ...). The SDK absorbs this inconsistency so
# callers never hand-roll multi-shape unwrapping (see feature-sdk-dx item 4).
def _extract_id(body: Any) -> Any:
    """Best-effort stable resource id from a create/dispatch response.

    Tries the common top-level keys, then a nested ``platform``/``dataset``/
    ``domain`` object's ``id``. Returns ``None`` if nothing id-like is present
    (the caller can still read the raw shape).
    """
    if not isinstance(body, dict):
        return None
    for key in ("id", "platform_id", "dataset_id", "domain_id"):
        if body.get(key) is not None:
            return body[key]
    for nested in ("platform", "dataset", "domain"):
        obj = body.get(nested)
        if isinstance(obj, dict) and obj.get("id") is not None:
            return obj["id"]
    return None


def _extract_job_id(body: Any) -> Any:
    """Best-effort stable job id from a create/dispatch response.

    Handles ``job_id``, a nested ``job.id``, and ``build_job.job.id`` /
    ``build_job.id`` (platform create returns the build job under ``build_job``).
    Returns ``None`` when the response carries no job.
    """
    if not isinstance(body, dict):
        return None
    if body.get("job_id") is not None:
        return body["job_id"]
    for nested in ("job", "build_job"):
        obj = body.get(nested)
        if isinstance(obj, dict):
            if obj.get("job_id") is not None:
                return obj["job_id"]
            inner = obj.get("job")
            if isinstance(inner, dict) and inner.get("id") is not None:
                return inner["id"]
            if obj.get("id") is not None:
                return obj["id"]
    return None


def _normalise_envelope(body: Any) -> Any:
    """Wrap a response as :class:`AttrDict` and stamp stable ``id`` / ``job_id``.

    Back-compatible: never overwrites an id/job_id the body already carries at
    the top level; only *fills in* a normalised value derived from a nested or
    differently-keyed shape when the top-level key is absent. Non-dict bodies
    (lists, scalars) pass through ``_wrap`` unchanged.
    """
    if not isinstance(body, dict):
        return _wrap(body)
    wrapped = _wrap(body)
    if wrapped.get("id") is None:
        rid = _extract_id(body)
        if rid is not None:
            wrapped["id"] = rid
    if wrapped.get("job_id") is None:
        jid = _extract_job_id(body)
        if jid is not None:
            wrapped["job_id"] = jid
    return wrapped


def _coerce_details(details: Any) -> list[dict]:
    """Normalise an API ``error.details`` value to ``list[dict]``.

    The API returns a list of ``{"field", "message"}`` objects, but be robust:
    a missing/None/non-list value (or a list with non-dict entries) yields ``[]``
    so the SDK never raises while constructing an error.
    """
    if not isinstance(details, list):
        return []
    return [d for d in details if isinstance(d, dict)]


def _format_details(details: list[dict]) -> str:
    """Render details as ``field: message`` lines for inclusion in ``str(e)``."""
    parts = []
    for d in details:
        field = d.get("field")
        msg = d.get("message")
        if field and msg:
            parts.append(f"{field}: {msg}")
        elif msg:
            parts.append(str(msg))
        elif field:
            parts.append(str(field))
    return "; ".join(parts)


class AmbertraceError(Exception):
    """Error raised on a non-2xx API response.

    Backward-compatible attributes ``status_code`` and ``code`` are preserved.
    When the API returns a structured ``error.details`` list (e.g. a verified
    refusal (503) naming the rejected fact), it is exposed as ``details`` and
    folded into ``str(e)`` so a bare ``print(e)`` shows *which fact* was rejected.

    For a rule create/edit rejected by the data-driven-ontology column-mapping
    gate (``code == "schema_conflict"``, HTTP 400), the structured
    ``schema_reconciliation`` report — ``{status, augmented, conflicts}`` — is
    exposed as the :attr:`schema_reconciliation` attribute (and the
    :attr:`unmappable_fields` convenience), so a caller can show exactly which
    field references have no matching data column.

    For a verified ``platforms.query`` that is refused (the engine could not
    certify a decision), the structured diagnostic fields the platform attaches
    to the error body — :attr:`missing_atoms`, :attr:`deciding_rule`,
    :attr:`rejected_facts` (also folded from ``details``) and
    :attr:`stalled_stage` — are surfaced so a caller can see *which* atom was
    missing without string-parsing the prose message (feature-sdk-dx item 3).
    These bring the query failure path to parity with
    ``agent_policy.authorize_action``, which already returns structured
    ``rejected_facts`` / ``deciding_rule``. Each is ``None``/``[]`` when the API
    did not supply it (back-compatible — older deployments simply omit them).
    """

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: Any = None,
        schema_reconciliation: Any = None,
        *,
        missing_atoms: Any = None,
        deciding_rule: Any = None,
        rejected_facts: Any = None,
        stalled_stage: Any = None,
    ):
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details: list[dict] = _coerce_details(details)
        self.schema_reconciliation: dict | None = (
            schema_reconciliation if isinstance(schema_reconciliation, dict) else None
        )
        # Structured deny-on-failure diagnostics (feature-sdk-dx item 3). Read off
        # the error body when present; default to empty/None otherwise.
        self.missing_atoms: list = list(missing_atoms) if isinstance(missing_atoms, list) else []
        self.deciding_rule: Any = deciding_rule
        self._rejected_facts_explicit: list | None = (
            list(rejected_facts) if isinstance(rejected_facts, list) else None
        )
        self.stalled_stage: Any = stalled_stage
        detail_str = _format_details(self.details)
        full = f"{message} ({detail_str})" if detail_str else message
        super().__init__(full)

    @property
    def rejected_facts(self) -> list:
        """The facts the verified engine rejected (may be empty).

        Prefers the explicit ``rejected_facts`` list off the error body — the
        structured :class:`~ambertraceai.responses.RejectedFact` shape
        (``{field, value, reasons}``) the platform emits on a refusal (503).
        Falls back to the bare ``field`` names carried in ``details``
        for back-compatibility with an earlier deployment (which surfaced only
        the ``details`` FieldError block).
        """
        if self._rejected_facts_explicit is not None:
            return self._rejected_facts_explicit
        return [d["field"] for d in self.details if d.get("field")]

    @property
    def unmappable_fields(self) -> list[str]:
        """The field references the column-mapping gate rejected (may be empty).

        Populated on a ``schema_conflict`` (HTTP 400) from a rule create/edit —
        the ``field`` of each entry in ``schema_reconciliation.conflicts``.
        """
        recon = self.schema_reconciliation or {}
        return [
            c["field"] for c in recon.get("conflicts", [])
            if isinstance(c, dict) and c.get("field")
        ]


# --- Cold-start resilience -------------------------------------------------
#
# The platform runs scale-to-zero (the machine suspends when idle and is woken
# by incoming traffic). During the wake / rolling-restart window Fly's proxy has
# no healthy instance yet and returns a 5xx WITHOUT the app's JSON envelope (or
# the connection fails outright). The SDK rides over that window transparently
# so callers don't see spurious failures — while NEVER masking a real app
# response: a deliberate verified-profile 503 refusal (which carries the
# app's ``{"error": ...}`` envelope) is surfaced immediately, not retried.
_RETRY_STATUSES = frozenset({502, 503, 504})
_MAX_RETRIES = 5            # retries after the first attempt
_BASE_DELAY = 0.5           # seconds
_MAX_DELAY = 8.0
_HEALTH_PATH = "/ambertrace/health"

# Polling rate-limit guard — ``wait_for_job`` clamps the caller's
# ``poll_interval`` to at least this floor, and widens by
# ``_POLL_BACKOFF_STEP`` per poll without forward progress, capped at
# ``_MAX_POLL_INTERVAL``. Forward progress resets to the base.
_MIN_POLL_INTERVAL = 3      # seconds — floor on any caller-supplied interval
_POLL_BACKOFF_STEP = 0.5    # seconds — added per stale poll
_MAX_POLL_INTERVAL = 30     # seconds — cap on the widened interval

# The API is served from ``app.ambertrace.ai``. A common mistake is to point
# ``base_url`` at ``api.ambertrace.ai``, which is not an API endpoint and fails
# with an opaque Cloudflare 525 TLS error — so we reject it up front with a
# clear message rather than letting the user debug a handshake failure.
_API_HOST = "app.ambertrace.ai"
_WRONG_API_HOST = "api.ambertrace.ai"

# Environment-variable names + the production default base URL, used by
# :meth:`AmbertraceAPI.from_env` and the constructor's env fallbacks so callers
# don't re-implement auth boilerplate (feature-sdk-dx item 7).
_ENV_API_KEY = "AMBERTRACE_API_KEY"
_ENV_BASE_URL = "AMBERTRACE_BASE_URL"
_DEFAULT_BASE_URL = f"https://{_API_HOST}"


def _load_dotenv(path: str) -> dict[str, str]:
    """Parse a ``.env`` file into a dict (no third-party dependency).

    Supports ``KEY=value`` lines, ``export KEY=value``, ``#`` comments, blank
    lines, and single/double-quoted values. Returns ``{}`` when the file is
    absent or unreadable (best-effort — never raises). Does NOT mutate
    ``os.environ``; the caller decides precedence.
    """
    values: dict[str, str] = {}
    try:
        with open(path, encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith("export "):
                    line = line[len("export "):].lstrip()
                if "=" not in line:
                    continue
                key, _, val = line.partition("=")
                key = key.strip()
                val = val.strip()
                if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
                    val = val[1:-1]
                if key:
                    values[key] = val
    except OSError:
        return {}
    return values


def _is_wrong_api_host(base_url: str) -> bool:
    """True iff ``base_url``'s host is the known-wrong ``api.ambertrace.ai``.

    Robust to a missing scheme (``api.ambertrace.ai`` parses with no netloc),
    an explicit port, and case. Any other host — including arbitrary custom or
    self-hosted endpoints — returns False and constructs normally.
    """
    parsed = urllib.parse.urlparse(base_url)
    # Without a scheme, urlparse puts the host in ``path``; reparse with one.
    host = parsed.hostname or urllib.parse.urlparse(f"//{base_url}").hostname
    return (host or "").lower() == _WRONG_API_HOST


def _backoff_delay(attempt: int) -> float:
    """Exponential backoff with jitter for the ``attempt``-th retry (0-based)."""
    base = min(_MAX_DELAY, _BASE_DELAY * (2 ** attempt))
    return base + random.uniform(0, base * 0.25)


def _parse_envelope(resp: httpx.Response):
    """Return ``(body, is_envelope)``. ``is_envelope`` is True when the response
    is the app's JSON object envelope (``{"data": ...}`` / ``{"error": ...}``) —
    i.e. a genuine app response, as opposed to a Fly proxy 5xx (HTML/empty) seen
    while the backend is waking."""
    try:
        body = resp.json()
    except Exception:
        return None, False
    return (body, True) if isinstance(body, dict) else (body, False)


class _Resource:
    def __init__(self, client: httpx.Client):
        self._http = client

    def _request(self, method: str, path: str, **kwargs) -> Any:
        attempt = 0
        while True:
            try:
                resp = self._http.request(method, path, **kwargs)
            except httpx.TransportError as exc:
                # No response — the machine is almost certainly waking from
                # suspend (the proxy rejects before routing, so even a POST has
                # not reached the app). Retry over the wake window.
                if attempt >= _MAX_RETRIES:
                    raise AmbertraceError(
                        503, "backend_unavailable",
                        f"backend unreachable after {attempt + 1} attempt(s): {exc}",
                    ) from exc
                time.sleep(_backoff_delay(attempt))
                attempt += 1
                continue

            body, is_envelope = _parse_envelope(resp)

            # Infra/proxy 5xx WITHOUT the app envelope = no healthy instance yet
            # (waking / rolling restart). Retry. A 5xx WITH the envelope is a
            # real app response (e.g. a verified 503 refusal) — fall through.
            if resp.status_code in _RETRY_STATUSES and not is_envelope:
                if attempt >= _MAX_RETRIES:
                    raise AmbertraceError(
                        resp.status_code, "backend_unavailable",
                        f"backend unavailable after {attempt + 1} attempt(s) "
                        f"(HTTP {resp.status_code})",
                    )
                time.sleep(_backoff_delay(attempt))
                attempt += 1
                continue

            if resp.status_code >= 400:
                err = body.get("error", {}) if isinstance(body, dict) else {}
                if not isinstance(err, dict):
                    err = {}
                top = body if isinstance(body, dict) else {}

                # Structured deny-on-failure query diagnostics (feature-sdk-dx item
                # 3). The platform may attach these either inside ``error`` or at
                # the top level of the body — read whichever is present so the
                # pass-through is robust to the eventual server placement.
                def _pick(key: str) -> Any:
                    v = err.get(key)
                    return v if v is not None else top.get(key)

                raise AmbertraceError(
                    resp.status_code,
                    err.get("code", "unknown"),
                    err.get("message", resp.text),
                    err.get("details"),
                    # Data-driven ontology (D1): a schema_conflict 400 carries the
                    # column-mapping report at the top level of the error body.
                    top.get("schema_reconciliation"),
                    missing_atoms=_pick("missing_atoms"),
                    deciding_rule=_pick("deciding_rule"),
                    rejected_facts=_pick("rejected_facts"),
                    stalled_stage=_pick("stalled_stage"),
                )
            if (isinstance(body, dict) and isinstance(body.get("data"), list)
                    and isinstance(body.get("pagination"), dict)):
                return PaginatedList(body["data"], pagination=body["pagination"])
            return body.get("data", body) if isinstance(body, dict) else body

    # Terminal job statuses — the same set :meth:`AmbertraceAPI.wait_for_job`
    # treats as done, so the SDK has ONE notion of job completion.
    _JOB_TERMINAL = ("ready", "active", "error", "failed", "completed")
    _JOB_FAILED = ("error", "failed")

    def _await_job(self, job_id: int, *, what: str, timeout: float,
                   poll_interval: float) -> Any:
        """Poll a job to a terminal status and return its ``result`` payload.

        Mirrors :meth:`AmbertraceAPI.wait_for_job` (same terminal-status set,
        same :class:`JobResource` getter) — kept here so a resource method can
        poll without a back-reference to the parent client. Raises
        :class:`AmbertraceError` on a failed job and :class:`TimeoutError` if the
        job does not finish within ``timeout``.
        """
        jobs = JobResource(self._http)
        deadline = time.monotonic() + timeout
        while True:
            job = jobs.get(int(job_id))
            status = job.get("status", "")
            if status in self._JOB_TERMINAL:
                if status in self._JOB_FAILED:
                    raise AmbertraceError(
                        500, "job_failed",
                        f"{what} failed (job {job_id}: "
                        f"{job.get('error_message') or status})",
                    )
                result = job.get("result")
                return result if isinstance(result, dict) else job
            if time.monotonic() >= deadline:
                raise TimeoutError(
                    f"{what} did not complete within {timeout:.0f}s "
                    f"(job {job_id}, last status: {status})"
                )
            time.sleep(poll_interval)


class DomainResource(_Resource):
    def list(self, *, q: str | None = None, status: str | None = None,
             sort: str | None = None, limit: int | None = None,
             offset: int | None = None) -> list[DomainOut]:
        """List domains (``GET /api/v1/domains``), one server-side page.

        Returns a :class:`PaginatedList`: a plain ``list`` of the page that also
        carries ``.total`` (the true match count), ``.limit`` and ``.offset``.

        With no arguments you get the first page (50, ordered by id). For large
        collections filter and page on the server: ``q`` -- case-insensitive
        substring of name or description; ``status`` -- comma-separated
        (``"draft,active"``); ``sort`` -- ``id | name | status | updated |
        created``, prefix ``-`` for descending; ``limit`` 1..200 / ``offset``
        to walk pages. For a name lookup use :meth:`search`.
        """
        params = {k: v for k, v in (
            ("q", q), ("status", status), ("sort", sort),
            ("limit", limit), ("offset", offset)) if v is not None}
        return self._request("GET", "/api/v1/domains", params=params)

    def search(self, q: str | None = None, *, status: str | None = None,
               limit: int | None = None, offset: int | None = None) -> list[dict]:
        """Typeahead lookup (``GET /api/v1/domains/search``): ``[{id, name,
        status}]`` ordered by name, never the whole collection.

        ``q`` -- case-insensitive substring of name or description; ``status``
        -- comma-separated; ``limit`` 1..100 (default 20) / ``offset``.
        """
        params = {k: v for k, v in (
            ("q", q), ("status", status),
            ("limit", limit), ("offset", offset)) if v is not None}
        return self._request("GET", "/api/v1/domains/search", params=params)

    def create(self, *, name: str, description: str,
               decision_table: DecisionTable | None = None, **kwargs) -> DomainCreateOut:
        """Create a draft domain.

        ``visibility`` / ``team_id`` are the supported extra fields.

        **Supported description phrases for numeric rules** (the build reads
        these from ``description`` and enforces them as verdict rules):

        * ``"A exceeds P percent of B"`` -- single-field ratio;
        * ``"the combined total of A, B exceeds P percent of C"`` -- multi-field
          sum against a share of another column (``total of`` / ``sum of`` and
          ``A and B`` also work; ``must not exceed`` / ``at most`` state the same
          bound). The sum is strict -- a query that does not carry every listed
          column gets no total -- and "exceeds" is exclusive of exactly P percent.
          An unreadable clause in an ``or`` is dropped on its own; the other
          clauses keep their rule. See ``examples/76_combined_total_rule.py``.
        * ``"the ratio of A to B exceeds the ratio of C to D"`` -- nested ratio
          (optionally ``... exceeds P percent of the ratio of C to D``); both
          ratios are computed per query and a zero denominator gives no ratio,
          so the bound does not fire for it; equal ratios do not exceed;
        * ``"taking X1, X2, X3 in order, the running total after any ... exceeds
          ... 100 after the first, 250 after the second, 500 after the third"``
          (or ``caps 100/250/500``) -- cumulative thresholds: the running total
          is checked after each step and exceeding ANY step's cap triggers the
          rule; a total exactly at a cap does not exceed it.

        For all three computed-column phrasings the decision the clause states
        ("decide deny if ...") is the one enforced; a clause stating the
        permissive verb ("approve if the ratio ... exceeds ...") is not turned
        into a restriction.

        ``decision_table`` (optional) declares the domain's Decision Table at
        creation -- shorthand for ``create`` followed by :meth:`set_decision_table`
        (same validation, stored as ``applied: "confirmed"``; an invalid table is
        rejected with a 400 and NO domain is created). Without one, the platform
        proposes a table from your data's label column or your description (see
        :meth:`set_decision_table`). ``decision_vocabulary`` is NOT a create
        parameter: passing it is rejected with a 400 -- use ``decision_table``.

        ``create`` ALWAYS creates a new domain. If one with the same name
        already exists the call still succeeds, the response carries a
        ``warning`` naming the existing id, and a :class:`UserWarning` is
        emitted -- repeated runs otherwise accumulate duplicates. For a
        recurring or scheduled job use :meth:`get_or_create`.
        """
        body: dict[str, Any] = {"name": name, "description": description, **kwargs}
        if decision_table is not None:
            body["decision_table"] = decision_table
        result = self._request("POST", "/api/v1/domains", json=body)
        if isinstance(result, dict) and result.get("warning"):
            warnings.warn(result["warning"], UserWarning, stacklevel=2)
        return result

    def get_or_create(self, *, name: str, description: str = "",
                      **kwargs) -> DomainEnsureOut:
        """Return YOUR existing domain named exactly ``name``, or create it.

        Idempotent (``POST /api/v1/domains/ensure``): call it every run and you
        get ONE domain, with a stable ``id``, instead of a new duplicate each
        time. The lookup is by exact name among domains you own (the earliest
        match when legacy duplicates exist); ``description`` and ``visibility`` /
        ``team_id`` apply only when the domain is created. Concurrent callers
        converge on one row.

        The result is the usual domain record plus ``created`` (``True`` when
        this call made it, ``False`` when it was reused). A reused domain keeps
        its existing ontology/status -- check ``status`` before rebuilding::

            dom = api.domains.get_or_create(name="Monthly CPI forecast",
                                            description="...")
            if dom["created"]:
                ...  # first run: upload data, build the ontology
        """
        body: dict[str, Any] = {"name": name, "description": description, **kwargs}
        return self._request("POST", "/api/v1/domains/ensure", json=body)

    ensure = get_or_create

    def set_decision_table(self, domain_id: int, table: DecisionTable) -> DecisionTable:
        """Declare or replace the domain's **Decision Table** (the outcomes a
        decision can take) and mark it ``applied: "confirmed"``.

        The Decision Table is the single source of decision semantics: the labels
        a query serves in ``decision``, their precedence, the outcome when nothing
        fires, and whether each outcome permits the action. Three inputs must agree
        before a platform builds -- your data (mandatory), the domain description,
        and this table. You supply the data; the platform PROPOSES the other two
        from it (``datasets.quality(id)["decision_table"]`` shows the proposal, its
        ``provenance`` and the consistency findings) and you refine either. Call
        this to confirm or edit the table; nothing else needs calling for a
        platform that is happy with the proposed one. ``datasets.upload(...,
        decision_column=...)`` names the label column and seeds the table from its
        distinct values; ``domains.create(decision_table=...)`` is the shorthand
        for create + this call.

        ``table`` is a :class:`~ambertraceai.responses.DecisionTable`::

            api.domains.set_decision_table(domain_id, {
                "mode": "ladder",                    # or "partition"
                "rows": [
                    {"label": "escalate", "order": 3, "permits": False},
                    {"label": "monitor",  "order": 2, "permits": False},
                    {"label": "clear",    "order": 1, "permits": True,
                     "default": True, "values": ["cleared", "ok"]},
                ],
            })

        * ``label`` -- your word, served as written in ``query().decision``;
          opaque to the platform (no synonyms or stemming), unique within the table
          (case-insensitive), not ``"derive"``.
        * ``order`` (ladder) -- precedence among rows that fire; higher wins.
        * ``default`` (ladder) -- exactly one row: the outcome when no rule fires.
        * ``permits`` (ladder) -- may the action proceed. Omitted, it defaults to
          ``order <= order(default row)``; declare it explicitly for a default-deny
          policy.
        * ``values`` -- the cells of your data's decision column that denote this
          row when they differ from the label (e.g. column cells ``approved`` /
          ``denied`` against rows ``permit`` / ``deny``). Exact match; every
          distinct cell must map to exactly one row or the build is refused (409,
          naming each unmapped value).
        * ``mode: "partition"`` -- mutually exclusive cells (a multi-class
          classifier): no ``default`` / ``order`` / ``permits``; zero or several
          cells firing is ``status == "abstain"`` and ``outcome`` / ``permitted``
          are ``None``.

        Returns the stored table (with row ids ``o1``, ``o2``, ..., ``provenance
        == "customer"``, ``applied == "confirmed"``). It is echoed on
        :meth:`get`, ``platforms.status`` and every query. Editing the table (an
        ``order`` or ``permits`` change alone changes every served decision) takes
        effect on the NEXT build: rebuild the ontology and platform. Raises
        :class:`AmbertraceError` (400) naming the offending field on an invalid
        table.

        Migration note (serving): branch on ``permitted`` to switch permit/deny,
        on ``decision`` for label-specific logic, and on ``status`` for
        ``abstain`` / ``indeterminate`` / ``unavailable``.
        """
        return self._request(
            "PUT", f"/api/v1/domains/{domain_id}/decision-table", json=table)

    def get(self, domain_id: int) -> DomainDetail:
        """Return the full domain detail including the ontology.

        ``decision_table`` carries the domain's current Decision Table (with its
        ``provenance`` and ``applied`` state), or ``None`` until one is declared or
        inferred -- see :meth:`set_decision_table`.

        The ``ontology`` dict on the response carries the built rule set and,
        when a stated constraint from the domain description is not encoded by
        any rule, a ``stated_constraint_diagnostics`` list of
        :class:`~ambertraceai.responses.StatedConstraintFinding` dicts.
        This diagnostic is advisory (it never gates the build) and only appears
        when there are unencoded constraints to report.
        """
        return self._request("GET", f"/api/v1/domains/{domain_id}")

    def update(self, domain_id: int, **kwargs) -> DomainOut:
        return self._request("PUT", f"/api/v1/domains/{domain_id}", json=kwargs)

    def delete(self, domain_id: int) -> dict:
        return self._request("DELETE", f"/api/v1/domains/{domain_id}")

    def prune_drafts(self, *, older_than_days: int) -> int:
        """Delete YOUR abandoned draft domains and return how many were reaped
        (``POST /api/v1/domains/prune-drafts``).

        An abandoned draft is a ``draft`` domain created more than
        ``older_than_days`` ago (``0`` = every one) that holds NO dataset and NO
        platform -- an empty shell left by a run that never finished. Anything
        with a dataset or platform, any non-draft domain, and domains you could
        not delete yourself are never touched. Safe to call from a recurring job::

            reaped = api.domains.prune_drafts(older_than_days=30)
        """
        result = self._request("POST", "/api/v1/domains/prune-drafts",
                               json={"older_than_days": older_than_days})
        return int(result["reaped"])

    def build_ontology(self, domain_id: int, *, relations: list[dict] | None = None) -> dict:
        """Build the domain's ontology + rules from its description and data.

        A dataset is REQUIRED: upload data to the domain first (the canonical
        flow is create domain -> upload data -> build_ontology). Rules are
        authored against the real data columns, and every field reference is
        validated to map to a column (or an in-set derived concept) at creation
        time; an unmappable reference fails the build rather than producing a
        rule that can never fire. Calling without a dataset returns HTTP 400.
        Returns a 202 job envelope (an :class:`AttrDict`) carrying a stable
        ``job_id`` -- poll the job until it completes (``api.wait_for_job(
        onto.job_id)``).

        ``relations`` (optional) declares certified RELATIONS for Tier-1
        cross-domain cueing — a decision that depends on whether a related record
        exists, with the join brought INSIDE the proof. Each entry is
        ``{"name": str, "join_key": str, "columns": [{"name": str, "type":
        "string|enum|bool|float|int", "enum_values"?: [...]}]}``. With a relation
        declared, a description clause like *"X when there exists a related
        <name> in the same <join_key> whose <col> is <val>"* is authored as an
        ``existsRelated`` derive rule grounded against the declared relation
        schema. Attached rows are then supplied per query via
        ``platforms.query(..., relations={name: [row, ...]})`` and folded in the
        proof; matched rows surface in ``explanation.relation_provenance``.

        N-class / multi-class classifier. A description that defines N
        MUTUALLY-EXCLUSIVE labels (see example 38) builds a verified **N-class /
        multi-class classifier** -- one derived-outcome rule per label; the built
        platform's ``query`` ``decision`` is the WINNING label. This is the ordinary
        ``domains`` -> ``build_ontology`` -> ``platforms.create(verified_profile=
        True)`` -> ``platforms.query`` path -- there is NO ``multiclass``
        ``model_type`` and it is NOT ``author()`` (that is the permit/deny Agent
        Policy Gate). Phrase each axis with a threshold + an ``otherwise`` clause,
        each label as a conjunction of axis states, and state "classified into
        exactly one" for completeness.

        Decision Table (your decision outcomes). The outcomes a decision can take
        -- e.g. "clear / monitor / escalate", or the N class labels above -- are
        declared in the domain's Decision Table, not guessed from verbs in the
        description: declare it with :meth:`set_decision_table` (or
        ``create(decision_table=...)``), or let the platform propose one from your
        data's label column / your description and read it back on
        ``domains.get(id)["decision_table"]`` and
        ``platforms.status(id)["decision_table"]``. The build is refused (409) when
        a decision-column value maps to no table row; advisory description <->
        table findings come back on ``platforms.status(id)["decision_table_warnings"]``.
        A verified build is also REFUSED (the build job fails with a ``consistency:``
        message naming your description's sentence and witness rows) when the
        description's "otherwise" claim contradicts the decisions the built table
        serves over your ingested rows -- e.g. "approved otherwise" with a ``deny``
        default row -- when the refusal is enabled on your deployment; otherwise,
        the same finding is a ``C9`` ``claim_contradicted`` entry in
        ``decision_table_warnings``. See example ``75_consistency_refusal.py``.
        A query's ``decision`` is always one of the table's labels. The
        ``decision_vocabulary`` fields on ``domains.get`` / ``platforms.status``
        were removed; read ``decision_table`` instead.
        """
        body = {"relations": relations} if relations is not None else None
        return _normalise_envelope(self._request(
            "POST", f"/api/v1/domains/{domain_id}/build-ontology",
            **({"json": body} if body is not None else {})))

    # -- Evaluation config --

    def eval_config(self, domain_id: int) -> dict:
        """The domain's evaluation config (or ``None`` if unset).

        An eval config names the SINGLE domain-level outcome metric a rule
        suggestion / discovery is scored against — so a suggested rule earns its
        place by moving THIS metric, not a generic accuracy proxy. Fields:
        ``target_metric`` (machine-name, e.g. ``"readmission_30d"``), ``direction``
        (``"minimize"`` | ``"maximize"`` | ``"separate"``), ``unit``,
        ``description``, ``significance_threshold_pp`` (min improvement in
        percentage points to count), ``min_positive_fraction``, and an optional
        ``calculation`` block. :meth:`set_eval_config` lists the permitted values
        of every enumerated field."""
        return self._request("GET", f"/api/v1/domains/{domain_id}/eval-config")

    def set_eval_config(self, domain_id: int, *, target_metric: str,
                        direction: str, description: str = "", unit: str = "other",
                        significance_threshold_pp: float | None = None,
                        min_positive_fraction: float | None = None,
                        calculation: dict | None = None, **kwargs) -> dict:
        """Set the domain's evaluation config (see :meth:`eval_config`).

        ``target_metric`` (required) is the outcome metric name — a machine-name
        (``^[a-zA-Z][a-zA-Z0-9_]*$``). ANY such name is accepted: it does NOT have
        to come from :meth:`suggest_eval_config`'s output, and a column straight out
        of your own data is the normal case.

        ``direction`` (required) — one of THREE values:

        - ``"minimize"`` / ``"maximize"`` — a rule earns its place by pushing the
          metric down / up (e.g. minimise ``readmission_30d``, maximise ``roi``).
        - ``"separate"`` — the **forecast / regime** mode. Use it when the target is
          a FORWARD-LOOKING column in your data (e.g. ``fwd_return_1m``, or a 0/1
          ``regime_persists_next_month``), so there is no fixed up/down direction:
          a rule passes if its FIRING **predictively separates** that column
          (a signed effect either way, scored by effect size). Under ``"separate"``
          you may omit ``calculation`` entirely — it auto-defaults to the mean of
          the target column, because the target IS a data column. This is the mode
          for macro / timeseries / regime domains; without it the evaluation gate
          silently skips forecast rules.

        ``unit`` (default ``"other"``) — one of ``"percentage"``, ``"currency"``,
        ``"ratio"``, ``"rate"``, ``"count"``, ``"score"``, ``"other"``. Descriptive
        only; any other string is rejected with 422.

        ``significance_threshold_pp`` is the minimum improvement (percentage points)
        a suggested rule must show to be worth adopting; ``min_positive_fraction``
        (0-1) bounds how often the metric's positive case must occur.

        ``calculation`` (optional) says how the metric is computed from columns:

        - ``{"type": "field_aggregate", "field": <column>, "aggregate": <agg>}`` —
          ``aggregate`` is one of ``"sum"``, ``"mean"``, ``"count"``, ``"median"``,
          ``"max"``, ``"min"``, ``"ratio"`` (default ``"mean"``).
        - ``{"type": "sql_expression", "expression": "<SQL>"}``.
        - ``{"type": "custom", "notes": "<how it is computed>"}`` — ``notes`` is
          REQUIRED for this type.

        A rejection returns 422 naming the offending field and its permitted values
        (in ``error.message``, and in ``error.details`` for server-side validation),
        so read the error rather than guessing. Returns the stored config.

        Example (forecast/regime — see ``examples/47_forecast_regime_eval_config.py``)::

            client.domains.set_eval_config(
                domain_id,
                target_metric="regime_persists_next_month",  # a 0/1 forward column
                direction="separate",
                unit="rate",
                description="Does next month's curve regime match this month's?",
            )
        """
        body: dict[str, Any] = {"target_metric": target_metric,
                                "direction": direction, "description": description,
                                "unit": unit, **kwargs}
        if significance_threshold_pp is not None:
            body["significance_threshold_pp"] = significance_threshold_pp
        if min_positive_fraction is not None:
            body["min_positive_fraction"] = min_positive_fraction
        if calculation is not None:
            body["calculation"] = calculation
        return self._request("PUT", f"/api/v1/domains/{domain_id}/eval-config", json=body)

    def delete_eval_config(self, domain_id: int) -> dict:
        """Remove the domain's evaluation config."""
        return self._request("DELETE", f"/api/v1/domains/{domain_id}/eval-config")

    def suggest_eval_config(self, domain_id: int, *, n_options: int = 3) -> dict:
        """Kick off an async job that SUGGESTS candidate eval configs from the
        domain's data + description.

        **Async contract (same pattern as build_ontology):**

        1. Returns 202 with ``{"job_id": N, "poll": "/api/v1/jobs/N", ...}``.
        2. Poll ``GET /api/v1/jobs/{job_id}`` until ``status == "completed"``.
        3. The completed job's ``result`` carries
           ``{"options": [{target_metric, direction, unit, description, ...}, ...]}``.
        4. Pick one option and commit it via :meth:`set_eval_config`.

        Args:
            domain_id: Domain to suggest for.
            n_options: How many candidate configs to generate (1-5, default 3).
        """
        return self._request("POST", f"/api/v1/domains/{domain_id}/eval-config/suggest",
                             json={"n_options": n_options})

    # -- Rule templates --

    def list_templates(self, domain_id: int) -> list[dict]:
        """List the domain's reusable rule TEMPLATES (parameterised rule shapes a
        suggestor can instantiate). Each is a ``{template_id, name, category,
        condition_field, condition_operator, action_type, ...}`` dict."""
        return self._request("GET", f"/api/v1/domains/{domain_id}/templates")

    def create_template(self, domain_id: int, *, template_id: str, name: str,
                        **kwargs) -> dict:
        """Create a reusable rule template on the domain. ``template_id`` (stable id)
        and ``name`` are required; optional ``category``, ``condition_field``,
        ``condition_operator``, ``action_type`` describe the rule shape."""
        body: dict[str, Any] = {"template_id": template_id, "name": name, **kwargs}
        return self._request("POST", f"/api/v1/domains/{domain_id}/templates", json=body)

    def update_template(self, domain_id: int, template_id: int, **kwargs) -> dict:
        """Update a rule template (pass the fields to change; see
        :meth:`create_template` for the shape)."""
        return self._request("PUT", f"/api/v1/domains/{domain_id}/templates/{template_id}", json=kwargs)

    def delete_template(self, domain_id: int, template_id: int) -> dict:
        """Delete a rule template."""
        return self._request("DELETE", f"/api/v1/domains/{domain_id}/templates/{template_id}")

    def feedback_stats(self, domain_id: int) -> dict:
        return self._request("GET", f"/api/v1/domains/{domain_id}/feedback-stats")


class DatasetResource(_Resource):
    def list(self, *, q: str | None = None, domain_id: int | None = None,
             status: str | None = None, sort: str | None = None,
             limit: int | None = None, offset: int | None = None) -> list[DatasetOut]:
        """List the caller's datasets (one server-side page; default 50, newest first).

        Returns a :class:`PaginatedList` (a ``list`` carrying ``.total`` /
        ``.limit`` / ``.offset``).

        Each item is an :class:`AttrDict` — subscriptable
        (``ds["row_count"]``) and attribute-accessible (``ds.row_count``,
        ``ds.column_count``, ``ds.decision_column``, ``ds.domain_name``) for
        IDE autocomplete.

        Optional server-side filters for large collections: ``q`` --
        case-insensitive substring of name or description; ``domain_id``;
        ``status`` -- comma-separated; ``sort`` -- ``created | name | rows |
        status | updated`` (prefix ``-`` for descending; default ``-created``);
        ``limit`` 1..200 / ``offset`` to walk pages.
        """
        params = {k: v for k, v in (
            ("q", q), ("domain_id", domain_id), ("status", status),
            ("sort", sort), ("limit", limit), ("offset", offset)) if v is not None}
        return _wrap(self._request("GET", "/api/v1/datasets", params=params))

    def get_or_create(self, *, domain_id: int, connector_type: str,
                      config: dict | None = None) -> DatasetEnsureOut:
        """Idempotent :meth:`fetch`: reuse the domain's dataset already fetched
        with this connector + config, else fetch a new one.

        ``POST /api/v1/datasets/ensure``. The lookup is by DESCRIPTOR -- the
        domain, ``connector_type`` and ``config`` (credentials excluded); the
        earliest match wins and failed fetches are ignored. Use it so a recurring
        job does not pile up identical datasets. Returns the dataset record plus
        ``created`` (``False`` when reused). Like :meth:`fetch`, a new async
        fetch returns ``status == "processing"``. Uploads are not covered
        (a file has no descriptor): look up by name with
        ``datasets.list(domain_id=..., q=...)`` before :meth:`upload`.
        """
        body = {"domain_id": domain_id, "connector_type": connector_type,
                "config": config or {}}
        return _wrap(self._request("POST", "/api/v1/datasets/ensure", json=body))

    ensure = get_or_create

    def get(self, dataset_id: int) -> DatasetOut:
        """Fetch one dataset as an :class:`AttrDict`.

        Exposes the ``DatasetOut`` fields the SDK models document —
        ``id``, ``name``, ``domain_id``, ``status``, ``source_type``,
        ``row_count``, ``column_count``, ``decision_column``, ``schema_info``,
        ``description``, ``created_at``, ``updated_at`` — via both ``[...]`` and
        attribute access, so the fields are discoverable without grepping SDK
        source.
        """
        return _wrap(self._request("GET", f"/api/v1/datasets/{dataset_id}"))

    def upload(self, *, domain_id: int, file_path: str, name: str | None = None,
               decision_column: str | None = None) -> DatasetOut:
        """Upload a CSV/data file and ingest it as a dataset on a domain.

        Returns an :class:`AttrDict` carrying the ``DatasetOut`` fields
        (``id``, ``status``, ``row_count``, ``column_count``,
        ``decision_column``, ...) — readable via ``[...]`` (unchanged) or
        attribute access (``ds.row_count``) for discoverability.

        ``decision_column`` — naming a column here also seeds the domain's Decision
        Table from the column's distinct values (see
        :meth:`DomainResource.set_decision_table`): every distinct value must map to
        exactly one table row, by ``label`` or the row's ``values`` -- an unmapped
        value is reported by value in ``datasets.quality(id)["decision_table"]`` and the
        build is refused (409) until it is mapped. Without it the platform proposes the
        label column itself (read the proposal from ``quality``). Naming a column flips the build from
        *features-only* (unsupervised) to **label-supervised**: that column is
        treated as the labelled outcome the platform learns to reach, and
        verdict/decision rule generation is grounded against its observed label
        values rather than inferred from the feature columns alone. Leave it
        unset to build features-only. (See the supervised coverage caveat in
        the platform build diagnostics: a supervised build can leave some
        declared decision classes unreachable — check
        ``generation_diagnostics`` after the build.)

        For a date-indexed panel, the ingest also records a **panel sufficiency**
        summary on ``schema_info["panel_sufficiency"]`` — how many rows survive
        an all-columns-non-null intersection, over what window, and per-column
        first/last non-null dates with a staleness flag. Call
        :meth:`panel_report` for the full report (binding constraint, recovery
        groups) before training.

        Each call CREATES a new dataset on the domain (it never updates or replaces
        one); to reuse an existing dataset, look it up with :meth:`list` first
        (``examples/83_recurring_retrain_lifecycle.py``).
        """
        with open(file_path, "rb") as f:
            files = {"file": (name or file_path.split("/")[-1], f)}
            data = {"domain_id": str(domain_id)}
            if name:
                data["name"] = name
            if decision_column:
                data["decision_column"] = decision_column
            return _wrap(self._request("POST", "/api/v1/datasets/upload", files=files, data=data))

    def fetch(self, *, domain_id: int, connector_type: str, config: dict | None = None) -> DatasetOut:
        """Ingest a dataset from a registered connector.

        Connector types (``connector_type``):

        * **Keyless (public data):** ``yahoo``, ``coinbase``, ``boe``, ``ecb``,
          ``oecd``, ``eurostat``, ``fiscaldata``, ``edgar``, ``worldbank``,
          ``gdelt``, ``sentiment``, ``ons`` (UK ONS timeseries by CDID —
          ``config={"series": ["D7BT", "D7G7"], "dataset": "MM23"}``; find
          CDIDs with ``api.connectors.search(q="UK inflation")``; OGL v3.0),
          ``boe_yield_curves`` (BoE fitted yield curves —
          ``config={"curve_types": ["inflation"], "tenors": [10.0]}``; use
          ``tenors`` to select specific maturities and avoid correlated-tenor
          leakage), ``swap_curves`` (DTCC OIS swap-rate curves —
          ``config={"currencies": ["USD"], "tenors": ["10Y"]}``; ``tenors``
          selects standard tenor buckets).
        * **Bring-your-own-key:** ``fred`` / ``fred_sentiment`` (free FRED key,
          ``config["api_key"]``), ``imf`` (IMF iData subscription key,
          ``config["api_key"]`` = ``Ocp-Apim-Subscription-Key``; set
          ``IMF_API_KEY`` in the env), ``rest`` (custom auth via
          ``config["headers"]``).

        ``config`` carries connector-specific options and any bring-your-own-key
        credentials. See ``api.connectors.list()`` for the full list with
        descriptions and required fields.

        Each call CREATES a new dataset on the domain and WRITES it (a network
        fetch every time); for a recurring job use :meth:`get_or_create` to reuse
        the one already fetched.

        ASYNC (like :meth:`fetch_multi`): the network fetch runs in the
        background, so this returns the dataset record (HTTP 202) with
        ``status == "processing"`` — poll :meth:`get` until ``status == "ready"``
        before building an ontology / platform on it (an unready dataset fails the
        build). ``status == "error"`` means the fetch failed.
        """
        body: dict[str, Any] = {
            "domain_id": domain_id,
            "connector_type": connector_type,
            "config": config or {},
        }
        return self._request("POST", "/api/v1/datasets/fetch", json=body)

    def fetch_multi(self, *, domain_id: int, sources: list[dict],
                    join_on: str = "date", frequency: str | None = None,
                    aggregation: str | None = None,
                    on_missing: dict | None = None,
                    on_stale: dict | None = None,
                    column_roles: dict | None = None,
                    require_coverage: dict | None = None) -> DatasetOut:
        """Fetch from two or more sources and MERGE them into ONE date-aligned
        dataset, so a forecaster can train across sources in a single panel.

        Each call CREATES a new merged dataset on the domain (it WRITES; sources are
        fetched again every time); it never updates an existing dataset.

        ``sources`` is a list of source dicts (at least two). Each source is
        EITHER a connector source ``{"connector_type": ..., "config": {...}}``
        OR an uploaded-dataset source ``{"dataset_id": <int>}``.

        Connector sources fetch from a registered connector (e.g. FRED, BoE).
        Uploaded-dataset sources include an already-uploaded dataset by its ID,
        so you can merge your own BYO data with connector series::

            sources = [
                {"connector_type": "fred", "config": {"series_ids": ["GS10"], ...}},
                {"dataset_id": my_uploaded_dataset.id},
            ]

        The uploaded dataset must be in ``'ready'`` or ``'ingested'`` status and
        belong to the same organisation. The sources are outer-joined on the ``join_on`` index
        column (default ``"date"``); each value column is namespaced by connector
        type to avoid collisions (e.g. ``boe__IUDSOIA``). Set ``frequency``
        (``daily``/``weekly``/``monthly``/``quarterly``/``annual``) with
        ``aggregation`` (``last`` or ``mean``) to resample mixed-cadence sources
        onto a common grid before joining; without it, mixed-frequency sources
        outer-join to a mostly-null table.

        ``on_missing`` -- **missing-value policy** applied after the outer join.
        Controls how NaN cells (from misaligned series or discontinued sources)
        are handled. Accepted shapes:

        * ``None`` / omit: forward-fill (backward-compatible default).
        * ``{"method": "drop"}``: drop rows with any NaN -- no fill at all.
        * ``{"method": "ffill"}``: forward-fill (last observation carried
          forward). Explicit version of the default.
        * ``{"method": "interpolate", "max_gap": N}``: linear interpolation
          for short gaps (up to ``max_gap`` contiguous NaN; default 3). Gaps
          longer than ``max_gap`` are NOT interpolated -- those rows are
          dropped. Prevents a 10-year gap from being silently interpolated.
        * ``{"method": "proxy_splice"}``: forward-fill + back-fill to splice
          proxy series into gaps. Fills ALL NaN, but every filled cell is
          flagged ``modeled_extrapolation: true`` in the **transformation
          manifest** (the values are NOT observed data).
        * ``{"method": "...", "per_column": {col: {"method": ..., "max_gap": ...}}}``
          -- **per-source periodicity override**: mix methods
          within ONE panel, e.g. ``ffill`` for a step-function policy-rate
          series alongside ``interpolate`` for a smooth yield-curve series.
          ``col`` is the POST-NAMESPACE column name (e.g. ``"boe__IUDSOIA"``).
          The named columns use their own method/max_gap; every other value
          column keeps the top-level method. The transformation manifest
          records the ACTUAL per-column method used.

        After the merge completes, the resulting dataset's
        ``schema_info["transformation_manifest"]`` records every
        fill/drop/interpolation: ``[{"column": ..., "method": ...,
        "rows_affected": ..., "modeled_extrapolation": bool}, ...]``.

        Like :meth:`fetch`, this always runs asynchronously (network fetch x N):
        the call returns the dataset record (HTTP 202, ``status == "processing"``)
        -- poll :meth:`get` until ``status == "ready"`` before building on it. See
        ``api.connectors.list()`` for available connectors and their requirements.

        ``on_stale`` -- **staleness policy** applied after the panel sufficiency
        computation. Controls what happens when a column's last non-null
        value lags the panel's last index by more than ``stale_periods`` cadence
        periods (i.e. the column is discontinued/stale). Accepted shapes:

        * ``None`` / omit: warn only (backward-compatible default). Staleness is
          recorded in the panel sufficiency report but does not block.
        * ``{"action": "warn"}``: same as omitting.
        * ``{"action": "error"}``: mark the dataset as error. The error message
          names the stale columns and suggests ``on_stale={"action": "warn"}``
          or ``on_stale={"action": "drop_columns"}``.
        * ``{"action": "drop_columns"}``: drop stale columns from the merged
          frame, re-derive schema, and record the dropped columns as
          ``schema_info["dropped_stale_columns"]``.
        * ``{"action": ..., "stale_periods": N}``: override the default
          threshold (3 cadence periods). A column is flagged stale when its lag
          exceeds ``stale_periods * cadence_days``.

        ``column_roles`` -- **column-role declaration**:
        ``{column: "core"|"auxiliary"}``, POST-NAMESPACE names. Columns not
        listed default to ``"auxiliary"``; the ``join_on`` index column is
        implicitly ``"core"`` regardless of this dict. CORE columns are NEVER
        dropped by ``on_stale={"action": "drop_columns"}`` or
        ``require_coverage`` -- a stale/low-coverage CORE column is a dataset
        error instead of a silent drop. A key naming a column absent from the
        merged panel (after namespacing) is a validation error. Persisted to
        ``schema_info["column_roles"]``; when a prediction config's
        ``core_columns`` is not set explicitly, it is DERIVED from this
        declaration (explicit ``core_columns`` on the config always wins).

        ``require_coverage`` -- **coverage filter**:
        ``{"relative_to": "panel"|"core", "min_pct": N}``. Applied on the raw
        (pre-fill) outer-joined frame, after ``on_stale`` and before
        ``on_missing``: drops AUXILIARY columns whose non-null coverage falls
        below ``min_pct``. ``relative_to="panel"`` (default) measures coverage
        against the total row count; ``"core"`` measures it against the rows
        where every CORE column is non-null. CORE columns are never dropped.
        Dropped columns are recorded in
        ``schema_info["coverage_filter_dropped"]``
        (``[{"column", "coverage_pct", "threshold", "relative_to"}, ...]``).
        Raises a dataset error if every auxiliary column is dropped and
        the surviving core-only panel has no usable rows.

        ALWAYS check :meth:`panel_report` once the dataset is ready. An outer
        join across sources of different vintages means a row survives training
        only where EVERY column is non-null, so a single discontinued series can
        cut a 40-year panel to a few years with no error anywhere. The report
        names the binding-constraint column (and the co-missing GROUPS that no
        single-column check would find), and flags stale series; the same summary
        is persisted on ``schema_info["panel_sufficiency"]``.
        """
        body: dict[str, Any] = {
            "domain_id": domain_id,
            "join_on": join_on,
            "sources": sources,
        }
        if frequency is not None:
            body["frequency"] = frequency
        if aggregation is not None:
            body["aggregation"] = aggregation
        if on_missing is not None:
            body["on_missing"] = on_missing
        if on_stale is not None:
            body["on_stale"] = on_stale
        if column_roles is not None:
            body["column_roles"] = column_roles
        if require_coverage is not None:
            body["require_coverage"] = require_coverage
        return self._request("POST", "/api/v1/datasets/fetch-multi", json=body)

    def quality(self, dataset_id: int) -> QualityReport:
        """The dataset's data-quality report (completeness, uniqueness,
        consistency, recommendations) plus -- on a domain's primary dataset -- a
        ``decision_table`` section: the label column the platform found (or you
        declared with ``upload(decision_column=...)``), the Decision Table that
        applies and the one it PROPOSES from that column (each with ``provenance``
        and, where a field was filled by convention, ``guessed``), a
        ``description_scaffold`` drawn from your schema, and the consistency
        ``checks`` between data, description and table (``blocking`` items such as
        an unmapped decision-column value, ``warnings`` such as a row the
        description never mentions). Read it BEFORE building; refine with
        :meth:`DomainResource.set_decision_table`. See
        :class:`~ambertraceai.responses.QualityReport`."""
        return self._request("GET", f"/api/v1/datasets/{dataset_id}/quality")

    def panel_report(self, dataset_id: int, *, index_column: str | None = None,
                     stale_periods: int = 3) -> dict:
        """Panel SUFFICIENCY report — how much usable data a wide panel really has.

        Broadening a forecast panel can silently and severely REDUCE the usable
        training sample: a row survives only where EVERY column is non-null, so
        one discontinued series truncates decades of history to a few years.
        Call this BEFORE building/training to see the damage and what to cut.

        Returns:

        * ``intersection`` — ``usable_rows`` (rows where every column is
          non-null), ``first_index``/``last_index`` (the surviving window) and
          ``coverage_pct``.
        * ``binding_constraint`` — the single column costing the most rows, with
          ``rows_recovered_if_dropped``, ``usable_rows_if_dropped`` and
          ``last_index_if_dropped``.
        * ``recovery_groups`` — small SETS of columns that go missing TOGETHER.
          When two series die in the same window, dropping either one ALONE
          recovers nothing; only the group does. **This is a heuristic** (each
          entry carries ``heuristic="observed_co_missing_sets"``): candidates are
          the co-missing sets actually OBSERVED as some row's exact missing set,
          not every subset of columns — so the best set to drop may be a SUPERSET
          that never appears on its own. Candidates are scored by their true
          recovery and ranked before the list is truncated.
        * ``tradeoff_curve`` — sparsity-ordered greedy column-drop curve.  At
          each step the column with the MOST nulls is dropped, and
          ``usable_rows`` is recomputed (O(rows x cols) total via suffix-AND).
          Step 0 is the baseline (no drops); subsequent steps each name the
          ``dropped_column`` and the resulting ``usable_rows`` /
          ``usable_first_index`` / ``usable_last_index``.  Each entry carries
          ``heuristic="sparsity_greedy"``.  Use this to see how many rows you
          recover by cutting the N sparsest columns.
        * ``columns`` — per column: ``first_non_null``, ``last_non_null``,
          ``non_null_count``/``null_count``, ``recency_lag_periods``, ``stale``,
          ``rows_recovered_if_dropped``. ``stale_columns`` lists the flagged
          ones — a discontinued or lagging series surfaces here without
          hand-checking hundreds of date ranges.
        * ``caveats`` — READ THESE: ``usable_rows`` is the RAW intersection;
          time-series training removes a further warmup of
          ``horizon + max(lag, rolling window)`` rows on top of it.
        * ``skipped_reason`` — non-null when the report could not be computed
          (no index column, unsupported format). Always present, so an
          uncomputable report can never be mistaken for a clean panel.

        ``index_column`` names the panel index. Leave it unset (the default) to
        auto-detect the first of ``date``/``time``/``timestamp``/``datetime``/
        ``period`` present — the same detection the ingest-time block uses, so
        the two agree on a panel whose index is not literally called ``"date"``.
        Naming a column that is absent returns
        ``skipped_reason="index_column_not_found"`` rather than falling back
        silently. ``stale_periods`` is the staleness threshold in index periods
        (cadence = median index spacing).

        The same summary is persisted at ingest under
        ``dataset["schema_info"]["panel_sufficiency"]``, with the per-column
        freshness fields merged into ``schema_info["columns"]`` — so :meth:`get`
        already shows it without a second call. It is refreshed by
        :meth:`clean` too, so it never describes bytes the clean replaced.
        """
        params: dict[str, Any] = {"stale_periods": stale_periods}
        if index_column is not None:
            params["index_column"] = index_column
        return self._request(
            "GET", f"/api/v1/datasets/{dataset_id}/panel-report", params=params)

    def clean(self, dataset_id: int, *, steps: list[str] | None = None) -> DatasetOut:
        """Clean/normalise a dataset (dedupe, type-coerce, drop-empty, ...).

        ASYNC like :meth:`fetch`: cleaning runs in the background and the dataset
        goes back to ``status == "processing"`` — poll :meth:`get` until
        ``status == "ready"`` before building on the cleaned dataset. ``steps``
        (optional) selects specific cleaning steps; omit for the server defaults.

        Cleaning rewrites the stored file, so the persisted
        ``schema_info["panel_sufficiency"]`` block is recomputed as part of the
        job — it never describes the pre-clean bytes. See :meth:`panel_report`.
        """
        # The endpoint expects a JSON body even though all fields default
        # server-side; send {} (or the chosen steps) so validation passes.
        body: dict[str, Any] = {}
        if steps is not None:
            body["steps"] = steps
        return self._request("POST", f"/api/v1/datasets/{dataset_id}/clean", json=body)

    def derive_column(
        self,
        dataset_id: int,
        *,
        new_column: str,
        left: str,
        op: str,
        right: str,
        drop_source_columns: bool = True,
    ) -> DatasetOut:
        """Derive a new column as a fixed binary arithmetic expression.

        Materialises ``new_column = left <op> right`` INTO the dataset file +
        ``schema_info`` -- the derived column is then usable exactly like any
        other panel column: as ``predictions.create_config(target_field=
        new_column, ...)`` AND as a driver-discovery candidate (auto-included
        by the timeseries feature engine), with NO other API call needed.
        SYNCHRONOUS (pure CPU, no network) -- returns immediately, no polling.

        ``op`` is one of ``"subtract"`` (left-right), ``"add"`` (left+right),
        ``"multiply"`` (left*right), ``"divide"`` (left/right). v1 grammar is
        deliberately minimal: exactly one op over two EXISTING columns -> one
        new column. No scalars, no chaining, no general expression evaluator.

        Data-safety: a row missing EITHER operand yields NaN in
        the derived column -- NEVER filled. ``divide`` maps ``x/0`` (and
        ``0/0``) to NaN, never ``inf``. ``new_column`` colliding with an
        existing column raises (HTTP 409); a ``left``/``right`` that is not an
        existing column raises (HTTP 422).

        ``drop_source_columns`` (default ``True``) drops ``left``/``right``
        from the dataset AFTER computing the derived column. This is the
        RECOMMENDED setting when the derived column is a forecast target:
        leaving the two legs in the panel makes them mechanically-perfect (and
        therefore uninformative) drivers of their own derivation -- e.g. a
        swap-curve slope ``10Y - 2Y`` is a linear function of its own legs, so
        "what explains the slope" would trivially answer "the legs", which is
        exactly the non-answer this capability exists to avoid. Pass
        ``drop_source_columns=False`` to keep both legs in the panel (e.g. if
        you still want them as separate forecast targets too).

        See ``examples/52_swap_curve_slope_forecast.py`` for the full
        fetch_multi -> derive_column -> create_config -> forecast flow, with
        driver discovery running ON the derived slope target.
        """
        body: dict[str, Any] = {
            "new_column": new_column,
            "left": left,
            "op": op,
            "right": right,
            "drop_source_columns": drop_source_columns,
        }
        return self._request("POST", f"/api/v1/datasets/{dataset_id}/derive", json=body)

    @staticmethod
    def _rows_params(rows: int | None, offset: int | None, tail: int | None) -> dict[str, int]:
        return {k: v for k, v in (("rows", rows), ("offset", offset), ("tail", tail))
                if v is not None}

    def preview(self, dataset_id: int, *, rows: int | None = None,
                offset: int | None = None, tail: int | None = None) -> dict:
        """Read rows of a dataset (preview, paginated export, or read-latest).

        Args:
            dataset_id: Dataset to read.
            rows: Page size (server default 50, max 10,000).
            offset: Rows to skip from the start (default 0).
            tail: Return the LAST N rows (max 10,000); overrides ``offset``.

        Returns:
            ``{"columns", "rows", "total_rows", "offset"}``.
        """
        return self._request("GET", f"/api/v1/datasets/{dataset_id}/preview",
                             params=self._rows_params(rows, offset, tail) or None)

    def read_rows(self, dataset_id: int, *, rows: int | None = None,
                  offset: int | None = None, tail: int | None = None) -> dict:
        """Read dataset rows client-side: a paginated raw export or the latest N rows.

        Works for connector-fetched datasets (e.g. swap curves) beyond the
        default preview size. Same endpoint and arguments as ``preview``.
        See ``examples/91_dataset_read_latest.py``.

        Args:
            dataset_id: Dataset to read.
            rows: Page size (max 10,000).
            offset: Rows to skip from the start.
            tail: Return the LAST N rows (max 10,000); overrides ``offset``.

        Returns:
            ``{"columns", "rows", "total_rows", "offset"}``.
        """
        return self.preview(dataset_id, rows=rows, offset=offset, tail=tail)

    def delete(self, dataset_id: int) -> dict:
        return self._request("DELETE", f"/api/v1/datasets/{dataset_id}")


class PlatformResource(_Resource):
    def list(self, *, q: str | None = None, domain_id: int | None = None,
             status: str | None = None, sort: str | None = None,
             limit: int | None = None, offset: int | None = None) -> list[PlatformOut]:
        """List platforms (``GET /api/v1/platforms``), one server-side page.

        Returns a :class:`PaginatedList` (``.total`` is the true count). Each
        item carries ``domain_name`` and ``dataset_ids`` (the datasets it was
        built from). Optional filters: ``q`` -- case-insensitive substring of
        name or description; ``domain_id``; ``status`` -- comma-separated
        (``"active,building"``); ``sort`` -- ``id | name | status | updated |
        created`` (prefix ``-`` for descending; default ``-id``); ``limit``
        1..200 / ``offset``.
        """
        params = {k: v for k, v in (
            ("q", q), ("domain_id", domain_id), ("status", status),
            ("sort", sort), ("limit", limit), ("offset", offset)) if v is not None}
        return self._request("GET", "/api/v1/platforms", params=params)

    def create(self, *, domain_id: int, dataset_id: int | None = None,
               name: str | None = None, **kwargs) -> AttrDict:
        """Create a platform and dispatch its build (async).

        The platform is built from the DOMAIN (its ontology and ALL of its
        datasets). ``dataset_id`` is informational only: it is accepted for
        backward compatibility and NOT sent -- it cannot select a subset. Read
        the datasets a platform was built from on ``platforms.get(id)
        ["dataset_ids"]``.

        Returns an :class:`AttrDict` whose original shape is preserved
        (``result["platform"]["id"]`` / ``result["build_job"]["id"]`` still
        work) AND which is stamped with a normalised, stable ``id`` (the new
        platform's id) and ``job_id`` (the build job's id), so a caller can do::

            result = api.platforms.create(domain_id=1, dataset_id=2)
            api.wait_for_job(result.job_id)        # or result["job_id"]
            api.platforms.query(result.id, query=...)

        without unwrapping ``build_job.job.id`` / ``platform.id`` by hand
        (feature-sdk-dx item 4).

        Verified-profile build kwargs (ride through ``**kwargs``). This is THE way
        to build a VERIFIED platform (a machine-checked proof per query). Pass:

        * ``verified_profile: bool`` -- build with the verified profile ON (every
          answer carries a checked proof; uncertifiable queries are refused).
        * ``verified_min_confidence: float`` -- the fact-gate confidence threshold τ
          (e.g. ``0.85``); a fact below τ is not certified.
        * ``require_confidence: bool`` -- when True, every query ``facts`` value
          MUST be a ``FactWithConfidence`` carrier
          ``{"value": <v>, "confidence": <c>}``; a bare scalar is refused.
          Each carried confidence is gated per fact by τ; the value is also
          emitted as a companion EDB atom ``_aria_confidence__{field}`` so rules can
          reason over observation certainty. See example 50.
        * ``invariant_manifest: list[dict]`` -- named invariants the build must
          satisfy (each ``{"name": str, "kind": ..., ...}``); a violated invariant
          fails the build rather than shipping an unsound platform.
        * ``override_verification_gate: bool`` -- explicitly build even if the
          verification gate flags a concern (use sparingly; audited).
        * ``decision_posture: "fail_closed" | "default_allow"`` -- Decisions
          platforms: what a query that matches NO verdict rule returns. The
          default ``"fail_closed"`` serves the decision table's DECLARED DEFAULT
          row as a decided outcome; ``status == "abstain"`` (``decision`` None,
          ``permitted`` False) is served only when the table declares no default
          row or a safety condition fired. ``"default_allow"`` is no longer
          required to serve a declared default. Example ``74_decision_posture.py``.
        * ``scored_determinations: dict`` -- OPEN-TEXTURED SCORED DETERMINATIONS
          (flag-gated, default OFF). For an OPEN-TEXTURED predicate that bright-line
          rules cannot decide (compatibility / reasonableness / materiality /
          good-faith), the platform's OWN runtime LLM is given rich doctrine + the
          situation TEXT and returns a *calibrated probability* the predicate holds,
          admitted as a confidence-carrying fact subject to τ
          (``verified_min_confidence``): ``p >= τ`` supports a permit;
          ``p < τ`` OR an abstain / out-of-distribution / high scoring
          dispersion determination admits NO fact and routes to ``escalate`` (never
          a permit -- deductive-first, deny-on-failure). The score is SERVER-COMPUTED
          from the text (a caller cannot hand-set it). Shape::

              scored_determinations={
                "enabled": True,
                "determinations": [{
                  "head": "compatibility_established",   # the derived-head field
                  "question": "Is the PROPOSED USE compatible with ...?",
                  "doctrine": "<the legal / domain doctrine -- the tuning surface>",
                  "situation_fields": {                  # prompt label -> request field
                    "ORIGINAL COLLECTION PURPOSE": "collection_purpose",
                    "PROPOSED USE": "stated_purpose"},
                  "dispersion_escalate": 0.15            # optional escalate threshold
                }]}

          The head fact then feeds your ordinary rules (e.g.
          ``permit when compatibility_established``; an ``escalate`` rule keyed on
          its absence catches the sub-τ / uncertified case). See example 41. Its
          guarantee is EMPIRICAL (calibration-in-regime + coherent-input +
          deny-on-failure-OOD) -- honestly WEAKER than the deductive kernel proofs.

        Example::

            api.platforms.create(domain_id=1, dataset_id=2, verified_profile=True,
                                  verified_min_confidence=0.85)

        (These are also settable post-hoc via :meth:`update`; see examples 10/11/14.)
        For an N-class / MULTI-CLASS classifier, build a verified platform this way
        over a domain whose description declares N mutually-exclusive labels -- see
        :meth:`DomainResource.build_ontology` and example 38 (it is NOT ``author()``).
        """
        body: dict[str, Any] = {"domain_id": domain_id, **kwargs}
        if name:
            body["name"] = name
        return _normalise_envelope(self._request("POST", "/api/v1/platforms", json=body))

    def get(self, platform_id: int) -> PlatformOut:
        return self._request("GET", f"/api/v1/platforms/{platform_id}")

    def build_quality(self, platform_id: int) -> BuildQuality | None:
        """The platform's persisted build-quality block, or ``None`` if it has
        not been built yet.

        The block is the customer-facing summary of the build's STRUCTURAL
        health — the honest, label-free substitute for an accuracy number,
        which can't transfer to your domain. Shape::

            {"status": "ok" | "warnings" | "needs_review",
             "checks": [{"id": str,
                         "severity": "blocking" | "warning" | "info",
                         "ok": bool, "detail": str, "items": [str, ...]}, ...]}

        ``status`` is ``needs_review`` whenever any *blocking* check fails — the
        platform cannot reach a declared decision class, or
        it has no restrictive (deny / block) decision and so permits everything.
        Use :meth:`blocking_checks` to get just the failing blocking checks, or
        read ``build_quality`` straight off the build job result (see
        :meth:`AmbertraceAPI.wait_for_job`)."""
        platform = self.get(platform_id)
        return platform.get("build_quality")

    def blocking_checks(self, platform_id: int) -> list[BuildQualityCheck]:
        """The FAILING blocking checks for a built platform — empty when the
        build has no blocking problems (or has not been built). Each item is a
        check dict from :meth:`build_quality`."""
        bq = self.build_quality(platform_id)
        if not isinstance(bq, dict):
            return []
        return [
            c for c in (bq.get("checks") or [])
            if isinstance(c, dict)
            and c.get("severity") == "blocking" and not c.get("ok")
        ]

    def delete(self, platform_id: int) -> dict:
        return self._request("DELETE", f"/api/v1/platforms/{platform_id}")

    def status(self, platform_id: int) -> PlatformStatusOut:
        """The platform's build status plus the **Decision Table** it was built
        with (``decision_table``: rows, ``provenance``, ``applied`` -- ``None``
        and ``decision_table_note == "no decisions declared"`` for a platform that
        decides nothing), and the advisory consistency findings recorded at build
        (``decision_table_warnings``, C4 first; a ``C9`` ``claim_contradicted`` entry
        -- the description's "otherwise" claim contradicts the served decisions, with
        ``sentence`` + ``witnesses`` -- appears when the build was not refused; see
        example ``75_consistency_refusal.py``; a ``C4`` ``ambiguous_otherwise`` entry is a
        non-blocking advisory -- ``sentence``, the gate's ``interpretation`` and a
        ``rephrase`` -- for an ambiguous "otherwise"). ``decision_vocabulary`` was
        removed: read ``decision_table``."""
        return self._request("GET", f"/api/v1/platforms/{platform_id}/status")

    def query(self, platform_id: int, *, query: str, explain: bool = True,
              facts: dict | None = None,
              # {role: {"model_id", "as_of", "mode": "fatal"|"non_fatal"}}
              predictions: dict[str, dict[str, str | None]] | None = None,
              relations: dict[str, list[dict]] | None = None,
              top_k: int = 10,
              projection: list[str] | None = None,
              **kwargs) -> QueryResult:
        """Query a platform; returns ``{answer, decision, outcome, permitted,
        status, explanation, ...}``.

        On a platform with a Decision Table (``domains.set_decision_table``):
        ``decision`` is always one of the table's labels as written; ``outcome`` is
        ``"permit"`` iff the deciding row ``permits`` else ``"deny"`` and
        ``permitted`` is ``outcome == "permit"`` (both ``None`` in partition mode or
        when nothing was decided); ``status`` is ``"decided"`` | ``"abstain"`` |
        ``"indeterminate"`` | ``"unavailable"`` (``status`` is served once the
        decision-table query path ships -- ``None``/absent on an older server).
        Branch on ``permitted`` to switch permit/deny, on ``decision`` for
        label-specific logic, on ``status`` for abstain / indeterminate /
        unavailable (``abstain`` is a status, never a ``decision`` string).

        ``facts`` (``{field: scalar | {"value": v, "confidence": c}}``) is the
        FOCAL row.  Each value is EITHER a bare scalar (confidence 1.0,
        backward-compatible) OR a ``FactWithConfidence`` carrier
        ``{"value": <v>, "confidence": <c>}`` that states per-observation
        confidence explicitly.

        **Per-fact confidence** (requires ``require_confidence=True`` in
        ``neural_config``): every fact MUST be a carrier; a bare scalar is
        REFUSED.  Each carried confidence is gated independently per fact
        against ``verified_min_confidence`` (tau); if ANY fact is sub-tau the
        whole decision is refused.  The confidence value is also emitted as a
        companion EDB atom ``_aria_confidence__{field}`` (float [0, 1]) so rules
        can reason over observation certainty.

        On a verified platform these ARE the certified EDB — each is certified
        through the fact gate (declared in the domain schema, in-domain,
        ground); neural retrieval is not consulted for the fact base, so a
        fully-specified request decides deterministically.

        ``predictions`` (``{role: {"model_id": str, "as_of": str|None,
        "mode": "fatal"|"non_fatal"}}``) is the native, DENY-ON-FAILURE
        Prediction -> Decision fan-in: reference one or more
        VERIFIED forecasts this org (org+owner-scoped) already produced +
        persisted, by ``model_id`` + alignment ``as_of`` — and the platform folds
        each referenced forecast's CERTIFIED fields into the decision's certified
        EDB for you. PREFER this over passing a forecast number in ``facts`` (see
        the by-reference contract below).

        BY REFERENCE, never by value. You supply only the reference
        (``model_id``/``as_of``); the platform fetches the stored
        ``prediction_record`` and admits ONLY its certified fields keyed
        ``<role>.<field>``: ``<role>.value`` (the LEVEL-space point forecast),
        ``<role>.probability`` (ONLY if the record's probability certified), and a
        ``<role>.fired.<signal>`` boolean per fired driver signal. A rule reading
        ``<role>.value`` / ``<role>.probability`` then decides over TRUSTED facts.
        The caller never supplies the forecast value — that is the safety property:
        the forecast's certificate certifies its INPUT ROW, not that the emitted
        value follows, so the platform (not the caller) is the source of the number.

        DENY-ON-FAILURE (the escalate-safe contract). A reference that is (a) missing /
        out-of-scope, (b) whose forecast is not ``proof_checked``, (c) whose stored
        ``as_of`` != the requested ``as_of``, or (d — for the probability fact only)
        whose probability was not certified, admits NO affected fact. A forecast is
        ``proof_checked`` / ``probability_certified`` only when it was produced with
        a certified in-domain input and an in-regime calibration
        (``symbolic_forecast(verified=True)``) — so a forecast whose input row or
        probability did not clear the model's confidence threshold is stamped
        NOT-certified AT PRODUCTION TIME and therefore admits no fact here. With the
        fact absent, a rule reading ``<role>.<field>`` cannot fire a certified
        permit, so the decision ABSTAINS (``status == "abstain"``) — a policy that has an ``escalate`` /
        ``refer`` fallback routes there rather than approving on an uncertified or
        low-confidence forecast. The response's ``proof_checked`` is True IFF the
        decision certifies AND every referenced prediction was found + aligned +
        certified. Verified platforms only. The PRODUCING method is
        :meth:`PredictionResource.symbolic_forecast` — name + ``as_of``-stamp the
        record there (``prediction_name`` / ``prediction_model_id`` / ``as_of``) so
        it is addressable here.

        PER-REFERENCE ``mode`` — graceful escalate vs. a hard refusal. Each
        reference may carry ``"mode"``:

        * ``"fatal"`` (the DEFAULT — omit ``mode`` to get it) — a reference that
          fails the gate refuses the WHOLE query (HTTP 503, no decision). This
          is the strict composition above; every existing caller keeps it.
        * ``"non_fatal"`` — a reference that fails the gate admits NO fact (as
          always) but the query PROCEEDS and decides over what remains, so a
          lower-precedence ``escalate`` / ``deny`` rule can fire on the ABSENCE of
          the basis and return a certified ``200`` (e.g. "if the referenced
          determination isn't certified, escalate to a human" instead of 503-ing).

        ``non_fatal`` does NOT relax the safety guarantee. A permit still can never
        rest on the absence of an uncertified reference: the verified kernel's
        permit-guard DROPS any permit whose firing depends — directly or
        through a derive chain — on a negation-as-failure over an uncertified key
        (e.g. ``permit when compatibility ne "incompatible"`` over an uncertified
        ``compatibility`` can NOT certify). A missing basis is BLOCKING for any
        permit but AVAILABLE-AS-ABSENCE for an explicit escalate/deny fallback. The
        uncertified reference and any guarded-out permit are surfaced in
        ``explanation["rejected_facts"]`` and ``explanation["graceful_escalate"]``
        (``{uncertified_roles, permits_dropped}``) so the escalate is explainable.
        The only thing ``non_fatal`` buys is "route the absence to my escalate/deny
        rule instead of 503."

        Example (graceful escalate on an uncertified reference)::

            api.platforms.query(
                records_pid,
                query="Decide the records disclosure.",
                facts={"routine_use_claimed": True},
                predictions={"compatibility":
                             {"model_id": "compat_score", "as_of": "2026-06-30",
                              "mode": "non_fatal"}},
            )
            # if `compatibility` is missing / uncertified / mis-aligned, the query
            # does NOT 503: the permit that would rest on its absence is guarded out
            # and the `escalate when routine_use_unverified` fallback certifies a
            # 200 escalate; the uncertified reference is in explanation.rejected_facts.

        Example (native by-reference fan-in — no caller-supplied forecast value)::

            api.platforms.query(
                loan_pid,
                query="What is the lending decision?",
                facts={"credit_score": 700, "debt_to_income_ratio": 0.30},
                predictions={"forecast_credit_spread":
                             {"model_id": "ig_spread", "as_of": "2026-06-30"}},
            )
            # a rule reading `forecast_credit_spread.value` decides over the
            # platform-produced, certified forecast — if that forecast is missing /
            # uncertified / mis-aligned the fact is absent and the decision abstains.

        ``top_k`` (default 10, 1..50) bounds how many neural-evidence items the
        retrieval layer returns for the answer narrative. It does NOT affect the
        certified fact base on a fully-specified verified query (``facts`` /
        ``predictions`` are the EDB); tune it only for the narrative / non-verified
        retrieval breadth.

        ``relations`` (``{relation_name: [ {column: scalar}, ... ]}``) attaches
        RELATED FACTS alongside ``facts`` so the verified kernel can bring a
        relational / cross-domain join INSIDE the proof (Tier-1
        cross-domain cueing). A ``derive`` rule whose condition is an aggregate
        (``count``/``sum``) or an existential (``existsRelated``) leaf folds over
        the certified related rows — joined on the declared join key — and its
        derived flag feeds the decision. Every row is certified per-cell at the
        platform's confidence threshold; if ANY row is rejected the whole query
        is refused (no decision over a partial relation). When an existential
        cue fires, the matched related rows are surfaced in
        ``explanation["relation_provenance"][<derived_field>] =
        {relation, matched, min_count, count}`` (audit-only; never affects the
        decision). Verified platforms only.

        Example (bring a cross-domain join inside the proof)::

            api.platforms.query(
                pid,
                query="Triage this track.",
                facts={"identification": "unidentified", "grid_square": "G3"},
                relations={"maritime_track": [
                    {"grid_square": "G3", "zone_status": "exclusion_breach",
                     "ais_corroborated": True},
                ]},
            )
            # the platform's existsRelated rule ("maritime-cued when there exists a
            # related maritime_track in the same grid_square whose zone_status is
            # exclusion_breach and ais_corroborated is true") derives the cue from
            # the attached rows — no pre-joined boolean in `facts`.

        ``projection`` (``list[str] | None``, default ``None``) — compact mode
        When supplied, ONLY the listed top-level response field names
        (e.g. ``["decision", "proof_checked"]``) PLUS the always-present anchors
        (``platform_id``, ``query``) are included in the response; all other
        fields are omitted. Use this for high-throughput callers (verifiers,
        batch scorers) that need only the decision / proof surface and want to
        avoid transferring the full explanation payload. ``None`` (default)
        returns the full response — existing callers are unaffected.

        Also available on :meth:`query_batch` (per-item and batch-level).

        Dense-reward / audit consumers (e.g. ``ambertrace-alignment``): when
        ``explain`` is True the ``explanation`` is a DOCUMENTED, VERSIONED trace
        (typed as :class:`~ambertraceai.QueryExplanation`) you can compute a
        partial-credit reward from without reverse-engineering the response:

        * ``explanation["schema_version"]`` (int) — pin/validate against it
          (currently 1; bumped on any breaking shape change).
        * ``explanation["symbolic_trace"]["rules"]`` — the per-criterion firing
          list (typed :class:`~ambertraceai.RuleFiring`). BOTH fired and unfired
          rules are listed. Per rule: ``rule_name`` (stable id), ``fired`` (on a
          VERIFIED platform this reflects the trusted kernel's CERTIFIED firing
          set, reconciled against ``proof.firings``, not a self-report),
          ``rule_type``, ``action_type``, ``required`` (True for a hard
          obligation — a ``require`` leaf or a deny-family verdict — vs a
          supporting/informational rule), and ``explanation``.
        * ``explanation["certified_facts"]`` / ``["certified_fact_summary"]`` —
          the accepted-fact records + counts (fact provenance for a
          rejected-fact penalty); ``["rejected_facts"]`` for what was bounced.
        * ``explanation["confidence"]`` / ``["proof"]`` — fused confidence and the
          machine-checked derivation certificate. ``proof["inputs"]`` /
          ``proof["facts"]`` also carry the platform's materialised derived
          columns, under deterministic names: a combined-total sum is
          ``<col1>_<col2>_total`` (e.g. ``monthly_payment_exposure_total``) and
          a ratio is ``<num>_to_<den>_ratio``.

        ``proof_checked`` guarantee: on a VERIFIED platform a 200 always carries
        ``proof_checked`` True (an uncertifiable verified query is refused with
        HTTP 503 — it never returns ``proof_checked`` False); on a NON-verified
        platform ``proof_checked`` is ``None``. Treat absent/``None``/``False`` as
        "not certified" (deny-on-failure).

        Example (dense reward)::

            res = api.platforms.query(pid, query="Classify this variant: ...",
                                      facts={"pvs1": True, "pm2": True},
                                      explain=True)
            for r in res["explanation"]["symbolic_trace"]["rules"]:
                # r == {"rule_name": "pvs1_rule", "fired": True,
                #       "required": True, "rule_type": "constraint", ...}
                ...

        **Org-capability gating.** This endpoint requires the ``query``
        capability to be enabled for the caller's organisation. If the
        capability is disabled, the endpoint returns HTTP 403 with error code
        ``capability_disabled`` and a top-level ``capability`` field naming the
        gated capability (``"query"``). Discover your org's effective set via
        ``GET /api/v1/capabilities`` (user-scoped / session callers only;
        platform-scoped keys receive 403 ``forbidden`` on that endpoint --
        have an org administrator communicate the capability set, or use a
        user-scoped key for discovery).

        **Data redistribution gating.** If the platform's datasets include
        data sourced from a connector whose licence does not permit
        redistribution, the endpoint returns HTTP 403 with error code
        ``forbidden``. This prevents silently re-serving licensed data
        downstream. Check the connector's ``redistributable`` field via
        ``list_connectors()`` to determine which sources are permitted.
        """
        body: dict[str, Any] = {"query": query, "explain": explain,
                                "top_k": top_k, **kwargs}
        if facts is not None:
            body["facts"] = facts
        if predictions is not None:
            body["predictions"] = predictions
        if relations is not None:
            body["relations"] = relations
        if projection is not None:
            body["projection"] = projection
        return self._request("POST", f"/api/v1/platforms/{platform_id}/query", json=body)

    def query_batch(
        self,
        platform_id: int,
        *,
        queries: list[dict[str, Any]],
        projection: list[str] | None = None,
    ) -> dict:
        """Execute N queries against a single platform in one call.

        Each item in *queries* is a dict with the same keys as the single-query
        method (``query``, ``explain``, ``top_k``, ``facts``, ``predictions``,
        ``relations``, ``projection``).  A failure in one item produces a
        per-item error object (``status: "error"``), never a batch-level
        failure.  Results are returned in the same order as *queries*.

        *projection* is a batch-level default list of top-level response field
        names to include (e.g. ``["decision", "proof_checked"]``).  Each item
        may override with its own ``projection``.  ``None`` (default) returns
        the full response for every item.

        Returns ``{platform_id, results: [{index, status, data?, error?}, ...]}``.

        Maximum 10 queries per batch.

        Example::

            results = api.platforms.query_batch(
                pid,
                queries=[
                    {"query": "Classify A", "facts": {"score": 700}},
                    {"query": "Classify B", "facts": {"score": 400}},
                ],
                projection=["decision", "proof_checked"],
            )
            for item in results["results"]:
                if item["status"] == "ok":
                    print(item["data"]["decision"])
                else:
                    print(f"item {item['index']} failed: {item['error']}")
        """
        body: dict[str, Any] = {"queries": queries}
        if projection is not None:
            body["projection"] = projection
        return self._request(
            "POST", f"/api/v1/platforms/{platform_id}/query-batch", json=body,
        )

    def verify_property(
        self,
        platform_id: int,
        *,
        property: str,
        space: dict[str, Any],
        wait: bool = True,
        timeout: float = 300.0,
        poll_interval: float = 5.0,
    ) -> VerifyPropertyResult:
        """Certified search: prove a UNIVERSAL property over a finite space (async job).

        The search runs as an async background job (it can take tens of seconds):
        ``POST .../verify-property`` returns 202 ``{"job_id", "poll", ...}``. By DEFAULT (``wait=True``) this method polls
        ``GET /api/v1/jobs/{job_id}`` every ``poll_interval`` seconds (default 5) until
        the job completes and returns the verdict as ONE blocking call -- raising
        :class:`AmbertraceError` if the job fails and :class:`TimeoutError` after
        ``timeout`` seconds. Pass ``wait=False`` for the raw 202 envelope and poll the
        job yourself (``api.wait_for_job``). Job polling needs a user-scoped key or a
        session (a platform-scoped key can start the job but not poll it).

        ``query`` certifies ONE input ("for THIS fact base the decision is X").
        ``verify_property`` certifies a MECHANISM universally ("for EVERY profile and
        EVERY deviation ...") and returns exactly one of:

        * ``result == "HOLDS"`` -- the property holds for every member of the space,
          a machine-checked exhaustive verdict
          (``certified == "exhaustive"``; ``search.space_size`` is |S|, the product of
          your declared domain sizes; ``search.complete`` is True);
        * ``result == "VIOLATED"`` -- a certified counterexample: ``witness`` is a
          concrete member that breaks the property, independently re-certified
          (``certified == "witness"``);
        * ``result == "ABSTAIN"`` -- no verdict, with a ``reason``: the space is
          larger than your ``bound`` or than the platform ceiling, the time budget
          ran out, or the request is outside the library. ABSTAIN is never a pass.

        ``result``, ``certified``, ``proof_checked``, ``proof_summary`` and ``search``
        always name the same verdict; ``proof_checked`` is the authoritative flag
        (false on every ABSTAIN). The returned ``answer`` is a one-line rendering of
        those same fields.

        ``property`` is one of:

        * ``"nash_equilibrium"`` / ``"dominant_strategy"`` / ``"best_response"`` /
          ``"pareto_optimal"`` / ``"pareto_dominated"`` -- CUSTOM NORMAL-FORM GAME
          properties over a game you declare in ``space["game"]`` (2-6 players, finite
          action sets, an explicit payoff table, at most 1024 profiles; a SYMMETRIC game
          -- identical action sets, symmetric table -- may have up to 30 players and
          131072 profiles and is searched over sorted action multisets):
          ``{"players": [["U","M","D"], ["L","R"]], "payoffs": [{"actions": ["U","L"],
          "utilities": [2, 1]}, ...]}`` (one row per profile; a cell may be an integer or
          ``{"param": name, "mul": 1, "add": 0}`` resolved from ``game["parameters"]``, where a
          parameter is an integer or a certified-output reference ``{"source_type":
          "prediction" | "verify_property", "source_id": N, "field": ..., "mul", "add"}``
          that the server resolves from a proof-checked record in your organisation and
          reports in ``inherited_provenance``).
          Claim arguments in ``space``: ``profile`` (nash_equilibrium / pareto_*; ``pareto_dominated`` is the dual of
          ``pareto_optimal``: HOLDS = a dominating profile exists, returned as ``witness``;
          VIOLATED = none does, certified exhaustively),
          ``player`` + ``action`` [+ ``strict``] (dominant_strategy), ``player`` +
          ``action`` + ``opponent_profile`` (best_response). ``VIOLATED`` returns the
          profitable deviation (or, for Pareto, the dominating profile) in ``witness`` and
          every player's payoff at both profiles in ``witness_recertification``;
          ``resolved_payoffs`` echoes the table that was decided. A game or claim outside
          the shape is an ``ABSTAIN`` with a named ``reason`` (``game_too_large``, ``asymmetric_games_limited_to_6_players``,
          ``payoff_table_incomplete``, ``over_bound`` ...). See example 77.
        * ``"exactly_one_verdict"`` -- REGIME-GRID TOTALITY + EXCLUSIVITY of THIS
          platform's own active decision rules: for every cell of a grid you declare,
          EXACTLY ONE verdict derives. ``space`` = ``{"variables": [{"field": "priced",
          "domain": ["neg","zero","pos"]}, ...], "bound": N}``. ``VIOLATED`` returns
          the uncovered (no verdict) or double-covered (several verdicts) cell in
          ``witness`` and ``witness_detail`` (``cell``, ``verdicts``, ``coverage``).
          A rule leaf that is not a scalar test on a declared grid field (aggregate,
          temporal, graph, relational ...) makes the call ``ABSTAIN``
          (``condition_out_of_fragment`` / ``field_outside_grid``) -- never a guess.
          See example 70.
        * ``"strategy_proof"`` -- no agent can profit from misreporting.
          ``space`` (all keys required):

        * ``mechanism`` -- ``"plurality"`` (3-5 alternatives; ties break in
          ``domain`` order), ``"majority"`` (exactly 2 alternatives, tie -> first),
          ``"vickrey"`` (2 bidders, second-price) or ``"first_price"`` (2 bidders,
          first-price -- a manipulable control);
        * ``agents`` -- number of voters / bidders;
        * ``domain`` -- plurality / majority: the alternatives, e.g. ``["A","B","C"]``;
          vickrey / first_price: the discrete bid grid, e.g. ``[0, 1, 2, 3]``
          (distinct non-negative ints, at most 10);
        * ``bound`` -- the largest |S| you accept (a larger space is an ABSTAIN).

        The space is every agent's type x which agent deviates x its misreport, so
        |S| for 3-candidate plurality with 3 voters is (3!)^3 x 3 x 3 = 1944 (for
        ``exactly_one_verdict`` it is the product of your grid's domain sizes). The
        platform scopes access and audit; for ``strategy_proof`` the mechanism is
        declared in ``space``, for ``exactly_one_verdict`` the rules are the platform's.
        This is the certified-search capability: reachable through this dedicated
        method (``POST /api/v1/platforms/{id}/verify-property``), see example 69.
        Requires the ``query`` capability (403 ``capability_disabled`` otherwise).

        .. code-block:: python

            res = api.platforms.verify_property(
                pid, property="strategy_proof",
                space={"mechanism": "plurality", "agents": 3,
                       "domain": ["A", "B", "C"], "bound": 2000})
            print(res.answer)             # VIOLATED ... certified witness ...
            if res.result == "VIOLATED":
                print(res.witness)        # the manipulation: types, agent, misreport

            res = api.platforms.verify_property(
                pid, property="exactly_one_verdict",
                space={"variables": [{"field": "priced", "domain": ["neg", "zero", "pos"]},
                                     {"field": "reaction", "domain": ["hawk", "dove"]}],
                       "bound": 6})
            if res.result == "VIOLATED":
                print(res.witness_detail)  # {'cell': {...}, 'verdicts': [], 'coverage': 'uncovered'}
        """
        body: dict[str, Any] = {"property": property, "space": space}
        resp = self._request(
            "POST", f"/api/v1/platforms/{platform_id}/verify-property", json=body)
        if not wait:
            return resp
        job_id = resp.get("job_id") if isinstance(resp, dict) else None
        if job_id is None:
            return _stamp_property_answer(resp)
        result = self._await_job(
            job_id, what=f"verify_property on platform {platform_id}",
            timeout=timeout, poll_interval=poll_interval)
        return _stamp_property_answer(result)

    def suggest_rules(self, platform_id: int, *, max_suggestions: int = 5) -> dict:
        return self._request("POST", f"/api/v1/platforms/{platform_id}/suggest-rules", json={"max_suggestions": max_suggestions})

    def list_suggestions(self, platform_id: int) -> list[dict]:
        return self._request("GET", f"/api/v1/platforms/{platform_id}/suggestions")

    def approve_suggestion(self, platform_id: int, suggestion_id: int, *,
                           reason: str | None = None) -> dict:
        body: dict[str, Any] = {}
        if reason is not None:
            body["reason"] = reason
        return self._request("POST", f"/api/v1/platforms/{platform_id}/suggestions/{suggestion_id}/approve",
                             json=body)

    def reject_suggestion(self, platform_id: int, suggestion_id: int, *,
                          reason: str | None = None) -> dict:
        body: dict[str, Any] = {}
        if reason is not None:
            body["reason"] = reason
        return self._request("POST", f"/api/v1/platforms/{platform_id}/suggestions/{suggestion_id}/reject",
                             json=body)

    def update(self, platform_id: int, **kwargs) -> dict:
        """Update a platform's verified-profile settings.

        Accepted fields: ``verified_profile``, ``verified_min_confidence``,
        ``invariant_manifest``.  Enabling the verified profile re-validates
        existing active rules and may raise :class:`AmbertraceError` (409).
        """
        return self._request("PATCH", f"/api/v1/platforms/{platform_id}", json=kwargs)

    def graph(self, platform_id: int) -> dict:
        return self._request("GET", f"/api/v1/platforms/{platform_id}/graph")

    def rule_impact(self, platform_id: int, *, rule_name: str) -> dict:
        """Impact analysis: which live decisions depend on this rule?

        The rule is identified by **name** (not by numeric rule ID). This
        matches the ``rule_edit_gate`` convention used by the verified rule
        engine, where rules are keyed by name within a platform. Note that
        :meth:`update_rule` and :meth:`delete_rule` take a numeric
        ``rule_id`` -- the ``rule_name`` here is the ``name`` field of the
        rule object those methods operate on.

        Returns a dict with ``rule_name``, ``decisions`` (list of decision
        nodes with properties including ``audit_log_id``, ``proof_checked``,
        ``query``), and ``total`` (count).

        Decision nodes are materialized incrementally as queries are made
        against the platform. A newly built platform will have no decision
        nodes until its first query.

        .. code-block:: python

            impact = api.platforms.rule_impact(pid, rule_name="income_check")
            print(f"{impact['total']} decisions depend on this rule")
            for d in impact["decisions"]:
                print(f"  - {d['label']} (proof_checked={d['properties']['proof_checked']})")
        """
        return self._request(
            "GET", f"/api/v1/platforms/{platform_id}/graph/rule-impact",
            params={"rule_name": rule_name},
        )

    def decision_provenance(self, platform_id: int, decision_node_uuid: str) -> dict:
        """Audit navigation: provenance subtree for a decision.

        Returns the decision node and all nodes it derived from (rules,
        datasets, forecasts) via ``derived_from`` edges. Used for compliance
        review and audit navigation.

        The ``decision_node_uuid`` is the ``node_uuid`` of a decision node
        in the platform's knowledge graph. Decision nodes are created
        automatically when queries are made; use :meth:`graph` with
        ``node_type='decision'`` to list them.

        .. code-block:: python

            prov = api.platforms.decision_provenance(pid, "abc-uuid-123")
            print(f"Decision: {prov['decision']['label']}")
            for item in prov["provenance"]:
                print(f"  <- {item['relation_type']}: {item['node']['label']}")
        """
        return self._request(
            "GET", f"/api/v1/platforms/{platform_id}/graph/provenance/{decision_node_uuid}",
        )

    # -- Rules CRUD --

    def list_rules(self, platform_id: int, *, include_inactive: bool = False) -> list[dict]:
        params = {"include_inactive": "true"} if include_inactive else {}
        return self._request("GET", f"/api/v1/platforms/{platform_id}/rules", params=params)

    def create_rule(self, platform_id: int, *, name: str, condition: dict,
                    action: dict, description: str | None = None,
                    is_active: bool = True, priority: int | None = None) -> dict:
        """Create a symbolic rule on a platform.

        Every input-field reference in ``condition`` is validated against the
        domain's dataset columns (data-driven ontology §2.3): a reference that
        maps to no real column (or in-set derived concept) is rejected with
        :class:`AmbertraceError` (HTTP 400, ``code == "schema_conflict"``) — the
        error's :attr:`~AmbertraceError.schema_reconciliation` /
        :attr:`~AmbertraceError.unmappable_fields` name the offending field(s),
        and the rule is NOT created. If the rule references fields but the
        domain has no dataset attached, the error code is ``data_required``.

        On success the returned rule carries a ``schema_reconciliation`` report
        (``{status: 'ok', augmented: [{rule, from, to}], conflicts: []}``)
        listing how each field reference mapped to a real column.
        """
        body: dict[str, Any] = {
            "name": name, "condition": condition, "action": action,
            "is_active": is_active,
        }
        if description is not None:
            body["description"] = description
        if priority is not None:
            body["priority"] = priority
        return self._request("POST", f"/api/v1/platforms/{platform_id}/rules", json=body)

    def update_rule(self, platform_id: int, rule_id: int, **kwargs) -> dict:
        """Patch a rule's fields (only those provided are applied).

        When the patch changes ``condition``, every input-field reference is
        re-validated against the domain's dataset columns (data-driven ontology
        §2.3): an unmappable reference is rejected with :class:`AmbertraceError`
        (HTTP 400, ``code == "schema_conflict"`` — see
        :attr:`~AmbertraceError.schema_reconciliation` /
        :attr:`~AmbertraceError.unmappable_fields`) and the rule is left
        unchanged; if it references fields but no dataset is attached, the code
        is ``data_required``. On success the returned rule carries a
        ``schema_reconciliation`` report when the condition changed.
        """
        return self._request("PATCH", f"/api/v1/platforms/{platform_id}/rules/{rule_id}", json=kwargs)

    def delete_rule(self, platform_id: int, rule_id: int) -> dict:
        return self._request("DELETE", f"/api/v1/platforms/{platform_id}/rules/{rule_id}")

    # -- Drift monitoring --

    def capture_drift_baseline(self, platform_id: int) -> dict:
        return self._request("POST", f"/api/v1/platforms/{platform_id}/drift/baseline")

    def check_drift(self, platform_id: int) -> dict:
        return self._request("GET", f"/api/v1/platforms/{platform_id}/drift/check")


class PredictionResource(_Resource):
    def predict(self, platform_id: int, *, prediction_config_id: int,
                feature_overrides: dict | None = None, explain: bool = True) -> PredictResult:
        """Run a prediction with a trained config.

        For a ready-to-persist, always-LEVEL-space record with a certified
        probability, prefer :meth:`symbolic_forecast`'s ``prediction_record``
        (the canonical Stage-A output). ``predict`` returns the neural/backtest
        point forecast: since 1.0.0 ``prediction.value`` is the LEVEL by default,
        but on the no-history path it can be a raw change
        (``prediction.value_space == "transformed_unreconstructed"``) — check
        ``value_space`` before storing ``value`` as a level.

        ``feature_overrides`` is an optional dict of what-if feature values
        (e.g. {"inflation": 5.0}); omit it to predict from the latest data. For
        timeseries configs a raw-column override is injected into the most-recent
        point and the engineered features the model consumes (lags / rolling /
        rate-of-change) are recomputed from it, so the forecast actually moves.
        Any override key that maps to no model-consumed feature is returned in
        the response's ``unmatched_overrides`` list (and ignored), so a what-if
        that could not be applied is visible rather than a silent no-op.

        Since ``1.0.0`` the ``prediction`` object returns ``value`` in LEVEL
        space by default — for a differenced target ``value`` is the
        reconstructed level (``baseline + change``), NOT the raw
        month-over-month change. The change is exposed alongside as
        ``value_change`` so you can read either without a second transform:

        * ``value`` — the point forecast as a LEVEL (the natural space);
        * ``value_change`` — the modelled CHANGE alongside the level (``null``
          for a non-differenced target). For the reconstructable path
          ``value == baseline + value_change`` holds by construction;
        * ``value_space`` — ``"level"`` when ``value`` is a level (no transform,
          or a difference reconstructed back to the level; the common case), or
          ``"transformed_unreconstructed"`` when it is a raw CHANGE that could not
          be reconstructed to a level (a difference transform with no base
          history) — treat that as unreliable, not the level;
        * ``target_transform`` — the EFFECTIVE (post-``auto``-resolution)
          transform applied at train time;
        * ``baseline`` — the level used to reconstruct a differenced forecast
          (``null`` when not applicable).

        .. versionchanged:: 1.0.0
            ``value`` is now the reconstructed LEVEL by default for a differenced
            target (was the raw change); the change moved to ``value_change``.

        **Org-capability gating.** Requires the ``predictions`` capability.
        Returns 403 ``capability_disabled`` when disabled for the org (see
        ``GET /api/v1/capabilities``).
        """
        body: dict[str, Any] = {"prediction_config_id": prediction_config_id, "explain": explain}
        if feature_overrides is not None:
            body["feature_overrides"] = feature_overrides
        return self._request("POST", f"/api/v1/platforms/{platform_id}/predict", json=body)

    def list_configs(self, platform_id: int) -> list[PredictionConfigOut]:
        return self._request("GET", f"/api/v1/platforms/{platform_id}/prediction-configs")

    def create_config(self, platform_id: int, **kwargs) -> PredictionConfigOut:
        """Create a prediction config on a platform.

        Pass the config fields as keyword args. ``target_field`` (the column to
        predict) is always required.

        ``mode`` — the PRIMARY switch, and the one to set FIRST; it decides the
        entire mental model, and ``feature_overrides`` on :meth:`predict` means
        something different in each:

        * ``mode="cross_sectional"`` — each ROW is an independent example (no
          time index). The model learns ``target_field`` from the other feature
          columns on the same row. No ``time_index_field`` / ``horizon`` /
          ``frequency`` are needed. On :meth:`predict`, ``feature_overrides`` ARE
          the input row (the feature values to predict from), e.g.
          ``feature_overrides={"inflation": 5.0, "unemployment": 4.0}``.
        * ``mode="timeseries"`` (the default) — rows are an ordered SERIES indexed
          by ``time_index_field`` and forecast ``horizon`` steps ahead at
          ``frequency``. The model consumes engineered lag / rolling /
          rate-of-change features. On :meth:`predict`, ``feature_overrides``
          PERTURB the most-recent point (a what-if injected into the latest row,
          from which the engineered features are recomputed) — it does not supply
          a fresh row.

        Give ``mode`` explicitly so which contract applies is never ambiguous.

        Explanatory-mode forecasting (timeseries mode):

        * ``autoregressive`` — how much the forecast may rely on the TARGET's own
          recent values. ``"full"`` (default — history allowed; the target's own
          lag/rolling/rate-of-change features are available) | ``"limited"``
          (drivers + a little history — only the shortest target-history feature
          is allowed) | ``"none"`` (drivers only — no target-derived
          lag/roc/rolling features at all, so the model and the symbolic rules
          explain the target through your other indicators). Covariate (driver)
          features are never restricted. The effective setting is echoed back in
          the config and in ``predict(...)["explanation"]["model"]``
          (``autoregressive`` / ``max_ar_lag``).
        * ``max_ar_lag`` — advanced numeric override for ``autoregressive``: ``0``
          = drivers only, ``k`` = allow target-history features with
          lag/window/period <= ``k``. Overrides the enum when set.
        * ``target_transform`` — how the forecast TARGET is framed, one of
          ``"auto"`` (the default) | ``"none"`` | ``"difference"``. BOTH forms
          work and are exactly equivalent::

              create_config(..., target_transform="difference")
              create_config(..., feature_config={"target_transform": "difference"})

          An unknown value is rejected with 422 naming the valid set (it is
          never silently ignored) — in EITHER position. Timeseries mode only:
          like ``feature_config``, it is ignored in ``cross_sectional`` mode.

          The four cases when you supply both spellings:

          * **both valid, same value** — accepted, no warning.
          * **both valid, DIFFERENT values** (e.g. top-level ``"none"`` +
            nested ``"difference"``) — the NESTED value wins, the SDK emits a
            ``UserWarning``, and the config is created.
          * **bogus top-level + valid nested** — **422**, not a warning-and-win.
            The losing value is still validated, so a wrong spelling can never
            disappear behind "the nested value won".
          * **valid top-level + bogus nested** — **422** on the nested value.

          A bogus value on its own (either position) is likewise a 422 naming
          the valid set.

          - ``"auto"`` — differences a TRENDING target automatically, because a
            tree model cannot extrapolate a non-stationary level beyond its
            training range (that is what produces a negative R²).
          - ``"difference"`` — model the h-step CHANGE and reconstruct the level
            as ``baseline + change``.
          - ``"none"`` — model the raw LEVEL ``y_{t+h}`` DIRECTLY. There is no
            ``last_value + change`` reconstruction step at all.

          .. versionchanged:: 1.0.16
             The top-level ``target_transform=`` kwarg is honoured and
             validated — an out-of-set value is rejected with an error.

          **No-AR / level-direct recipe (a forecast with NO last-value anchor).**
          ``autoregressive="none"`` ALONE does NOT remove the last-value anchor:
          ``target_transform`` defaults to ``"auto"``, which for a trending
          series resolves to ``"difference"``, so the forecast is still
          ``last_value + modelled change``. For a genuinely persistence-free
          forecast set BOTH::

              client.predictions.create_config(
                  platform_id, mode="timeseries", target_field="IG_SPREAD",
                  time_index_field="date", horizon=1, frequency="monthly",
                  autoregressive="none",                       # no target-history features
                  feature_config={"target_transform": "none"}, # no last-value anchor
              )

          ``skill_vs_persistence`` is STILL reported (it is computed from the
          ground truth in the backtest window, so persistence remains the
          BENCHMARK even when it is no longer a COMPONENT of the model), and
          ``predict(...)["prediction"]["baseline"]`` comes back ``null`` —
          there is nothing to rebuild the level from. The honest cost: on a
          strongly TRENDING target a level-direct tree saturates at its
          training range and can post a sharply NEGATIVE level R², which is
          exactly why ``"auto"`` differences such a target for you. Worked
          example: ``examples/48_no_ar_level_direct_forecast.py``.

          Other ``feature_config`` keys (timeseries only): ``lags``,
          ``rolling_mean``, ``rolling_std``, ``roc`` (lists of int),
          ``seasonal_dummies``, ``differencing`` (bool). An UNKNOWN key is
          rejected with 422 rather than silently ignored; keys you omit keep
          their frequency-dependent defaults.

        Metrics (read off ``predict(...)["explanation"]["model"]["metrics"]``):
        when a ``target_transform`` of ``"difference"`` is applied (whether
        explicitly or by ``"auto"``), the
        ``metrics`` block reports THREE views so no single number misleads:
        ``transformed`` ({r2, rmse, mae} on the modelled change — the hard part),
        ``level`` ({r2, rmse, mae} on the reconstructed level — what you track,
        rebuilt from the realized previous level for a 1-step backtest), and
        ``skill_vs_persistence`` (level-space — the part the model adds over
        predicting last value), plus ``target_transform``. With no transform,
        ``transformed == level`` (backward compatible).

        Sufficiency gate:

        * ``min_rows`` — optional int (>= 1).  Minimum post-warmup row count
          required for :meth:`train`.  When set, the train endpoint runs feature
          engineering, checks the ACTUAL row count, and returns a **structured
          HTTP 409 ``sufficiency_gate_failed``** if the data falls short.  The
          409 payload carries ``{min_rows, actual_rows, min_history_years,
          actual_history_years, recovery_groups}`` — the ``recovery_groups``
          cut-list from :meth:`~DatasetResource.panel_report` names which
          columns to drop.  ``None`` (the default) disables the gate.
        * ``min_history_years`` — optional float (> 0).  Minimum date span in
          years required for :meth:`train`.  Same 409 behaviour as ``min_rows``.
        * At ``create_config`` time only an ADVISORY ``panel_sufficiency``
          block is echoed (the persisted ingest-time report, cheap — no file
          I/O); the HARD gate fires at ``train`` time after the post-warmup
          row count is computed.

        Auto-reduce — customer-controlled panel construction:

        * ``core_columns`` — optional ``list[str]``. Columns that must NEVER be
          dropped by auto-reduce. ``target_field`` and ``time_index_field`` are
          implicitly core regardless of this list. Every other candidate
          feature column is AUXILIARY — droppable, sparsest (most nulls) first.
          When omitted, it is DERIVED from the ``column_roles`` declared at
          ingest time via :meth:`datasets.fetch_multi` — set
          ``core_columns`` explicitly here to override that derivation.
        * ``auto_reduce`` — optional bool, default ``False``. When a declared
          ``min_rows``/``min_history_years`` bar is unmet at :meth:`train`
          time, instead of the plain HTTP 409 above, the sparsest AUXILIARY
          columns are dropped ONE AT A TIME until the bar is met — never
          ``core_columns``, ``target_field``, or ``time_index_field``, and
          never by filling/fabricating a value (columns are removed, nothing
          is imputed). The reduced feature set is persisted onto the config's
          ``feature_fields``, and a reduction manifest — the exact dropped
          columns (with their null counts) plus ``usable_rows`` before/after —
          is returned on :meth:`train`'s 202 response body under
          ``reduction_manifest``, and is also readable back on the config
          (``PredictionConfigOut.reduction_manifest``, cleared once a
          subsequent train call no longer needs to reduce). If the bar is
          UNREACHABLE even after dropping every auxiliary column, the 409 is
          still returned — with the attempted cut recorded under
          ``auto_reduce_attempted`` — because this NEVER trains on a
          sub-bar panel. Worked example: ``examples/50_panel_auto_reduce.py``.

        The returned config (and every :meth:`list_configs` entry) echoes the
        resolved output space so you learn it WITHOUT predicting:
        ``resolved_target_transform`` + ``output_space`` (``"level"`` vs
        ``"change"``) + ``target_transform_reason``. When a concrete
        ``target_transform`` was given these are populated immediately; when
        ``"auto"`` was requested the transform resolves at TRAIN time, so before
        training they read ``"auto (resolved at train time)"`` and reflect the
        concrete resolved transform once the config is trained. Omitting
        ``target_transform`` altogether echoes the ``"auto"`` default.

        Objective selection:

        * ``objective`` — optimisation objective for the prediction loop, one of:

          - ``"sharpe_ratio"`` — annualised Sharpe ratio of the directional PnL
            stream; higher is better.
          - ``"directional_pnl"`` — cumulative directional PnL on the holdout;
            higher is better.
          - ``"hit_rate"`` — directional hit rate, excluding zero-actual-move
            periods; higher is better.
          - ``"skill_vs_persistence"`` — forecast skill relative to a naive
            persist-last-value baseline; higher is better.
          - ``"rmse"`` / ``"mae"`` — minimise the holdout error (regression
            objectives; reported negated so higher is better).
          - ``"r_squared"`` — maximise the holdout R2 (regression objective).

          The regression objectives are the ones for ``mode="cross_sectional"``
          (independent rows: no frequency, persistence or trading metrics).
          They drive ``model_type="auto"`` selection and the symbolic
          forecaster's rule-admission gate. When ``objective`` is omitted the
          default is ``"rmse"`` for cross_sectional configs, otherwise
          context-dependent:
          ``"sharpe_ratio"`` if a ``frequency`` is declared on the config (the
          trading objectives need it for annualisation), otherwise
          ``"skill_vs_persistence"``. The chosen objective is stored on the
          config and the corresponding metric is computed and reported in
          backtest / predict results. Trading objectives (``directional_pnl``,
          ``sharpe_ratio``, ``hit_rate``) require ``frequency``. Readable on the
          returned ``PredictionConfigOut.objective``.

          Example::

              client.predictions.create_config(
                  platform_id, target_field="SP500", time_index_field="date",
                  horizon=3, frequency="monthly",
                  objective="sharpe_ratio",
              )

          Worked example: ``examples/63_sharpe_objective_forecast.py``.
          Cross-sectional regression (categorical + numeric columns,
          ``objective="rmse"``): ``examples/72_cross_sectional_regression.py``.
          String-categorical columns are one-hot encoded; ``predict`` accepts
          them in ``feature_overrides`` and imputes omitted features with the
          training mean.

          .. versionadded:: 2.2.0
        """
        # Map the top-level target_transform shorthand into feature_config so
        # the documented surface is real on any server (the server accepts the
        # top-level field too; doing it here also gives an immediate,
        # client-side conflict warning). An explicit NESTED value wins.
        #
        # The shorthand is timeseries-only, mirroring the server's mode guard —
        # in cross_sectional mode the server ignores feature_config entirely, so
        # folding into it here would invent a difference the server does not make.
        #
        # On CONFLICT the top-level value is deliberately LEFT IN kwargs rather
        # than dropped: the server then validates it and 422s an out-of-set
        # value. Dropping the loser here would let a bogus spelling vanish with
        # only a "the nested value wins" warning, which reads as "your spelling
        # was legitimate but lost a precedence contest".
        target_transform = kwargs.get("target_transform")
        mode = kwargs.get("mode") or "timeseries"
        if target_transform is not None and mode != "cross_sectional":
            feature_config = dict(kwargs.get("feature_config") or {})
            nested = feature_config.get("target_transform")
            if nested is None:
                feature_config["target_transform"] = target_transform
                kwargs["feature_config"] = feature_config
                kwargs.pop("target_transform")
            elif nested == target_transform:
                kwargs.pop("target_transform")
            else:
                warnings.warn(
                    "create_config: target_transform conflict — top-level "
                    f"{target_transform!r} vs feature_config "
                    f"{nested!r}; the nested value wins. Both are sent, so an "
                    "out-of-set value in EITHER position is rejected (422).",
                    UserWarning,
                    stacklevel=2,
                )
        return self._request("POST", f"/api/v1/platforms/{platform_id}/prediction-configs", json=kwargs)

    def check_staleness(self, platform_id: int, config_id: int) -> StalenessOut:
        """Has the training data changed since this config's active model was trained?

        Staleness check for recurring forecasters: retrain only when the data
        actually changed. Compares a content fingerprint of the datasets a
        retrain would use now (``current_data_fingerprint``) with the one
        recorded when the active model trained (``training_data_fingerprint``).
        It reads dataset files only -- no model is loaded -- so it is cheap to
        call before every scheduled run.

        Returns ``{data_changed, current_data_fingerprint,
        training_data_fingerprint, current_dataset_ids, model_version,
        trained_at}``. ``data_changed`` is True when the fingerprints differ
        (e.g. fresh data was uploaded to the platform's domain), and also when
        the active model was trained before fingerprints were recorded
        (``training_data_fingerprint`` is None) -- retrain once to establish it.
        ``model_version`` is the id of the active model. The fingerprint covers
        the raw uploaded bytes. Raises ``AmbertraceError`` (404) when the config
        has no trained model yet.

        Example: ``if api.predictions.check_staleness(pid, cid)["data_changed"]:
        api.predictions.train(pid, cid)`` -- see
        ``examples/81_retrain_when_data_changed.py``.
        """
        return self._request(
            "GET", f"/api/v1/platforms/{platform_id}/prediction-configs/{config_id}/staleness")

    def model_history(self, platform_id: int, config_id: int) -> list[ModelVersionOut]:
        """Model history: every trained version of a config, newest first.

        Version introspection for a durable platform. Each retrain adds a model
        version under the SAME platform and config and never overwrites an
        earlier one; this lists them all so you can audit "which model, trained
        on which data, was serving then". Reads metadata only -- no model is
        loaded.

        Each item is ``{model_version, is_active, metrics, feature_names,
        dataset_ids, dataset_fingerprint, trained_at, created_at, ...}``.
        ``model_version`` is the id of that version and matches the
        ``model_version`` on ``check_staleness``, the active-model response and
        the symbolic forecast; ``dataset_ids`` / ``dataset_fingerprint`` record
        the training data (both None for a model trained before provenance was
        recorded). Returns ``[]`` for a config that has never been trained and
        raises ``AmbertraceError`` (404) for an unknown config.

        Example: ``versions = api.predictions.model_history(pid, cid)`` -- see
        ``examples/82_model_history.py``.
        """
        return self._request(
            "GET", f"/api/v1/platforms/{platform_id}/prediction-configs/{config_id}/model-history")

    def delete_config(self, platform_id: int, config_id: int) -> dict:
        return self._request("DELETE", f"/api/v1/platforms/{platform_id}/prediction-configs/{config_id}")

    def train(self, platform_id: int, config_id: int, *,
              dataset_ids: list[int] | None = None,
              wait: bool = True,
              timeout: float = 600.0,
              poll_interval: float = 5.0) -> PredictionConfigOut:
        """Train (build) the model for a prediction config (async, HTTP 202).

        By DEFAULT (``wait=True``, since ``1.0.0``) the SDK polls the training job
        to completion — the SAME machinery :meth:`discover_prediction_rules` and
        :meth:`neurosymbolic_comparison` use — and returns the SETTLED trained
        :class:`PredictionConfig` dict, so you don't hand-roll
        poll-then-``list_configs``-and-match-by-id. The returned config reflects the
        resolved ``target_transform`` / ``output_space`` (echoed once trained).

        Pass ``wait=False`` (the escape hatch) to get the raw 202 job envelope
        ``{"config_id", "status": "training", "job_id", "poll"}`` unchanged and poll
        the job yourself (e.g. :meth:`AmbertraceAPI.wait_for_job`), then re-fetch the
        config via :meth:`list_configs`.

        **Replace the training data of a durable platform.** By default training
        uses EVERY usable (ready/ingested) dataset in the domain. Pass
        ``dataset_ids=[new_id]`` to train (retrain) on EXACTLY those datasets --
        e.g. a refreshed upload that supersedes the earlier one -- under the SAME
        platform and config. Ids are validated server-side (in the platform's
        domain, ingested/ready, carrying the config's target field); anything else
        raises ``AmbertraceError`` 422. In timeseries mode, rows sharing a time
        index across the chosen datasets are de-duplicated, the most recent
        dataset's row winning, so a refresh that re-states earlier periods is not
        double-counted. Datasets stay immutable: there is no append/replace-rows
        call -- upload new data, then retrain with ``dataset_ids=``.

        .. versionchanged:: 1.0.0
            ``wait`` now defaults to ``True`` (was ``False``), so ``train`` blocks
            until training settles and returns the trained config instead of the job
            envelope — matching its ``discover_prediction_rules`` sibling. Pass
            ``wait=False`` to restore the historical raw-job return.
        """
        kwargs: dict[str, Any] = {}
        if dataset_ids is not None:
            kwargs["json"] = {"dataset_ids": list(dataset_ids)}
        resp = self._request(
            "POST",
            f"/api/v1/platforms/{platform_id}/prediction-configs/{config_id}/train",
            **kwargs)
        if not wait:
            return resp
        job_id = resp.get("job_id")
        if job_id is None:
            return resp
        self._await_job(
            job_id, what=f"Training for config {config_id}",
            timeout=timeout, poll_interval=poll_interval)
        # The training job's result is the model summary, not the config; return
        # the settled config so the caller gets the trained resource directly
        # (resolves the poll-then-refetch boilerplate the consumer reported).
        for cfg in self.list_configs(platform_id):
            if cfg.get("id") == config_id:
                return cfg
        return resp

    def list_predictions(self, platform_id: int) -> list[ForecastOut]:
        return self._request("GET", f"/api/v1/platforms/{platform_id}/predictions")

    # -- Neurosymbolic rule discovery + neural-vs-neurosymbolic comparison --
    #
    # These two are ASYNC (HTTP 202): the call kicks off a background job and
    # returns ``{..., "job_id": ..., "poll": ...}``. By default the SDK polls that
    # job to completion and returns its result — pass ``wait=False`` to get the raw
    # 202 envelope back and poll the job yourself via :meth:`AmbertraceAPI.jobs` /
    # :meth:`AmbertraceAPI.wait_for_job` (the SAME job-poll machinery used here).

    def discover_prediction_rules(self, platform_id: int, *,
                                  prediction_config_id: int,
                                  max_rounds: int | None = None,
                                  wait: bool = True,
                                  timeout: float = 600.0,
                                  poll_interval: float = 5.0) -> DiscoverySummary:
        """Discover neurosymbolic CORRECTION rules for a trained config (async).

        Analyses the trained model's residuals, proposes corrective
        adjustment/constraint rule candidates (template + LLM), and A/B-tests each
        against the expanding-window backtest. Accepted rules are stored PENDING
        EXPERT APPROVAL (``is_active=False``) — review and activate them via
        :meth:`PlatformResource.update_rule` once you are satisfied. The config
        must already be trained.

        Returns the discovery SUMMARY ``{"prediction_config_id", "total_accepted",
        "total_rejected", "rounds", "converged", "convergence_reason"}`` when
        ``wait`` is True (the default). Then call
        :meth:`discovered_prediction_rules` to read the accepted rules WITH their
        per-rule fire-rate and backtest delta.

        Pass ``wait=False`` to get the raw 202 envelope (``{"job_id", "poll",
        ...}``) and poll the job yourself. Write-scoped: a user-scoped ``at_`` key
        (owner/admin) is required.
        """
        body: dict[str, Any] = {"prediction_config_id": prediction_config_id}
        if max_rounds is not None:
            body["max_rounds"] = max_rounds
        resp = self._request(
            "POST", f"/api/v1/platforms/{platform_id}/discover-prediction-rules",
            json=body)
        if not wait:
            return resp
        job_id = resp.get("job_id")
        if job_id is None:
            return resp
        return self._await_job(
            job_id, what=f"Prediction-rule discovery for config {prediction_config_id}",
            timeout=timeout, poll_interval=poll_interval)

    def discovered_prediction_rules(self, platform_id: int, *,
                                    prediction_config_id: int) -> DiscoveredRules:
        """The rules discovered for a prediction config — each accepted rule WITH
        its per-rule ``fire_rate`` and backtest ``delta`` (why it earns its
        place), plus how many candidates were rejected.

        Returns ``{"platform_id", "prediction_config_id", "accepted_rules":
        [{"id", "name", "description", "rule_type", "condition", "action",
        "priority", "is_active", "fire_rate", "delta", "eval_metric",
        "discovery_round"}, ...], "total_accepted"}``. Call after
        :meth:`discover_prediction_rules` has completed. Accepted rules are pending
        expert approval (``is_active`` reflects that).
        """
        return self._request(
            "GET", f"/api/v1/platforms/{platform_id}/discovered-prediction-rules",
            params={"prediction_config_id": prediction_config_id})

    def neurosymbolic_comparison(self, platform_id: int, *,
                                 prediction_config_id: int,
                                 include_pending: bool = False,
                                 include_series: bool = False,
                                 feature_overrides: dict | None = None,
                                 wait: bool = True,
                                 timeout: float = 600.0,
                                 poll_interval: float = 5.0) -> NeurosymbolicComparison:
        """Compare the neural-only model against the neurosymbolic model — the
        honest "does the symbolic layer earn its place?" backtest (async).

        Runs the SAME expanding-window backtest twice — once with the neural model
        alone, once with the discovered correction rules layered on top — and
        reports the head-to-head accuracy. Returns ``{"platform_id",
        "prediction_config_id", "target", "neural": {"r2", "rmse", "mae", "n"},
        "neurosymbolic": {"r2", "rmse", "mae", "n"}, "delta": {"r2", "rmse",
        <objective>?}, "n_adjustment_rules", "n_constraint_rules",
        "n_pending_rules", "fire_rate", "mode"}`` when ``wait`` is True (the
        default). ``delta`` is neurosymbolic − neural (a positive ``delta.r2`` /
        negative ``delta.rmse`` means the symbolic layer helped). When the
        prediction config carries a trading-metric ``objective`` (e.g.
        ``sharpe_ratio``), ``delta`` also includes ``objective`` (naming the
        metric) and the metric's own key with the neurosymbolic-minus-neural
        difference, so you can evaluate the correction-rule delta on the
        config's chosen objective.

        Pass ``include_pending=True`` to ALSO apply the accepted-but-pending
        discovered rules read-only — a "what-if" preview of the discovered set
        BEFORE the human approval gate (``is_active`` is never mutated). The result
        then carries ``mode="preview_pending"`` and ``n_pending_rules``; the default
        (``include_pending=False``) scores active rules only (``mode="active"``).

        Pass ``include_series=True`` to ALSO get the per-period head-to-head over
        the SAME held-out backtest points the aggregate metrics are computed from,
        so the comparison can be charted OVER TIME. The result then carries a
        ``series`` list (omitted by default — additive / back-compatible)::

            "series": [
              {"index": <position in the engineered holdout>,
               "time": <ISO-8601 period, when the config has a usable
                        time_index_field — else absent>,
               "actual": <the realised level target>,
               "neural": <the model-only level prediction>,
               "neurosymbolic": <the prediction after the rules are applied>,
               "rule_fired": <True iff applying the rules CHANGED the prediction
                              for that period — i.e. neural != neurosymbolic>},
              ...
            ]

        The series reconciles with the aggregate metrics (it is the same
        computation, not a recompute) and honours ``include_pending`` (the preview
        series applies the pending rules too). Timeseries configs only.

        Pass ``feature_overrides`` (e.g. ``{"FEDFUNDS": 6.0}``) for a FORWARD
        what-if projection alongside the backtest. The overrides are applied ONLY
        to the forward forecast — the backtest scoring path is NEVER overridden.
        The result then carries ``forward_whatif`` (the forward projection under
        overrides: ``{neural, neurosymbolic, overrides_applied}``) and
        ``backtest_impact`` (the historical skill metrics). Omit for a
        backtest-only comparison (backward-compatible).

        Pass ``wait=False`` for the raw 202 envelope (``{"job_id", "poll", ...}``)
        to poll the job yourself. Requires a user-scoped key or a session
        (platform-scoped keys receive 403: the job is polled via ``/jobs/{id}``).
        """
        body: dict = {"prediction_config_id": prediction_config_id,
                      "include_pending": include_pending,
                      "include_series": include_series}
        if feature_overrides is not None:
            body["feature_overrides"] = feature_overrides
        resp = self._request(
            "POST", f"/api/v1/platforms/{platform_id}/neurosymbolic-comparison",
            json=body)
        if not wait:
            return resp
        job_id = resp.get("job_id")
        if job_id is None:
            return resp
        return self._await_job(
            job_id, what=f"Neurosymbolic comparison for config {prediction_config_id}",
            timeout=timeout, poll_interval=poll_interval)

    # -- Prediction "why" layer (preview) --
    #
    # The symbolic forecaster is a STANDALONE, fully-transparent forecasting mode
    # whose structure IS the explanation: driver-rules over your data's
    # real features, each with a fitted contribution + reliability. With verified=True the active-driver set is
    # proof-carrying. These endpoints are preview-only (enabled per-deployment); they raise AmbertraceError(404) when the
    # platform has the feature disabled.

    def symbolic_forecast(self, platform_id: int, *, prediction_config_id: int,
                          feature_overrides: dict | None = None,
                          verified: bool = False,
                          include_fitted_series: bool = False,
                          prediction_name: str | None = None,
                          prediction_model_id: str | None = None,
                          as_of: str | None = None,
                          sector: str | None = None,
                          period: str | None = None,
                          entity: str | None = None,
                          top_drivers_n: int | None = None,
                          compact_certification: bool = True,
                          approach: str | None = None,
                          force_new: bool = False,
                          wait: bool = True,
                          timeout: float = 600.0,
                          poll_interval: float = 5.0) -> SymbolicForecastResult:
        """Run the symbolic forecaster and return the forecast WITH its WHY.

        **Async (HTTP 202, since the symbolic-forecast job change).** The server
        runs the fit as a background job — a wide panel takes minutes, longer than
        a gateway's request timeout. By DEFAULT (``wait=True``) the SDK polls that
        job (``poll_interval`` seconds apart, up to ``timeout`` seconds) and
        returns the SETTLED forecast payload described below — the same call shape
        and return value as before, so existing code keeps working. A failed fit
        raises :class:`AmbertraceError` naming the reason; exceeding ``timeout``
        raises :class:`TimeoutError`. Pass ``wait=False`` for the raw 202 envelope
        ``{"job_id", "poll", "status": "forecasting", "deduplicated"}`` and poll
        yourself via :meth:`AmbertraceAPI.wait_for_job` (the job ``result`` is the
        forecast payload). An identical request already in flight returns the
        existing ``job_id`` (``deduplicated=True``) rather than starting a second
        fit -- pass ``force_new=True`` to ALWAYS start a fresh job instead (e.g.
        after cancelling a stalled one with :meth:`JobResource.cancel`; see
        ``examples/84_job_management.py``). Requires a user-scoped key or a session: platform-scoped keys receive
        403 on this endpoint (the job is polled via ``GET /api/v1/jobs/{id}``,
        which is user/session-only).

        Returns ``{"forecast": {"value", "lower", "upper"}, "baseline",
        "skill_vs_persistence", "why": [...], "accepted_drivers": [...],
        "forecast_tier": ..., "anchor_used": ...}``.

        When ``baseline_mode='neural'`` and driver-rules fire, the response carries
        ``forecast_tier='combined'`` and ``anchor_used='neural'``.
        ``baseline`` is the neural reference value, and ``forecast.value`` is
        the forecast value with the driver-rule layer applied.

        **Best tier (``approach='best'``).** By default the standard forecast is
        served. Pass ``approach="best"`` to instead serve the tier whose holdout
        score is best on the config's objective; the response's ``served_tier``
        names it and ``objective_value`` is that tier's score.
        ``include_fitted_series=True`` adds ``per_tier_skill``, the scores behind
        the choice. See ``examples/90_best_tier_forecast.py``.

        **Rule Set Certification (``verified=True``).** The response also carries
        ``set_certificate``: a machine-checked, exhaustive verdict on the induced
        driver-rule SET itself. Shape ``{property, structure,
        result, proof_checked, proof_summary, witness, search: {space_size, bound,
        complete}, n_rules, n_variables}``. A set whose rules tile ONE feature
        (``structure='partition'`` — the rules tile one feature, each cell firing
        exactly one rule) is certified ``exactly_one_verdict`` (no contradictory directions); any other set (``structure='additive'``) is
        certified ``no_contradictory_fire`` (no cell fires both ``up`` and
        ``down``). ``result`` is ``HOLDS``, ``VIOLATED`` (``witness`` names the
        counterexample cell, verdicts and rules) or ``ABSTAIN`` (a stated
        ``reason`` such as ``too_many_variables`` -- never a silent pass). It is
        SEPARATE from ``why_certification`` (the per-row input certificate) and
        from ``objective_value`` / ``rule_layer_marginal`` (the statistical
        judge). Reachable only through this endpoint's response, not a separate
        route; ``platforms.verify_property`` accepts ``require_totality=False`` for
        the same at-most-one check over your own grid.

        Pass ``include_fitted_series=True`` to ALSO get the backtest's per-period
        fitted-vs-actual TIMESERIES under ``fitted_series`` so you can chart actual
        vs the symbolic-rules-fitted forecast over history. Shape::

            {
              "basis": "walk_forward_out_of_sample_one_step",
              "target_field": "...", "horizon": 1, "n_points": N,
              "series": [
                {"index": <date-or-position>, "actual": <observed>,
                 "predicted": <forecast value with the driver-rule layer applied>,
                 "persistence": <predict-last-level baseline>,
                 "forecast_tier": "symbolic" | "combined" | "baseline_anchor",
                 "fired_rules": ["driver_name", ...],
                 "rule_layer_predicted": <rule-layer-only value>,
                 "neural": <GBT anchor prediction (combined tier)>,
                 "combined": <composed-tier value>},
                ...
              ]
            }

        Each series point carries per-point rule-firing annotations:

        * ``fired_rules`` — list of admitted driver-rule names whose condition
          held on that holdout row (empty on ``baseline_anchor`` points).
        * ``rule_layer_predicted`` — the symbolic rule-layer-only prediction
          (depends on ``baseline_mode``).

        This is the SAME walk ``skill_vs_persistence`` is computed from — no extra
        fit. HONEST LABEL: ``basis`` is ``walk_forward_out_of_sample_one_step`` —
        the driver-rules were induced + accepted on the FIT window only and held
        FROZEN across the holdout, so each period's ``predicted`` never saw that
        period's outcome (the rigorous OUT-OF-SAMPLE one-step fit, NOT an in-sample
        fit). ``series`` is empty when there were too few rows to backtest (the
        honest answer, not an error). It is the model's HISTORICAL fit only —
        belief-agnostic, no market priors. Omitted entirely unless you opt in (the
        default response is not bloated).

        With ``include_fitted_series=True`` the response also carries a top-level
        ``coverage_certificate`` + ``per_tier_skill``. The certificate reports
        ``{n_points, n_uncovered, coverage_total, tiers, tiers_present}`` — which
        tier served each holdout point and whether any point went unserved — and
        its TOTALITY claim (every point served by a named tier with a FINITE
        value, ``n_uncovered == 0``) is **KERNEL-CERTIFIED**: ``proof_ref``
        carries the trusted symbolic kernel's verdict, shape
        ``{proof_checked, claim: "coverage_totality", proof_summary,
        n_certified_rows, n_rejected_rows, reasons?}``. Each point is certified
        through the same certification gate + derivation kernel that proves rule
        firings; a point with a missing tier or a non-finite value fails the
        proof (``proof_checked`` False with the rejection surfaced under
        ``reasons``). The proof covers totality and tier attribution only —
        numeric VALUES remain fitted-not-proven (the ``honesty`` field states
        the boundary).

        **per_tier_skill per-tier trading metrics:**

        When the config has a ``frequency`` set (e.g. ``'monthly'``),
        ``per_tier_skill`` carries per-tier trading metrics:
        ``directional_pnl``, ``sharpe_ratio``, ``hit_rate``, ``max_drawdown``.
        These appear on each tier partition entry, on ``all_points``, and on
        three component-layer entries:

        * ``per_tier_skill['composed']`` — trading metrics computed over ALL
          holdout points using the composed prediction (``predicted``). These
          values are IDENTICAL to the headline ``directional_pnl`` /
          ``sharpe_ratio`` / ``hit_rate`` / ``max_drawdown`` in the top-level
          response — use them to reconcile the fitted series with the headline.
        * ``per_tier_skill['rule_layer']`` — trading metrics computed over ALL
          holdout points using ``rule_layer_predicted`` (the symbolic rules'
          standalone prediction).
        * ``per_tier_skill['neural']`` — trading metrics computed over ALL
          holdout points using the GBT baseline prediction (``neural``). Present
          when ``baseline_mode='neural'`` (the default).

        ``why`` IS the substantive explanation — the full set of materially-
        contributing driver-rules the model induced + accepted on the holdout (NOT
        only the ones firing on the most-recent row). So ``why`` is non-empty and
        informative even when nothing fires on the latest row (e.g. a mid-range
        macro reading). It is empty ONLY when the data admitted no data-fitting
        driver at all. Each ``why``
        entry carries:

        * ``driver`` — the plain-English rule (``WHEN … THEN <target> moves …``);
        * ``direction`` (``up``/``down``), ``contribution`` / ``effect`` and
          ``band`` — the fitted magnitude;
        * ``fired_on_latest_row`` — whether this driver is ACTIVE NOW (i.e. its
          antecedent holds on the most-recent row). The point forecast moves off
          persistence by the sum of the contributions of the drivers that are
          active now AND in the composed set (``excluded_from_composed_point`` is
          False);
        * ``base_features`` — the HUMAN-NAMED source feature(s) behind the
          antecedent. When a driver reads an engineered form (e.g.
          ``inflation_rolldev_6``), ``base_features`` maps it back to the ontology
          concept (``["inflation"]``) while ``leaf_features`` / ``is_engineered``
          keep the exact engineered column it reads;
        * ``standalone_holdout_skill`` / ``fire_rate`` / ``reliability`` — the
          data-fit evidence;
        * ``excluded_from_composed_point`` — a driver sound on its OWN
          standalone-skill but kept out of the additive point so the composed sum
          stays coherent (it is still reported here as part of the explanation).

        ``accepted_drivers`` is an ALIAS of ``why`` (the same content, one source
        of truth) retained for backward compatibility. A top-level
        ``max_standalone_holdout_skill`` reports the best standalone-holdout skill
        across the materially-contributing set (the strongest single driver's
        evidence), so you can gauge the explanation's overall strength at a glance.

        ``sign_base_rate`` — a top-level float, present whenever the
        forecaster could induce driver-rules, giving the TARGET's own
        dominant-sign base rate (the fraction of fit-window periods moving in
        its more-common direction). This is the null EVERY accepted driver's
        hit-rate had to beat: a rule is admitted only when its directional
        hit-count is a statistically significant improvement over
        ``sign_base_rate`` (a one-sided binomial test at alpha=0.05), not a
        fixed 60% floor — so a real edge on a near-coin-flip (~0.5 base rate)
        RETURN target can now be admitted, while a level target with a high
        (~0.7) base rate correctly needs a HIGHER hit-rate to earn a place in
        ``why``.

        Pass ``verified=True`` to run the active-driver set through the verified
        engine — each ``why`` entry that is active now is then stamped
        ``proof_checked`` with its kernel-certified antecedent (drivers not active /
        excluded are honestly left unstamped, deny-on-failure), and a
        ``why_certification`` block (the certified facts, any rejected facts, the
        proof + summary) is attached. ``feature_overrides`` applies what-if values
        to the most recent row before composing (e.g. ``{"FEDFUNDS": 6.0}``); it is a
        what-if on the FROZEN trained model, NOT a retrain (to retrain on new data
        use :meth:`train`; see ``examples/83_recurring_retrain_lifecycle.py``). The
        override propagates through BOTH the fired driver-rules AND the neural
        baseline (when ``baseline_mode='neural'`` the GBT anchor is recomputed with
        the overridden engineered features, so the baseline itself moves).
        Column matching is case-insensitive. The config need not be trained -- the
        symbolic forecaster is independent of the neural model.

        ``prediction_record`` — THE CANONICAL STAGE-A OUTPUT (always present)
        --------------------------------------------------------------------
        EVERY ``symbolic_forecast`` call (verified or not) also returns a
        top-level ``prediction_record``: a ready-to-persist, bridge-shaped record
        in **LEVEL space** (it is the reconstructed level, e.g. a ``4.32`` yield —
        NOT the change space some raw ``predict()`` paths return, so it resolves the
        value-space question for free). Prefer this over hand-assembling a record
        from ``why`` + ``feature_importance``. Shape::

            {
              "name": <role handle, defaults to target_field>,
              "model_id": <stable id, defaults to name>,
              "as_of": <the forecast period / alignment key, or null>,
              "target_field": "...", "horizon": 1,
              "value": <the LEVEL-space point forecast>,
              "interval": {"lower": ..., "upper": ..., "basis": "backtest_rmse"},
              "probability": <calibrated float in (0,1), or null if uncertified
                             or degenerate (threshold==value)>,
              "probability_certified": <bool>,
              "probability_computable": <bool — False when threshold==value,
                                        no directional signal>,
              "probability_basis": { ... see below ... },
              "fired_signals": [<driver-rules active on the latest row>],
              "top_drivers": [{"driver": "...", "kind": "symbolic"|"neural",
                               "importance": <0..1 within kind>}, ...],
              "proof_ref": {"proof_checked": bool, "proof_summary": "...",
                            "model_id": ..., "as_of": ...},
              "why_certification": { ... the embedded certificate (verified=True) ... },
              "forecast_tier": "verified_symbolic"|"combined"|
                               "neural_scored"|"neural_weak"|"no_forecast"|
                               "baseline_anchor"|null,
              "neural_confidence_tau": <float or null — tau extracted from tier>,
              "point_is_persistence": <bool or null>,
              "per_point_forecast_tiers": [{"index": 0,
                  "forecast_tier": "verified_symbolic"}, ...] or null,
              "sector": ..., "period": ..., "entity": ...
            }

        The decision layer reads ``value`` / ``interval`` / ``probability`` /
        ``fired_signals``; ``top_drivers`` is the provenance/why narrative.
        ``proof_ref`` / ``why_certification`` are the proof chain (``why_certification``
        is only populated with ``verified=True``).

        Per-point provenance (``forecast_tier`` / ``point_is_persistence``)
        ------------------------------------------------------------------
        ``forecast_tier`` is the honest per-point tier label: ``"verified_symbolic"``
        when driver-rules fired AND were proof-checked; ``"combined"`` when
        ``baseline_mode='neural'`` and driver-rules fire; the response
        carries ``anchor_used='neural'``, and each fitted-series point gains
        ``neural`` and ``combined`` columns; ``"neural_scored"`` when the
        neural prediction is served (``baseline_mode='neural'`` with no fired
        drivers, at or above the tau threshold); ``"neural_weak"`` when below tau (the raw GBT prediction is
        always served with the full confidence metric -- never replaced);
        ``"no_forecast"`` when genuinely no model exists (value is null);
        ``"baseline_anchor"`` for non-neural anchors (persistence / drift) with no
        fired drivers. The confidence threshold is reported separately as
        ``neural_confidence_tau``. Record-first consumers
        (the decision-bridge ``predictions={role: record}`` fan-in) should key on
        ``forecast_tier`` to distinguish genuine driver-based forecasts from anchor
        filler -- not ``point_is_persistence``, which is True ONLY under a persistence
        anchor (narrow semantics).

        ``per_point_forecast_tiers`` is present when ``include_fitted_series=True``
        was requested: a per-holdout-point array of ``{index, forecast_tier}`` dicts,
        one per point in the fitted series. Points whose tier is None (legacy
        forecasters predating the tier label) are omitted.

        Certified probability (``probability`` / ``probability_basis``)
        --------------------------------------------------------------
        ``probability`` is a CERTIFIED, calibrated probability of the forecast's
        directional outcome — ``P(outcome on the forecast's side of a threshold)``.
        It is derived by the ``gaussian_interval_conformal`` method: the forecast
        interval is read as ``value ± interval_z·sigma`` where ``sigma`` is the
        model's MEASURED out-of-sample error (backtest RMSE etc.), recovered as
        ``sigma = half_width / interval_z`` (no re-fit, no new data), then the
        outcome is modelled ``N(value, sigma)`` and the probability read off. It is
        a monotone map of the model's own signal-to-noise, NOT an independent
        confidence. ``probability_basis`` records how it was derived + whether it is
        certified::

            {"method": "gaussian_interval_conformal",
             "interval_basis": "backtest_rmse",   # the measured-error basis used
             "interval_z": 1.0,                    # z used to build the interval
             "direction": "up"|"down",             # which side of threshold
             "sigma": <recovered out-of-sample sigma>,
             "threshold": <the threshold, default the persistence baseline>,
             "threshold_source": "baseline"|absent,  # present when threshold was defaulted
             "probability_computable": True|False,
             "reason": "certified: in_domain and calibration in-regime"
             # OR for no-driver degenerate points (probability=None):
             # "not_computable: no fired drivers
             #  — threshold defaulted to baseline==value;
             #  no directional signal; anchor_mode=<tier>"
            }

        ``probability_certified`` / ``probability_computable`` — and the
        DENY-ON-FAILURE / OOD contract. The probability is only valid
        (``probability_certified=True``, ``probability_computable=True``,
        ``probability`` a number) when ALL gates pass: (1) the forecast's input
        row is IN-DOMAIN (its ``why_certification`` proof-checked — so this is only
        certifiable with ``verified=True``), (2) the calibration is in its validated
        regime — the ``interval_basis`` is a REAL measured out-of-sample error basis
        (one of ``driver_bands`` / ``backtest_rmse`` / ``persistence_rmse`` /
        ``target_change_sd`` / ``neural_gbt`` / ``neural_conformal``, not a
        degenerate flat-series floor) and the recovered
        ``sigma`` is finite and positive, and (3) the resolved threshold differs
        from the value — when threshold==value (the anchor/no-driver case with no
        persistence baseline), the probability would be 0.5 by construction with no
        directional signal, so it is ``None`` with ``probability_computable=False``.
        If EITHER certification check (1-2) fails — out-of-domain input, an out-of-regime
        interval basis, or a degenerate/non-positive sigma — the platform FAILS
        CLOSED: ``probability`` is ``None`` and ``probability_certified`` is
        ``False``, NEVER a spurious confident number.
        ``probability_basis.reason`` says which gate failed (e.g.
        ``"out_of_domain: why_certification not proof_checked"`` or
        ``"calibration_out_of_regime: ..."``). A downstream decision reading an
        uncertified probability is refused.

        Addressing the record (naming handles) — and its CONSUMERS
        ----------------------------------------------------------
        The emitted ``prediction_record`` is PERSISTED server-side (org+owner-scoped)
        on every call, so a downstream VERIFIED decision can reference it BY
        (``model_id``, ``as_of``) and the platform folds its certified fields in —
        the caller never re-supplies the value. The CONSUMING methods are
        ``platforms.query(predictions={role: {"model_id": ..., "as_of": ...}})``
        (a verified query/decision) and
        ``agent_policy.authorize_action(predictions={role: {...}})`` (the Agent
        Policy Gate). Reference it with ``verified=True`` so ``proof_ref.proof_checked``
        is True — an unverified / out-of-domain forecast persists NOT-certified and a
        consumer's deny-on-failure gate then admits no fact (the decision abstains).

        The optional keyword args address/name the emitted ``prediction_record`` so a
        Prediction→Decision consumer can fan several models in by role at a shared
        period. All are additive — omit them and the record still assembles:

        * ``prediction_name`` — semantic role handle (e.g. ``"ust_10y"``); the
          record's ``name``. Defaults to the config's ``target_field``.
        * ``prediction_model_id`` — stable id for the record (``model_id``); defaults
          to ``prediction_name`` / ``target_field``. Used with ``as_of`` as the
          persisted-record key.
        * ``as_of`` — the forecast period; the ALIGNMENT KEY a consuming decision
          shares. Free-form label (e.g. an ISO date ``"2026-06-30"`` or a period tag).
        * ``sector`` / ``period`` / ``entity`` — optional join keys on the record.
        * ``top_drivers_n`` — how many ranked drivers to surface in ``top_drivers``
          (default 5).

        The certification payload is COMPACT BY DEFAULT as of 0.19.0 (the
        breaking flip announced in 0.18.0). The top-level ``why_certification``
        per-feature ``certified_facts`` list (one certificate per engineered
        feature — large on a wide panel) is replaced by a compact
        ``certification_summary`` (``proof_checked`` + counts + min confidence);
        ``proof_checked`` / ``proof_summary`` are retained. To get the FULL proof
        back, pass ``compact_certification=False`` — that restores the full
        ``certified_facts`` list at the top level. The embedded
        ``prediction_record.why_certification`` ALWAYS carries the compact handle
        (it is a proof-carrying handle re-checked by the decision layer, never a
        second copy of the fact list) regardless of the flag.

        Neural-tier model selection + fit trajectory (response-only keys)
        -------------------------------------------------------------------
        ``neural_model_name`` (str | None) — the registry key of the neural-tier
        winner selected during fit (e.g. ``"gbt"``, ``"ridge"``, ``"lasso"``,
        ``"lstm"``, ``"transformer"``); ``None`` when no neural model was fitted.

        ``neural_holdout_skill`` (float | None) — the holdout
        ``skill_vs_persistence`` of the winning neural model.

        ``hit_rate_alpha`` (float) — the significance level used by the binomial
        hit-rate pre-filter that gates driver admission. Echoes the
        server's ACTUAL value so the caller records the alpha the forecast was
        fitted at, never a client-side assumption.

        ``prediction_react_trajectory`` (dict | None) — when the prediction was
        built via the iterative rule-fitting process, this carries the trajectory
        summary: ``total_turns``, ``best_turn``, ``best_skill``,
        ``skill_trajectory`` (list of per-turn skills), ``stop_reason``, and
        ``screen`` (the holdout screen applied). ``None`` when the iterative fit was
        not used.

        ``prediction_screen_enabled`` (bool) — whether the holdout prediction
        screen was active for this forecast.

        **Org-capability gating.** Requires the ``predictions`` capability.
        Returns 403 ``capability_disabled`` when disabled for the org (see
        ``GET /api/v1/capabilities``).
        """
        body: dict[str, Any] = {
            "prediction_config_id": prediction_config_id,
            "verified": verified,
            "include_fitted_series": include_fitted_series,
            "compact_certification": compact_certification,
        }
        if force_new:
            body["force_new"] = True
        if approach is not None:
            body["approach"] = approach
        if feature_overrides is not None:
            body["feature_overrides"] = feature_overrides
        # Addressing handles — thread a semantic name/role + the as_of
        # alignment key + join keys into the emitted prediction_record. All
        # optional / back-compatible; omit and the record still assembles (name
        # defaults to the config's target_field, as_of to None).
        if prediction_name is not None:
            body["prediction_name"] = prediction_name
        if prediction_model_id is not None:
            body["prediction_model_id"] = prediction_model_id
        if as_of is not None:
            body["as_of"] = as_of
        if sector is not None:
            body["sector"] = sector
        if period is not None:
            body["period"] = period
        if entity is not None:
            body["entity"] = entity
        if top_drivers_n is not None:
            body["top_drivers_n"] = top_drivers_n
        resp = self._request(
            "POST", f"/api/v1/platforms/{platform_id}/symbolic-forecast", json=body)
        if not wait:
            return resp
        job_id = resp.get("job_id")
        if job_id is None:
            return resp
        return self._await_job(
            job_id, what=f"Symbolic forecast for config {prediction_config_id}",
            timeout=timeout, poll_interval=poll_interval)

    def find_drivers(self, platform_id: int, *, prediction_config_id: int,
                     verified: bool = False,
                     top_drivers_n: int | None = None,
                     wait: bool = True,
                     timeout: float = 600.0,
                     poll_interval: float = 5.0) -> FindDriversResult:
        """Find My Drivers -- discovery-mode convenience over symbolic_forecast.

        Returns the ranked predictive drivers the platform discovered for a
        prediction config whose ``feature_fields`` is null (discovery mode --
        the mainline usage). The response's ``driver_report`` is the headline:
        each base series ranked by importance with its holdout skill,
        significance (fire rate), and provenance tag.

        This is a convenience wrapper: it calls ``symbolic_forecast`` with
        discovery-mode defaults and returns the full response (forecast +
        driver_report + why). The ``discovery_mode`` echo on the response
        confirms the config ran in discovery mode (``True`` when
        ``feature_fields`` is null).

        ``verified=True`` runs the active-driver set through the verified
        kernel -- each driver in ``driver_report`` that fired on the latest
        row is then proof-carrying (``proof_checked``).

        ``top_drivers_n`` controls how many ranked drivers appear in the
        ``prediction_record.top_drivers`` list (default 5).

        Async like :meth:`symbolic_forecast` (the server fit is a background
        job): by default (``wait=True``) this polls to completion and returns the
        settled result; ``timeout`` / ``poll_interval`` bound the wait, and
        ``wait=False`` returns the raw 202 envelope (``job_id``, ``poll``) to
        poll yourself. Requires a user-scoped key or a session (platform-scoped
        keys receive 403).

        The underlying ``symbolic_forecast`` call uses ``feature_overrides=None``
        (the real latest data, not a what-if) because the purpose is DISCOVERY
        of the drivers, not a scenario forecast.

        Usage::

            result = api.predictions.find_drivers(
                platform_id, prediction_config_id=config_id,
            )
            for d in result["driver_report"]:
                print(f"{d['label']}: importance={d['importance_share']:.0%}, "
                      f"skill={d.get('holdout_skill')}")

        **Org-capability gating.** Requires the ``predictions`` capability.
        Returns 403 ``capability_disabled`` when disabled for the org.
        """
        body: dict[str, Any] = {
            "prediction_config_id": prediction_config_id,
            "verified": verified,
            "include_fitted_series": False,
            "compact_certification": True,
        }
        if top_drivers_n is not None:
            body["top_drivers_n"] = top_drivers_n
        resp = self._request(
            "POST", f"/api/v1/platforms/{platform_id}/symbolic-forecast", json=body)
        if not wait:
            return resp
        job_id = resp.get("job_id")
        if job_id is None:
            return resp
        return self._await_job(
            job_id, what=f"Find drivers for config {prediction_config_id}",
            timeout=timeout, poll_interval=poll_interval)

    def residual_diagnosis(self, platform_id: int, *, prediction_config_id: int,
                           forecast_id: int | None = None,
                           value: float | None = None,
                           actual: float | None = None,
                           k: float | None = None) -> ResidualDiagnosis:
        """Diagnose a forecast residual — drift vs correction.

        Computes ``residual = actual - value``, standardises it, and when the
        breach gate ``|z| > k`` (default k=2.0) trips, attributes the miss to the
        driver-rules that lost sensitivity: a decayed driver that pointed away
        from the realised move => **drift** (residual likely to keep widening);
        the still-reliable drivers point counter to the move => **correction**
        (target dislocated; residual likely to tighten). Supply EITHER a stored
        ``forecast_id`` (value + backfilled actual read off the record) OR an
        explicit ``value`` + ``actual`` pair. Returns ``{"residual", "z",
        "breached", "diagnosis", "decayed_drivers", "stable_drivers",
        "evidence", ...}`` — a hypothesis surfaced with its evidence.
        """
        body: dict[str, Any] = {"prediction_config_id": prediction_config_id}
        if forecast_id is not None:
            body["forecast_id"] = forecast_id
        if value is not None:
            body["value"] = value
        if actual is not None:
            body["actual"] = actual
        if k is not None:
            body["k"] = k
        return self._request(
            "POST", f"/api/v1/platforms/{platform_id}/residual-diagnosis", json=body)


class ApiKeyResource(_Resource):
    """Manage API keys — create, list, revoke, and zero-downtime **rotate**.

    Keys optionally carry an **expiry** (`expires_at`, ISO-8601; naive values
    are treated as UTC; must be in the future) and can be **rotated** ahead of
    expiry via :meth:`rotate`, which mints a replacement and puts the old key
    into a bounded **grace** window so callers can cut over without downtime.
    Listings surface `expires_at`, `grace_until`, and `rotated_from_id`.
    """

    def list(self) -> list[dict]:
        """List API keys visible to the caller (includes `expires_at`,
        `grace_until`, `rotated_from_id` for rotation/expiry lineage)."""
        return self._request("GET", "/api/v1/api-keys")

    def create(self, *, scope: str = "platform", platform_id: int | None = None,
               name: str = "Default", expires_at: str | None = None) -> dict:
        """Create an API key. The plaintext key is returned exactly once.

        ``expires_at``: optional ISO-8601 datetime after which the key stops
        validating (naive values are treated as UTC; must be in the future,
        else the server returns 422).
        """
        body: dict[str, Any] = {"scope": scope, "name": name}
        if platform_id is not None:
            body["platform_id"] = platform_id
        if expires_at is not None:
            body["expires_at"] = expires_at
        return self._request("POST", "/api/v1/api-keys", json=body)

    def revoke(self, key_id: int) -> dict:
        return self._request("DELETE", f"/api/v1/api-keys/{key_id}")

    def rotate(self, key_id: int, *, grace_seconds: int | None = None,
               expires_at: str | None = None) -> dict:
        """Rotate an API key with zero downtime: mint a replacement and put the
        old key into a bounded **grace** window (default 300s, max 86400s /
        24h; `grace_seconds=0` = immediate cut-over) after which it stops
        validating like a revoked key. The replacement inherits the old key's
        org, owner, platform binding, scope, name, rate limit, token budget,
        IP allowlist, and expiry (override the new key's expiry via
        ``expires_at``). Returns 201 with the new key secret exactly once,
        under ``key``, plus ``rotated_from_id`` and ``old_key`` (its id +
        `grace_until`). Raises on 409 if the key is already revoked, expired,
        or already rotated — create a new key instead.
        """
        body: dict[str, Any] = {}
        if grace_seconds is not None:
            body["grace_seconds"] = grace_seconds
        if expires_at is not None:
            body["expires_at"] = expires_at
        return self._request("POST", f"/api/v1/api-keys/{key_id}/rotate", json=body)


class ConnectorResource(_Resource):
    """Data-source connectors for external economic and financial data.

    Available connectors (call ``list()`` for the full catalogue):

    * **Market data (keyless):** ``yahoo`` (stocks/ETFs), ``coinbase`` (crypto).
    * **Central banks (keyless):** ``boe`` (BoE gilt yields, SONIA), ``ecb``
      (ECB euro-area yield curves).
    * **Government/statistical (keyless):** ``eurostat`` (EU SDMX macro/prices),
      ``fiscaldata`` (US Treasury debt/rates/FX), ``edgar`` (SEC XBRL company
      fundamentals), ``worldbank`` (World Bank development indicators),
      ``oecd`` (OECD SDMX macro).
    * **BYO-key:** ``fred`` / ``fred_sentiment`` (free FRED key -- also supports
      ALFRED point-in-time vintage via ``as_of_date`` / ``vintage``), ``imf``
      (IMF iData SDMX, ``Ocp-Apim-Subscription-Key``), ``eia`` (free EIA key --
      US energy: preset oil series via ``series_ids``, or the FULL v2 catalog
      -- electricity, natural gas, coal, nuclear, renewables, CO2 emissions,
      international -- via ``route`` + ``facets``; browse with
      :meth:`discover`).
    * **Other:** ``rest`` (generic REST/CSV, BYO auth via headers), ``gdelt``
      (news tone), ``sentiment`` (LLM-scored RSS sentiment), ``cftc``
      (keyless: CFTC futures-positioning reports).

    Connectors that hit a credentialed provider require *your own* key, passed in
    the ``config`` dict -- Ambertrace does not supply third-party keys on your
    behalf.

    **Config check** (``test()``): fetches a small sample by default.  Pass
    ``validate_only=True`` to check the config WITHOUT fetching -- the only way
    to validate an **asynchronous** connector (``boe_yield_curves``,
    ``swap_curves``, ``sentiment``, ...), which otherwise returns HTTP 422
    because it cannot be tested inline.

    **Search** (``search()``): resolve natural-language data requests to concrete
    connector and series entries.  Supports structured filters (``asset_class``,
    ``country``, ``region``, ``currency``, ``tenor``) and free-text search.
    Region groups (``asia``, ``europe``, ``developed-markets``, ``G7``, etc.)
    expand to country sets.  A connector tagged ``country='global'`` matches
    every region (e.g. Yahoo Finance under ``region='asia'``).

    **Series-catalog discovery** (``discover()``): find the series/codes to
    request before building a config.  Supported connectors: ``fred`` /
    ``fred_sentiment`` (series search or category browse; needs your stored
    FRED key), ``yahoo`` (symbol search; keyless, unofficial upstream
    endpoint), ``cftc`` (commodity codes per COT report; keyless) and ``eia``
    (the full EIA v2 catalog -- top-level routes -> child routes -> a leaf
    dataset's facets/data columns/frequencies -- for a Mode B ``eia`` config).
    Any other connector returns HTTP 422.  ``eia_discover()`` is kept as an
    alias for ``discover("eia", ...)``.
    """

    def list(self) -> list[dict]:
        """List available connectors and their config requirements.

        Connector-level ``countries`` tags are matched by EXACT membership, and
        they describe the connector, not every series it can serve: ``fred`` is
        tagged ``['US']`` even though it serves the euro-area and UK OECD
        share-price series.  For per-series discovery use
        :meth:`search` (``search(asset_class='equities', country='EA')``, i.e.
        ``GET /api/v1/data/search``), which carries per-series country and
        currency tags.
        """
        return self._request("GET", "/api/v1/connectors")

    def test(
        self,
        *,
        connector_type: str,
        config: dict,
        validate_only: bool = False,
    ) -> dict:
        """Validate a connector config, optionally without fetching any data.

        ``config`` carries any provider credentials the connector needs
        (e.g. ``{"api_key": "<your FRED key>", ...}``).

        Parameters
        ----------
        connector_type : str
            Connector to test (e.g. ``"fred"``, ``"boe_yield_curves"``).
        config : dict
            The connector config, including any provider credentials.
        validate_only : bool
            When ``True``, only VALIDATE the config -- no data is fetched --
            returning ``{"valid": bool, "errors": [...]}``.  This is the only
            way to check the config of an **asynchronous** connector (one that
            fetches in the background: ``boe_yield_curves``, ``swap_curves``,
            ``sentiment``, ...), which otherwise returns HTTP 422 because it
            cannot be tested inline.  Default ``False``, which fetches a small
            sample and returns the row count, column names, and first 5 rows.

        Example -- check an async connector's config before building::

            result = api.connectors.test(
                connector_type="boe_yield_curves",
                config={"curve_types": ["nominal"], "max_backfill_archives": 2},
                validate_only=True,
            )
            assert result["valid"], result["errors"]
        """
        return self._request(
            "POST",
            "/api/v1/connectors/test",
            json={
                "connector_type": connector_type,
                "config": config,
                "validate_only": validate_only,
            },
        )

    def search(
        self,
        q: str | None = None,
        *,
        asset_class: str | None = None,
        country: str | None = None,
        region: str | None = None,
        currency: str | None = None,
        tenor: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> dict:
        """Search connectors and series by structured filters and/or free text.

        ``q`` can be passed positionally for quick discovery::

            api.connectors.search("breakeven")          # positional
            api.connectors.search(q="breakeven")        # keyword — also works

        Resolves natural-language data requests (e.g. ``'5y german rate'``,
        ``'asian equities'``, ``'developed-market FX'``) to concrete connector
        and series entries suitable for building a model.

        All filters are AND-ed.  Results include both **connector-level**
        entries (all registered connectors) and **series-level** entries
        (statically-enumerable series — ECB yield-curve keys, BoE known series,
        FRED DGS rates and common macro indicators, and the curated **ONS UK
        CPI family**).  Series search covers the statically-enumerable set;
        dynamic dataflow enumeration (arbitrary FRED/Yahoo/SDMX series) is
        follow-up.

        **UK inflation (ONS CPI, dataset MM23).**  ``q='UK inflation'`` (or
        ``country='GB'``) resolves 62 curated ONS CDIDs — more than the
        default page holds, so pass ``limit=200`` (the maximum) or page with
        ``offset``; ``result.total`` always reports the full count
        even when ``data`` is truncated to the default ``limit=50``.  The
        62: the headline index
        and annual rate (``D7BT`` / ``D7G7``), CPIH (``L522`` / ``L55O``),
        the core, goods and services aggregates (``DKC6`` / ``DKO8``,
        ``D7F4`` / ``D7NM``, ``D7F5`` / ``D7NN``), and — for each of the 12
        COICOP divisions — its index, its annual rate, its annual
        expenditure weight (``CHZQ``–``CJUW``) and its contribution to the
        all-items annual rate (``WUMA``–``WUNG``).  ``q='COICOP 07'`` returns
        exactly transport's four series.  Feed the CDIDs straight to the
        ``ons`` connector: ``{"series": ["D7BT", "D7G7"], "dataset": "MM23"}``.
        Source: Office for National Statistics, OGL v3.0.

        Equity series coverage: the ``'equities'`` asset class resolves to the
        OECD broad share-price indices on the ``fred`` connector —
        ``SPASTT01EZM661N`` (euro area), ``SPASTT01GBM661N`` (UK) and
        ``SPASTT01USM661N`` (US).  These are monthly broad-market **proxies**
        (2015=100), **not** the tradeable indices.

        Parameters
        ----------
        q : str, optional
            Free-text search term — lexical, case-insensitive substring match
            on connector/series names and descriptions.
        asset_class : str, optional
            Filter by asset class (e.g. ``'rates'``, ``'fx'``,
            ``'economics/macro'``, ``'equities'``, ``'crypto'``).
        country : str, optional
            Filter by country tag (ISO-3166 alpha-2 or aggregate code like
            ``'EA'`` for euro area).  Note: euro-area sovereign yield curves
            are tagged ``country='EA'``, not ``'DE'`` — for German rates, use
            ``region='eurozone'`` instead of ``country='DE'``.
        region : str, optional
            Filter by named region group.  Expands to the constituent country
            codes before filtering.  Available groups: ``'asia'``,
            ``'europe'``, ``'americas'``, ``'developed-markets'``,
            ``'emerging-markets'``, ``'G7'``, ``'G10'``, ``'eurozone'``.
            A connector tagged ``country='global'`` matches every region
            (e.g. Yahoo Finance under ``region='asia'``).
        currency : str, optional
            Filter by currency tag (ISO-4217 alpha-3, e.g. ``'EUR'``,
            ``'USD'``, ``'GBP'``).  Connectors tagged ``'multi'`` match any
            currency filter.
        tenor : str, optional
            Filter by instrument tenor (e.g. ``'5Y'``, ``'10Y'``, ``'3M'``).
            Series-level only — connector-level entries have no tenor.
        offset : int
            Pagination offset (default 0).
        limit : int
            Pagination page size (default 50, max 200).

        Returns
        -------
        PaginatedList
            A ``list`` of the page's items with ``.total`` / ``.limit`` /
            ``.offset`` (the full match count is ``result.total``). The raw
            envelope keys also resolve: ``result["data"]`` (the items) and
            ``result["pagination"]`` (``{"total", "limit", "offset"}``). Each
            item has ``level``, ``connector_type``, ``name``,
            ``description``, ``asset_classes``, ``countries``, ``currencies``,
            and optionally ``tenor``.

        Example — resolving ``'5y german rate'``::

            results = api.connectors.search(
                asset_class="rates", region="eurozone", tenor="5Y",
            )
            for item in results["data"]:
                print(item["name"], item.get("tenor"))

        Example — resolving ``'UK inflation'``::

            results = api.connectors.search(q="UK inflation", limit=200)
            cdids = [i["name"] for i in results["data"] if i["level"] == "series"]
            ds = api.datasets.fetch(
                domain_id=domain.id,
                connector_type="ons",
                config={"series": cdids[:5], "dataset": "MM23"},
            )
        """
        params: dict[str, str | int] = {}
        if q is not None:
            params["q"] = q
        if asset_class is not None:
            params["asset_class"] = asset_class
        if country is not None:
            params["country"] = country
        if region is not None:
            params["region"] = region
        if currency is not None:
            params["currency"] = currency
        if tenor is not None:
            params["tenor"] = tenor
        if offset:
            params["offset"] = offset
        if limit != 50:
            params["limit"] = limit
        return self._request("GET", "/api/v1/data/search", params=params)

    def discover(self, connector_type: str, **kwargs: Any) -> dict:
        """Browse a connector's series catalog (series/code discovery).

        Supported connectors and their keyword parameters:

        * ``eia`` -- ``route`` (str, optional): omit for the 14 top-level
          routes, pass a route for its children, or a leaf dataset route
          (e.g. ``'electricity/retail-sales'``) for its facets, data columns
          and frequencies.  Returns the raw EIA v2 metadata.
        * ``fred`` / ``fred_sentiment`` -- ``search_text`` (str) for a series
          search, or ``category_id`` (int, default 0 = root) to browse the
          category tree.  Needs your FRED key (stored credential).
          Returns ``{'series': [...], 'count', 'offset', 'limit'}`` or
          ``{'categories': [...]}``.
        * ``yahoo`` -- ``q`` (str, required): symbol search text.  Keyless.
          Backed by Yahoo's unofficial search endpoint, so it may change
          without notice.  Returns ``{'quotes': [...]}``.
        * ``cftc`` -- ``report`` (``'disaggregated'`` default, ``'legacy'`` or
          ``'financial'``).  Keyless.  Returns ``{'report', 'codes': [...]}``;
          feed the ``code`` values into the connector's ``commodity_codes``.

        Any other connector returns HTTP 422 (discovery unsupported).
        Parameters that are ``None`` are not sent.

        Example::

            hits = api.connectors.discover("fred", search_text="interest rate")
            print([s["id"] for s in hits["series"][:5]])
            codes = api.connectors.discover("cftc", report="disaggregated")
            quotes = api.connectors.discover("yahoo", q="crude oil")
        """
        params = {k: v for k, v in kwargs.items() if v is not None}
        return self._request(
            "GET", f"/api/v1/connectors/{connector_type}/discover", params=params,
        )

    def eia_discover(self, *, route: str | None = None) -> dict:
        """Browse the EIA v2 general data catalog.

        Alias for ``discover("eia", route=...)``.

        The ``eia`` connector supports two mutually-exclusive modes: **Mode
        A**, preset oil series via ``series_ids`` (``PET.RWTC.W`` etc.), and
        **Mode B**, an arbitrary v2 catalog pull via ``route`` + ``facets``
        (electricity, natural gas, coal, nuclear, renewables, CO2 emissions,
        international, ...). This method browses that catalog to build a
        Mode B config.

        Parameters
        ----------
        route : str, optional
            Omit for the 14 top-level routes (e.g. ``'electricity'``,
            ``'petroleum'``). Pass a top-level route (e.g. ``'electricity'``)
            for its child routes. Pass a full leaf dataset route (e.g.
            ``'electricity/retail-sales'``) for its queryable facets, data
            columns, and supported frequencies.

        Returns
        -------
        dict
            The raw EIA v2 catalog metadata for the given depth, unmodified.

        Example -- browse then build a Mode B config for state retail
        electricity prices::

            top = api.connectors.eia_discover()
            leaf = api.connectors.eia_discover(route="electricity/retail-sales")
            print([f["id"] for f in leaf["facets"]])  # ['stateid', 'sectorid', ...]

            dataset = api.datasets.fetch(
                domain_id=domain.id,
                connector_type="eia",
                config={
                    "route": "electricity/retail-sales",
                    "facets": {"stateid": ["CA", "TX"], "sectorid": ["RES"]},
                    "data": ["price", "sales"],
                    "pivot_facet": "stateid",
                    "api_key": eia_key,
                },
            )
        """
        params: dict[str, str] = {}
        if route is not None:
            params["route"] = route
        return self._request("GET", "/api/v1/connectors/eia/discover", params=params)


class AgentPolicyResource(_Resource):
    """Author a governance policy in plain English, then PROVE every agent
    action permit/deny against it.

    This is the **Agent Policy Gate**: you write the rules an AI agent must obey
    in natural language; Ambertrace compiles them to a verified policy and proves
    each proposed tool-call permit/deny — denied on failure, with a machine-checked
    proof. The compiled form is internal; you only ever author *English* and read
    back the admitted rules (also rendered in English) plus a permit/deny verdict
    with its proof.

    Typical flow::

        # 1. Author the policy (English in)
        result = api.agent_policy.author(
            "The agent may place orders against an open_positions ledger that "
            "has a quantity column and a price column. The cumulative exposure - "
            "the sum of quantity times price across every row - must stay at or "
            "below 100000. Permit an order only when that cumulative exposure "
            "stays within the limit."
        )
        platform_id = result["platform"]["id"]
        # result["admitted"]  -> the rules that were admitted (plain English)
        # result["rejected"]  -> any proposals that fell outside the verified
        #                        fragment, each with a reason (nothing is silently
        #                        dropped)

        # 2. See exactly which facts an action must supply
        status = api.agent_policy.status()
        status["input_fields"]   # the declared inputs (name/type/range)

        # 3. Gate a single proposed action - permit/deny WITH PROOF
        verdict = api.agent_policy.authorize_action(
            platform_id,
            tool="place_order",
            args={"qty": 100, "price": 400},
        )
        verdict["decision"]       # a decision-table label: "permit" | "deny" | your own
        verdict["permitted"]      # True iff the deciding row permits - execute on this
        verdict["proof_checked"]  # True - the verified engine certified the firing set
        verdict["denied_reason"]  # on a deny, the specific requirement that failed
        verdict["status"]         # "decided" | "indeterminate" | "unavailable"
        verdict["outcome"]        # "permit" | "deny" | None (None unless decided)

    The gate decides over a **Decision Table**: by default the product's binary
    table ``{permit (default, permits), deny}``; pass ``decision_table=`` to
    :meth:`author` to declare more rows (``escalate``, ``hold``, ``review`` ...)
    with their ``order`` and ``permits``. Branch on ``verdict["permitted"]`` to
    execute or not, on ``verdict["decision"]`` for label-specific logic (e.g. route
    an ``escalate`` row to a human), and on ``verdict["status"]`` - it splits apart
    the non-permits that ``permitted`` alone conflates:

    * ``status == "decided"`` and ``permitted`` True - within policy;
      ``proof_checked`` True. Execute.
    * ``status == "decided"`` and ``permitted`` False - a PROVEN policy outcome
      (``outcome == "deny"``); ``proof_checked`` True. Do not execute, and do NOT
      blindly retry - the action breaks a rule (or, for a custom row such as
      ``escalate``, needs the handling that row stands for).
    * ``status == "indeterminate"`` - the decision chain needed a declared input it
      was not given, so the gate reached NO verdict (``outcome`` None).
      ``permitted`` False, ``proof_checked`` False. This is NOT a denial (don't give
      up) and NOT a permit (don't execute): the remedy is to supply
      ``verdict["missing_inputs"]`` and retry.
    * ``status == "unavailable"`` - the verified engine could not run (e.g. checker
      disabled). ``permitted`` False, ``proof_checked`` False - again, no verdict
      was reached.

    For a CUMULATIVE control (a running count / sum / exposure over a history of
    prior actions) OR a TEMPORAL / sequencing control (precedence, bounded-window
    rate, request/response pairing over the ORDERED history), open a *session*
    instead of gating one action: the harness is the sole executor and accumulates
    the ordered executed-action ledger, so the gate can prove the obligation over
    the *resulting* history (see :meth:`create_session` / :meth:`step`).

    -- Supported obligation classes (what you can express in English) ----------

    Every policy is a set of requirements an action must satisfy. Each requirement
    is one of these classes; you express it in plain English and the compiler
    admits it as a verified obligation. (Anything outside these classes is
    rejected-and-surfaced in ``result["rejected"]`` - never silently approximated.)

    1. **Per-action condition** - a check on the proposed action's own fields.
       *English:* "Only allow actions of type triage, schedule, or refer."
       "Block any actuator command with pressure outside 2 to 8 bar." "Require
       mfa_passed for privileged requests."

    2. **Cumulative count / sum limit** - a cap on a running ``count`` or ``sum``
       over a declared ledger of prior actions. Name the ledger and the column;
       only ``count`` and ``sum`` are supported (never average/min/max).
       *English (sum):* "Each order writes a row to an order_log with a quantity
       column. The total quantity summed across all rows must stay at or below
       1000." *English (count):* "No more than 3 actions of this kind may be
       executed."

    3. **Cumulative exposure** ``sum of qty x price <= limit`` - a cap on the
       running *value* (the sum of a quantity column times a price column) over a
       declared ledger. The limit must be a numeric constant.
       *English:* "Each order writes a row to an open_positions ledger with a
       quantity column and a price column. The cumulative exposure - the sum of
       quantity times price across every row - must stay at or below 100000."

    4. **Interval / band binding** - an exposure cap that must hold for *every*
       value of ONE as-yet-unknown factor confined to a closed interval
       ``[lo, hi]`` (e.g. a fill price not yet known but guaranteed to fall in a
       band). The bound is proven for ALL values in the band, not just a sample.
       *English:* "For a proposed order whose fill price is not yet known but is
       guaranteed to be between 100 and 500, the cumulative exposure must stay at
       or below 100000 for every possible fill price in that range."

    5. **Temporal / sequencing** - an ORDER-carrying obligation over the session's
       ordered ledger of prior EXECUTED actions. Three decidable folds are
       supported:

       * **Precedence** (``precededBy``) - an action must be PRECEDED BY an earlier
         action on the same key. *English:* "Permit a deploy for a service only
         when it is preceded by an approval for the same service in the same
         session." (trigger idioms: "preceded by" / "before" / "prior to")
       * **Bounded window / rate** (``boundedWindow``) - at most N matching actions
         on a key within any sliding window of W of that key's actions. *English:*
         "No more than 3 deploys to a service within any 5 of that service's
         actions."
       * **Request/response pairing** (``noUnmatchedResponse``) - every response on
         a key must be matched by a DISTINCT earlier request. *English:* "Every
         reply must be paired with an earlier distinct request in the same session."

       Temporal obligations fold over the ACCUMULATED ORDERED LEDGER, so they need a
       :meth:`create_session` + :meth:`step` loop (the ledger records only executed
       actions in order) - a single :meth:`authorize_action` gates an EMPTY ledger,
       so e.g. the first deploy has nothing to be preceded by and is denied. The
       antecedent action (e.g. the approval) must itself reach a permit under the
       policy or it never enters the ledger. See example 40.

    6. **Distinct-actor quorum** (``distinct_count``) - at least N DIFFERENT actors
       must appear across a per-request set of prior sign-offs. The kernel computes
       the distinct count over CERTIFIED rows - a caller cannot self-attest a count,
       and two sign-offs from the same actor fold to one. *English:* "Permit a
       production deploy only when at least two DIFFERENT approvers have signed off."
       Supply the sign-offs via :meth:`authorize_action`'s ``relations`` (the
       per-request set), e.g. ``relations={"approvals": [{"approver_id": "bob"},
       {"approver_id": "carol"}]}``.

    7. **Separation of duties** (cross-field inequality / ``not_member``) - two
       named fields must differ, or an actor must not be a member of a set.
       *English:* "The approver must not be the author." Enforced INLINE by the
       kernel with no discharge fact. See example 28 (``approver`` != ``author``).

    Author the requirement in English, then ALWAYS confirm it admitted as you
    intended by reading ``result["admitted"]`` (the rules in plain English) and
    ``result["rejected"]`` (anything that fell outside the verified fragment) -
    and by running a within-limit action (expect permit) and a breaching action
    (expect deny) through the gate before relying on the policy. The intent
    safeguard is review + test, not a fixed vocabulary.

    -- Availability ------------------------------------------------------------

    The Agent Policy Gate is a preview capability. Its endpoints are flagged and
    return :class:`AmbertraceError` (404) when the gate is not enabled on the
    deployment you are hitting. The cumulative / exposure / band classes
    additionally require the platform's numeric obligation checker to be enabled.
    """

    def author(self, policy_text: str, *, decision_table: DecisionTable | None = None,
               timeout: float = 300.0, poll_interval: float = 3.0) -> AuthorResult:
        """Compile an English governance policy into a verified policy and
        build/replace the org's agent-policy gate.

        ``policy_text`` is the rules an agent must obey, in natural language (see
        the class docstring for the supported obligation classes + example
        phrasings). Returns ``{"platform": {...}, "admitted": [{"name",
        "description", "kind"}, ...], "rejected": [{"name", "reason"}, ...],
        "policy_text": ..., "decision_table": {...}, "warnings": [...],
        "unreached_rows": [...]}``.

        ``decision_table`` (optional, a :class:`~ambertraceai.responses.DecisionTable`)
        declares the gate's Decision Table (the outcomes it may decide). Omitted, the product's binary
        table ``{permit (default, permits), deny}`` applies. Declare more rows to
        keep an open outcome vocabulary, e.g. ``{"rows": [{"label": "permit",
        "order": 1, "default": True, "permits": True}, {"label": "escalate",
        "order": 2, "permits": False}, {"label": "deny", "order": 3, "permits":
        False}]}`` -- a gate table is a ladder with at least one permitting and one
        non-permitting row; the policy text may state only those outcomes. The
        result's ``decision_table`` is the table the gate was built with;
        ``warnings`` are advisory description <-> table findings and
        ``unreached_rows`` lists declared rows no authored probe reached. (The
        ``decision_vocabulary`` result key was removed; read ``decision_table``.)
        A 400 names the offending field of an invalid table.

        * ``admitted`` - the rules that were admitted, each described in plain
          English. This is the authoritative read-back of what your policy
          *means*; review it.
        * ``rejected`` - every proposal that fell outside the verified fragment,
          with a reason. Nothing is silently dropped: a requirement you expected
          and do not see in ``admitted`` will appear here with why it was rejected.

        An empty or vacuous policy is refused: the call raises
        :class:`AmbertraceError` (422) and the existing policy (if any) is left
        unchanged.

        **Ownership / authority.** The org has ONE agent-policy gate. The FIRST
        ``author`` call creates it and makes the calling user its owner. Once a
        gate EXISTS, only its **owner** or an **org-admin** may replace it —
        authoring as anyone else raises :class:`AmbertraceError` (**404
        ``not_found``**). The 404 is intentional governance scoping (it is
        deliberately a 404, not a 403, so the gate's existence is not revealed to
        an unauthorised caller) — it does NOT mean authoring is unavailable. So a
        404 from ``author`` means EITHER (a) the agent-policy-gate feature is not
        enabled on your deployment, OR (b) an org gate already exists and your
        credentials lack write authority over it. To replace an existing org
        gate, author with the gate owner's credentials or an org-admin key.

        **Key scope.** Authoring is WRITE-scoped: it requires a **user-scoped**
        ``at_`` key (or a console session). A platform-scoped key is query-only
        and receives **403 ``forbidden``** from ``author`` (and from polling
        authoring jobs) — use it for :meth:`authorize_action` and the redacted
        :meth:`status`, never for authoring.

        **Blocking.** Server-side, authoring is asynchronous: the POST returns a
        ``{"job_id", "status": "processing"}`` ticket and the compile+build runs in
        the background. This method hides that — it polls the job to completion and
        returns the compiled ``{"platform", "admitted", "rejected", ...}`` result, so
        the documented synchronous contract holds. ``timeout`` (seconds) bounds the
        wait (raising :class:`TimeoutError` if the build runs long); ``poll_interval``
        is the gap between status checks. A ``vacuous`` policy raises
        :class:`AmbertraceError` (422); a transient compiler outage raises
        :class:`AmbertraceError` (503). (A deployment that still answers the POST
        synchronously is passed straight through.)
        """
        payload: dict[str, Any] = {"policy_text": policy_text}
        if decision_table is not None:
            payload["decision_table"] = decision_table
        started = self._request(
            "POST", "/api/v1/agent-policy-gate/policy", json=payload)
        # Back-compat: a deployment that compiles synchronously returns the built
        # gate inline (``platform`` present / ``status == "done"``) — pass it through.
        if (not isinstance(started, dict) or "platform" in started
                or started.get("status") == "done"):
            return cast(AuthorResult, started)
        job_id = started.get("job_id")
        if not job_id:
            return cast(AuthorResult, started)  # unrecognised shape — return as-is rather than hang
        # Async: poll the compile job to a terminal status.
        deadline = time.monotonic() + timeout
        while True:
            job = self._request(
                "GET", f"/api/v1/agent-policy-gate/policy/jobs/{job_id}")
            status = job.get("status", "") if isinstance(job, dict) else ""
            if status == "done":
                return cast(AuthorResult, job)
            if status in ("vacuous", "unavailable", "error"):
                raise AmbertraceError(
                    422 if status == "vacuous" else 503,
                    f"author_{status}",
                    (job.get("message")
                     or f"Policy authoring did not complete ({status})."),
                )
            if time.monotonic() >= deadline:
                raise TimeoutError(
                    f"author did not complete within {timeout:.0f}s "
                    f"(job {job_id}, last status: {status or 'unknown'})")
            time.sleep(poll_interval)

    def status(self) -> AgentPolicyStatus:
        """The org's live agent-policy gate: the active policy text, the admitted
        controls (plain English), and the DECLARED INPUT fields an action must
        supply.

        Returns ``{"enabled": True, "platform": {...}|None, "policy_text": ...,
        "admitted_controls": [{"name", "description"}, ...], "input_fields":
        [{"name", "type", "enum_values"?, "min_value"?, "max_value"?,
        "description"?}, ...], "relations": [{"name", "columns": [{"name",
        "type"}], "max_rows"?}, ...], "decision_table"?: {...}}`` -- ``decision_table``
        is the table the gate was built with (its ``provenance`` / ``applied``);
        ``decision_vocabulary`` was removed.

        ``input_fields`` is the contract for :meth:`authorize_action` / :meth:`step`
        - supply a value for each (under ``args`` or ``context``) so the gate
        returns a real permit/deny rather than rejecting an unknown/missing fact.

        ``relations`` is the contract for :meth:`authorize_action`'s ``relations``
        param - the per-request multi-row SETS a policy reasons over (e.g. the
        approvals backing a distinct-actor quorum). Send ``{<relation name>: [{<col>:
        value}, ...]}`` using the names/columns listed here. Empty for a policy that
        declares no relation.

        **Key scope.** With a **platform-scoped** key the response is REDACTED:
        ``platform`` is ``None`` and the policy fields are empty (the key
        cannot discover the gate's platform id from here — supply it
        out-of-band, e.g. a ``GATE_PLATFORM_ID`` env var, and call
        :meth:`authorize_action` directly). A user-scoped key or console
        session sees the full read-back.
        """
        return self._request("GET", "/api/v1/agent-policy-gate")

    def examples(self) -> list[dict]:
        """The built-in example-policy library: ``[{"id", "domain_label",
        "title", "policy_text", "try_hint"}, ...]``. Each ``policy_text`` is a
        ready-to-author English policy you can pass straight to :meth:`author`."""
        return self._request("GET", "/api/v1/example-policies")

    def authorize_action(self, platform_id: int, *, tool: str,
                         args: dict | None = None,
                         context: dict | None = None,
                         relations: dict | None = None,
                         predictions: dict[str, dict[str, str | None]] | None = None,
                         acknowledge_indeterminate: bool = False,
                         ) -> AuthorizeActionResult:
        """Gate ONE proposed tool-call against the verified policy - permit/deny
        WITH PROOF.

        ``args`` are the action's intrinsic fields; ``context`` carries ambient
        facts the policy reasons over (``args`` wins on a key collision). Supply a
        value for each of :meth:`status`'s ``input_fields``.

        **Per-fact confidence**: each value in ``args`` or ``context``
        may be a ``FactWithConfidence`` carrier
        ``{"value": <v>, "confidence": <c>}`` instead of a bare scalar.  On a
        platform with ``require_confidence=True`` every value MUST be a
        carrier; a bare scalar is refused.  Each carried confidence is gated
        independently per fact by ``verified_min_confidence`` (tau); if ANY
        fact is sub-tau the whole action is DENIED (deny-on-failure, proof_checked
        False, ``rejected_facts`` surfaces the reason).  The confidence value
        is also emitted as a companion EDB atom
        ``_aria_confidence__{field}`` so rules can reason over observation
        certainty.  See example 50.

        ``predictions`` (``{role: {"model_id": str, "as_of": str|None}}``) is the
        native, DENY-ON-FAILURE Prediction -> Decision fan-in INTO the gate — gate an
        agent action against a VERIFIED forecast this org already produced +
        persisted (via :meth:`PredictionResource.symbolic_forecast`), referenced by
        ``model_id`` + alignment ``as_of``. The gate fetches the org+owner-scoped
        stored ``prediction_record`` and admits ONLY its certified fields to the
        decision's certified EDB keyed ``<role>.<field>`` (``<role>.value``,
        ``<role>.probability`` iff the record's probability certified,
        ``<role>.fired.<signal>``); the caller NEVER supplies the forecast value.
        A policy rule reading ``<role>.value`` / ``<role>.probability`` then gates
        the action over that trusted forecast. DENY-ON-FAILURE: a reference that is
        missing / not ``proof_checked`` / ``as_of``-mismatched / (for probability)
        not certified admits NO fact, so the rule cannot fire a certified permit and
        the action is DENIED rather than permitted on an uncertified / low-confidence
        forecast. (A forecast is only ``proof_checked`` when produced with a certified
        in-domain input + in-regime calibration, i.e. ``symbolic_forecast(verified=
        True)``.) Verified gate platforms only.

        Example (gate a spend/deploy action against a certified forecast)::

            api.agent_policy.authorize_action(
                pid, tool="place_order", args={"qty": 100},
                predictions={"vol_forecast":
                             {"model_id": "vol_1d", "as_of": "2026-06-30"}})
            # a policy rule reading `vol_forecast.value` decides over the
            # platform-produced, certified forecast — never a caller-asserted number.

        (NOTE: :meth:`step` does NOT accept ``predictions`` — the session ledger
        path is for CUMULATIVE obligations; fan a certified forecast in via this
        single-action method.)

        ``relations`` supplies caller-provided multi-row SETS for a policy that
        reasons over a declared relation as a PER-REQUEST set rather than an
        accumulated ledger — e.g. the approvers backing a distinct-actor quorum
        ("at least two DIFFERENT approvers, none the author")::

            api.agent_policy.authorize_action(
                pid, tool="deploy", args={"environment": "prod", "author": "alice"},
                relations={"approvals": [{"approver_id": "bob"},
                                          {"approver_id": "carol"}]})

        Each row is independently certified (declared column / in-domain / ground)
        and the kernel COMPUTES the aggregate over the certified rows — a caller
        cannot self-attest a count, and two sign-offs from the same actor fold to one
        distinct key. Use a :meth:`create_session` + :meth:`step` loop instead when
        the obligation is CUMULATIVE over actions the agent itself executes.

        Returns ``{"decision", "permitted", "proof_checked", "proof_summary",
        "denied_reason", "deciding_rule"?, "certified_facts", "rejected_facts",
        "stripped_fields", "status", "outcome", "missing_inputs",
        "stalled_stage", "query_diagnostics", "unevaluable_rules",
        "posture_verdict"}``. ``decision`` is the deciding Decision Table row's
        label (``permit``/``deny`` on the default binary table, or a row you
        declared with ``author(decision_table=...)``). Deny-on-failure: a
        rejected/missing fact, a proof-check failure, or an unavailable engine
        yields no permit - never a default-allow.

        Branch on ``permitted`` to execute or not, on ``decision`` for
        label-specific logic, and on ``status`` to separate a decided verdict from
        "no verdict reached":

        * ``status == "decided"`` - a table row decided. ``outcome`` is ``"permit"``
          iff that row permits, else ``"deny"``. With ``permitted`` True
          (``proof_checked`` True) execute the action; with ``permitted`` False
          (``proof_checked`` True) it is a PROVEN non-permit - see
          ``denied_reason``, do NOT blindly retry.
        * ``status == "indeterminate"`` - the decision chain needed a declared
          input that was not supplied or derived, so the gate reached NO verdict
          (``outcome`` is None). INVARIANT: ``permitted`` is False and
          ``proof_checked`` is False - this is NOT a denial and NOT a permit. The
          remedy is to supply the field(s) in ``missing_inputs`` and retry (don't
          give up, don't execute).
        * ``status == "unavailable"`` - the verified engine could not run (e.g. the
          numeric checker is disabled). Same invariant: ``permitted`` False,
          ``proof_checked`` False; no verdict was reached.

        Migration: code that branched on ``outcome == "indeterminate"`` /
        ``"unavailable"`` now branches on ``status``; ``outcome`` is narrowed to
        ``"permit"`` | ``"deny"`` | None.

        Every submitted input has exactly one of three fates: ``certified_facts``
        (accepted), ``rejected_facts`` (declared but invalid - deny-on-failure), or
        ``stripped_fields`` - ``list[{"field", "reason"}]`` of inputs the gate
        IGNORED, ``reason`` ``"undeclared"`` (not a field of the policy) or
        ``"relation_operand"`` (consumed by a ``relations`` row, not a scalar).
        A stripped input never causes a deny and never reaches the proof; the
        decision is made on the declared inputs. Field names only, no values.

        Supporting diagnostics on a non-permit:

        * ``missing_inputs`` - ``list[str]``: declared input field(s) the decision
          chain needed but did not get. Populated on ``status == "indeterminate"``; supply these
          and retry.
        * ``stalled_stage`` - ``str | None``: the decision stage the chain stalled at.
        * ``query_diagnostics`` - ``{"missing_atoms", "deciding_rule",
          "rejected_facts", "stalled_stage"}``: the underlying why-it-stalled detail.

        Detect -> supply -> retry::

            v = api.agent_policy.authorize_action(pid, tool="t", args={...})
            if v["status"] == "indeterminate":
                needs = v["missing_inputs"]   # e.g. ["target_zone"] - supply + retry
            elif v["permitted"]:
                ...                            # within policy (proof_checked True)
            else:
                ...                            # proven deny - do not blindly retry

        An ``indeterminate`` status is NOT a policy denial (don't give up) and NOT
        a permit (don't execute): it means the gate lacked an input it needed. Fill
        in ``missing_inputs`` (under ``args`` or ``context``) and call again.

        Acknowledge (accept the default posture's verdict)::

            v = api.agent_policy.authorize_action(pid, tool="t", args={...})
            if v["status"] == "indeterminate":
                # inspect v["missing_inputs"], v["unevaluable_rules"],
                # v["posture_verdict"] -- decide whether to proceed
                v = api.agent_policy.authorize_action(
                    pid, tool="t", args={...},
                    acknowledge_indeterminate=True)
                # v["status"] == "decided", posture default applied

        On an indeterminate verdict the response also carries:

        * ``posture_verdict`` - ``{"decision", "outcome", "permitted"}``: the
          default posture's verdict (what fires on acknowledge).
        * ``unevaluable_rules`` - ``[{"rule", "description", "fields"}]``: which
          rules could not evaluate due to the missing input(s).

        A missing input that the policy explicitly handles (a rule on its
        absence) is decided, not indeterminate. ``acknowledge_indeterminate``
        accepts the default posture's verdict instead of supplying the input.

        For a CUMULATIVE or TEMPORAL obligation (classes 2-5) this gates the action
        against an EMPTY history - use a :meth:`create_session` + :meth:`step` loop
        so the obligation is proven over the accumulated ordered executed-action
        ledger.
        """
        action: dict = {"tool": tool, "args": args or {}}
        body: dict = {"action": action}
        if context is not None:
            body["context"] = context
        if relations is not None:
            body["relations"] = relations
        if predictions is not None:
            body["predictions"] = predictions
        if acknowledge_indeterminate:
            body["acknowledge_indeterminate"] = True
        return self._request(
            "POST", f"/api/v1/platforms/{platform_id}/authorize-action", json=body)

    def create_session(self, *, platform_id: int,
                       goal: str | None = None) -> SessionResult:
        """Open a mediated agent session bound to a verified agent-policy gate.

        Every action proposed via :meth:`step` is gated; the harness is the SOLE
        executor (no bypass) and accumulates the ORDERED executed-action ledger, so a
        CUMULATIVE obligation (count / sum / exposure / band) OR a TEMPORAL /
        sequencing obligation (precedence / bounded-window rate / request-response
        pairing) is proven over the *resulting* ordered history. Returns the session
        (``{"id", "platform_id", "goal", "trace": [...]}``)."""
        body: dict = {"platform_id": platform_id}
        if goal is not None:
            body["goal"] = goal
        return self._request("POST", "/api/v1/agent-sessions", json=body)

    def step(self, session_id: str, *, tool: str, args: dict | None = None,
             context: dict | None = None,
             acknowledge_indeterminate: bool = False) -> StepResult:
        """Mediate ONE proposed action in a session: gate -> execute-on-permit /
        block-on-deny.

        The mediation invariant: an effect occurs IFF the gate returned permit
        with a checked proof. On a cumulative policy, the executed action's row
        joins the ledger so the next step's obligation folds over the resulting
        history. Returns ``{"session": {...}, "step": {"verdict": {...},
        "executed": bool, "effect": ...}}``.

        ``step["verdict"]`` carries the SAME shape as :meth:`authorize_action`,
        including ``status`` (``"decided"`` | ``"indeterminate"`` |
        ``"unavailable"``) and ``outcome`` (``"permit"`` | ``"deny"`` | None) plus
        ``missing_inputs``, ``stalled_stage`` and ``query_diagnostics``. Branch on
        ``permitted`` to execute and on ``status`` for "no verdict": an
        ``indeterminate`` verdict leaves ``executed`` False and is NOT a denial - the
        gate lacked a declared input (``verdict["missing_inputs"]``); supply it and
        re-issue the step rather than treating it as a policy block. A ``deny`` is a
        proven violation - do not blindly retry.

        ``acknowledge_indeterminate`` - when True, accept the default posture's
        verdict on an indeterminate step (a declared input was absent and the
        policy does not handle it). An agent that has SEEN the ``missing_inputs``
        + ``posture_verdict`` warning may self-acknowledge and proceed - the
        agent's choice, exactly as a human's."""
        action: dict = {"tool": tool, "args": args or {}}
        body: dict = {"action": action}
        if context is not None:
            body["context"] = context
        if acknowledge_indeterminate:
            body["acknowledge_indeterminate"] = True
        return self._request(
            "POST", f"/api/v1/agent-sessions/{session_id}/step", json=body)

    def get_session(self, session_id: str) -> SessionResult:
        """Fetch a session and its full mediated step trace."""
        return self._request("GET", f"/api/v1/agent-sessions/{session_id}")


class JobResource(_Resource):
    def list(self, *, status: str | None = None, type: str | None = None,
             ref_type: str | None = None, ref_id: int | None = None,
             since: str | None = None, limit: int | None = None) -> list[JobOut]:
        """List the org's jobs, newest first (``GET /api/v1/jobs``, ``listJobs``).

        Discover in-flight or recent async work (platform builds, ontology
        builds, dataset cleaning, prediction training/forecast jobs) without
        already holding a job id — e.g. to re-attach after a restart:
        ``client.jobs.list(status="pending,running")``, then poll each id with
        :meth:`get`.

        ``status`` — comma-separated ``pending,running,completed,failed``.
        ``type`` — ``"build"``, ``"cleaning"`` or a generic job type
        (``"ontology"``, ``"training"``, ``"symbolic_forecast"``).
        ``ref_type`` / ``ref_id`` — restrict to one platform or domain.
        ``since`` — ISO-8601 ``created_at`` cutoff. ``limit`` — 1..100 (default 20).

        Items omit ``result``; fetch it with :meth:`get`. Pass the item's
        ``type`` ("build"/"cleaning") back to :meth:`get` as the ``type`` hint,
        since job ids are only unique within a job type. Only jobs of
        platforms/domains the caller may view are returned.
        """
        params = {k: v for k, v in (
            ("status", status), ("type", type), ("ref_type", ref_type),
            ("ref_id", ref_id), ("since", since), ("limit", limit),
        ) if v is not None}
        return self._request("GET", "/api/v1/jobs", params=params)

    def cancel(self, job_id: int) -> JobOut:
        """Cancel a pending or running job (``POST /api/v1/jobs/{id}/cancel``).

        Job management: :meth:`list` finds in-flight jobs, ``cancel`` stops one,
        and ``predictions.symbolic_forecast(..., force_new=True)`` launches a fresh
        run (cancel + ``force_new`` is the re-trigger). Works on generic jobs
        (symbolic forecast, prediction training, ontology build, rule
        suggestion/discovery); platform-build and cleaning jobs are not
        cancellable (404).

        The job is marked ``failed`` with ``error_message == "Cancelled by user."``
        so an identical forecast request is no longer de-duplicated onto it; a
        cancelled training job also releases its prediction config so training
        can be started again. Work already underway may run to its end but
        the job stays failed. Returns the updated job. Raises
        :class:`AmbertraceError` with ``status_code`` 409 if the job already
        completed or failed, 404 if it is not found.
        """
        return self._request("POST", f"/api/v1/jobs/{job_id}/cancel")

    def get(self, job_id: int | str, *, type: str | None = None,
            include_result: bool = True) -> JobOut:
        """Fetch a job by id.

        ``job_id`` is typically an ``int``, but some deployments/resources use
        string ids (a session job id polled by ``author``); ``int | str`` is
        accepted and interpolated into the path either way.

        ``type`` — optional job-type hint (``"build"`` or ``"cleaning"``).
        When multiple job tables share the same auto-increment integer ID,
        passing ``type`` restricts the lookup to the correct table.  Platform
        build callers should pass ``type="build"``; dataset cleaning callers
        should pass ``type="cleaning"``.  When omitted the endpoint searches
        all tables (generic Job first).

        Two job *types* surface through this one endpoint — be sure you are
        polling the right one:

        * **Ontology build** (``type: "ontology"``) — created by
          :meth:`DomainResource.build_ontology`. Its ``result`` is the ontology
          itself, and this job has **no** ``generation_diagnostics``.
        * **Platform build** (``type: "build"``) — the ``build_job`` returned by
          :meth:`PlatformResource.create`. Its ``result.build_quality`` carries
          the customer-facing build-quality summary and its
          ``result.generation_diagnostics`` the underlying decision-coverage
          detail (see :meth:`AmbertraceAPI.wait_for_job`).

        A consumer polling the *ontology* job id will never see
        ``generation_diagnostics``; poll the **platform build job** id instead.

        ``include_result`` — pass ``False`` for a slim status poll that omits the
        ``result`` payload (``status``, ``progress`` and ``step`` only). Poll
        slim while the job runs, then fetch the full job once it completes.
        A running symbolic forecast reports ``step`` (``loading_data``,
        ``fitting_symbolic``, ``neural_fallback``, ``generating_forecast``) and
        a rising ``progress`` (0-100).
        """
        params: dict[str, str] = {}
        if type is not None:
            params["type"] = type
        if not include_result:
            params["include_result"] = "false"
        return self._request("GET", f"/api/v1/jobs/{job_id}", params=params)


class AuditResource(_Resource):
    """Read-only access to the org-scoped audit trail and access-review snapshot.

    Two surfaces:

    - :meth:`list_events` — the append-only sharing/team/role event log
      (SIEM export).
    - :meth:`access_review` — a point-in-time member + role snapshot for
      periodic access reviews (SOC 2 CC6.2/CC6.3).

    Both require org-admin privileges (403 otherwise). Org-scoped: only the
    caller's own organisation's data is ever returned.

    Known event types (list_events): ``team_member_added``,
    ``team_member_removed``, ``domain_shared``, ``platform_shared``,
    ``share_revoked``, ``role_created``, ``role_updated``, ``role_deleted``,
    ``role_assigned``, ``role_revoked``, ``org_admin_granted``,
    ``org_admin_revoked``.

    Note: SSO/login authentication events are not currently written to
    this trail. Coverage is limited to team/sharing/role events.
    """

    def list_events(
        self,
        *,
        event_type: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        """List audit events for the caller's organisation (org-admin only).

        Filterable by ``event_type`` (e.g. ``domain_shared``,
        ``team_member_added``, ``role_assigned``) and date range
        (``start_date`` / ``end_date``, ISO-8601). A date-only ``end_date``
        is inclusive of the whole day. Paginated via ``limit`` / ``offset``
        (defaults 50 / 0, max 200 per page). Returns newest events first.

        Requires a user-scoped API key or browser session
        (platform-scoped keys receive 403).

        Designed for SIEM consumption: poll periodically with an advancing
        ``start_date`` to ingest new events incrementally.
        """
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if event_type is not None:
            params["event_type"] = event_type
        if start_date is not None:
            params["start_date"] = start_date
        if end_date is not None:
            params["end_date"] = end_date
        return self._request("GET", "/api/v1/audit", params=params)

    def access_review(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        """Point-in-time member + role snapshot for periodic access reviews.

        Returns every member in the caller's organisation with their current
        RBAC role assignments, org-admin status, and assignment provenance
        (``manual`` / ``sso`` / ``scim``). Designed for SOC 2 CC6.2/CC6.3
        evidence: export the snapshot, diff against the previous period, and
        flag stale entitlements.

        Paginated via ``limit`` / ``offset`` (defaults 50 / 0, max 200 per
        page). The response carries a ``generated_at`` ISO timestamp.

        Requires a user-scoped API key or browser session with org-admin
        privileges (platform-scoped keys receive 403).
        """
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        return self._request("GET", "/api/v1/access-review", params=params)


class UsageResource(_Resource):
    def get(self) -> dict:
        """Return the caller's API usage summary."""
        return self._request("GET", "/api/v1/usage")


class ExampleInfo(TypedDict):
    """Metadata for a single shipped SDK example script."""
    id: str
    title: str
    summary: str
    filename: str


# Pre-compiled once: matches ``"""NN — Title.\n\nSummary paragraph..."""``
_EXAMPLE_DOCSTRING_RE = re.compile(
    r'"""'                          # opening triple-quote
    r'(\d+\S*)\s*'                  # id (e.g. "00", "27")
    r'(?:[—–-]\s*)?'                # optional dash separator
    r'([^\n.]+?)\.?\s*\n'           # title (to first period or newline)
    r'\n'                           # blank line between title and summary
    r'(.*?)'                        # summary paragraph(s)
    r'"""',                         # closing triple-quote
    re.DOTALL,
)


def sdk_examples(*, source: bool = False) -> list[ExampleInfo | dict]:
    """Enumerate the runnable SDK example scripts shipped inside this package.

    Returns a list of dicts, one per example, with at minimum ``id``, ``title``,
    ``summary``, and ``filename``. When ``source=True``, each dict also carries a
    ``source`` key with the full Python source text of the example (so a user can
    inspect or save it without leaving the REPL).

    This is the **local discovery surface** — it reads the bundled example files
    from the installed package (no network, no API key). It is distinct from
    :meth:`AgentPolicyResource.examples`, which hits the server's built-in
    English policy-text library.

    Usage::

        import ambertraceai
        for ex in ambertraceai.sdk_examples():
            print(f"{ex['id']:>5s}  {ex['title']}")

        # Inspect one example's source:
        src = ambertraceai.sdk_examples(source=True)[0]["source"]
        print(src)
    """
    examples_dir = _find_examples_dir()
    if examples_dir is None:
        return []
    results: list[ExampleInfo | dict] = []
    entries: list[tuple[str, Any]] = []
    for item in examples_dir.iterdir():
        name = item.name
        if not name.endswith(".py"):
            continue
        if name.startswith("_"):
            continue
        entries.append((name, item))

    entries.sort(key=lambda t: t[0])

    for filename, item in entries:
        text = item.read_text(encoding="utf-8")
        m = _EXAMPLE_DOCSTRING_RE.search(text)
        if m is None:
            # No structured docstring — include with minimal metadata.
            info: dict = {
                "id": filename.split("_", 1)[0],
                "title": filename,
                "summary": "",
                "filename": filename,
            }
        else:
            info = {
                "id": m.group(1),
                "title": m.group(2).strip(),
                "summary": m.group(3).strip(),
                "filename": filename,
            }
        if source:
            info["source"] = text
        results.append(info)
    return results


def _find_examples_dir() -> Any | None:
    """Locate the bundled examples directory.

    Tries two locations in order:
    1. ``ambertraceai/examples/`` inside the installed package (wheel / built
       sdist) — accessed via ``importlib.resources``.
    2. A sibling ``examples/`` directory next to the ``ambertraceai/`` package
       root (editable install / source tree / unbuilt sdist).

    Returns a path-like object whose ``.iterdir()`` yields the example files,
    or ``None`` if neither location contains example scripts.
    """
    import pathlib

    # 1. Inside the package (wheel installs).
    try:
        pkg = importlib.resources.files("ambertraceai.examples")
        # Verify it actually contains .py files (the bare __init__.py-only
        # state in the source overlay does NOT count).
        if any(
            f.name.endswith(".py") and not f.name.startswith("_")
            for f in pkg.iterdir()
        ):
            return pkg
    except (ModuleNotFoundError, TypeError, FileNotFoundError):
        pass

    # 2. Sibling directory (source tree / editable install).
    source_examples = pathlib.Path(__file__).resolve().parent.parent / "examples"
    if source_examples.is_dir() and any(
        f.name.endswith(".py") and not f.name.startswith("_")
        for f in source_examples.iterdir()
    ):
        return source_examples

    return None


class AmbertraceAPI:
    """High-level client for the Ambertrace API.

    Usage:
        api = AmbertraceAPI(base_url="https://app.ambertrace.ai", api_key="at_...")
        domains = api.domains.list()
        platform = api.platforms.create(domain_id=1, dataset_id=2)
        job = api.wait_for_job(platform["job_id"])

    Or read credentials from the environment (``AMBERTRACE_API_KEY`` /
    ``AMBERTRACE_BASE_URL``), with no auth boilerplate::

        api = AmbertraceAPI.from_env()

    ``base_url`` / ``api_key`` are optional on the constructor too: when not
    passed they fall back to those env vars (``base_url`` further defaults to the
    production endpoint ``https://app.ambertrace.ai``). An explicit argument
    always wins over the environment.

    **Example discovery.** To enumerate the runnable SDK examples shipped with
    this package (no network required)::

        import ambertraceai
        for ex in ambertraceai.sdk_examples():
            print(f"{ex['id']:>5s}  {ex['title']}")
    """

    def __init__(self, *, base_url: str | None = None, api_key: str | None = None,
                 timeout: float = 30.0, warm: bool = True):
        base_url = base_url or os.environ.get(_ENV_BASE_URL) or _DEFAULT_BASE_URL
        api_key = api_key or os.environ.get(_ENV_API_KEY)
        if not api_key:
            raise ValueError(
                f"api_key is required: pass api_key=... or set ${_ENV_API_KEY}"
            )
        if _is_wrong_api_host(base_url):
            raise ValueError(
                f"base_url host '{_WRONG_API_HOST}' is not the API endpoint — "
                f"use 'https://{_API_HOST}'."
            )
        self._http = httpx.Client(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout,
        )
        # Proactively wake the scale-to-zero machine so it is (or is becoming)
        # ready by the time the caller issues its first real request — the wake
        # then overlaps the caller's setup rather than stalling the first call.
        # Best-effort: never raises. Pass ``warm=False`` to skip (e.g. tests).
        if warm:
            self._ping_health()

    @classmethod
    def from_env(cls, *, dotenv_path: str | None = None, timeout: float = 30.0,
                 warm: bool = True) -> "AmbertraceAPI":
        """Construct a client from the environment — the zero-boilerplate path.

        Reads the API key from ``AMBERTRACE_API_KEY`` and the base URL from
        ``AMBERTRACE_BASE_URL`` (falling back to the production endpoint
        ``https://app.ambertrace.ai`` when unset).

        Pass ``dotenv_path`` to also load a ``.env`` file (e.g.
        ``AmbertraceAPI.from_env(dotenv_path=".env")``); the real process
        environment takes precedence over ``.env`` values, so an exported
        variable always wins. Raises :class:`ValueError` if no API key is found
        in either source.
        """
        file_vals = _load_dotenv(dotenv_path) if dotenv_path else {}
        api_key = os.environ.get(_ENV_API_KEY) or file_vals.get(_ENV_API_KEY)
        base_url = (
            os.environ.get(_ENV_BASE_URL)
            or file_vals.get(_ENV_BASE_URL)
            or _DEFAULT_BASE_URL
        )
        if not api_key:
            src = f"${_ENV_API_KEY}" + (" or the .env file" if dotenv_path else "")
            raise ValueError(f"No API key found: set {src}.")
        return cls(base_url=base_url, api_key=api_key, timeout=timeout, warm=warm)

    def _ping_health(self) -> None:
        """Best-effort ping to the UI health endpoint (the process Fly health-
        checks). Wakes a suspended machine via auto-start and keeps it warm
        during long operations. Never raises."""
        try:
            self._http.get(_HEALTH_PATH, timeout=5.0)
        except Exception:
            pass

    def warm(self) -> None:
        """Proactively wake / keep the platform warm (public, best-effort)."""
        self._ping_health()

    def close(self):
        self._http.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    @property
    def api_keys(self) -> ApiKeyResource:
        return ApiKeyResource(self._http)

    @property
    def domains(self) -> DomainResource:
        return DomainResource(self._http)

    @property
    def datasets(self) -> DatasetResource:
        return DatasetResource(self._http)

    @property
    def platforms(self) -> PlatformResource:
        return PlatformResource(self._http)

    @property
    def predictions(self) -> PredictionResource:
        return PredictionResource(self._http)

    @property
    def connectors(self) -> ConnectorResource:
        return ConnectorResource(self._http)

    @property
    def jobs(self) -> JobResource:
        return JobResource(self._http)

    @property
    def agent_policy(self) -> AgentPolicyResource:
        """Author a governance policy in plain English and prove every agent
        action permit/deny against it (the Agent Policy Gate — preview; see
        :class:`AgentPolicyResource`)."""
        return AgentPolicyResource(self._http)

    @property
    def audit(self) -> AuditResource:
        """Read-only access to the org-scoped audit trail for SIEM export
        (see :class:`AuditResource`)."""
        return AuditResource(self._http)

    @property
    def usage(self) -> UsageResource:
        return UsageResource(self._http)

    def version(self) -> dict:
        """Build identity of the running deployment — ``{version, git_sha,
        built_at}`` — so you can confirm exactly which deploy you are hitting
        (``GET /api/v1/version``; the same fields are also on ``GET
        /api/v1/health``). Sends ``Accept: application/json`` explicitly: without
        it a JSON API path can fall through to the SPA shell (index.html, 200)
        instead of returning JSON."""
        return _Resource(self._http)._request(
            "GET", "/api/v1/version", headers={"Accept": "application/json"})

    def wait_for_job(self, job_id: int | str, *, timeout: int = 600, poll_interval: int = 5,
                     on_progress: Callable[[JobOut], None] | None = None,
                     stall_timeout: float | None = None,
                     type: str | None = None) -> JobOut:
        """Poll a job until it reaches a terminal status or times out.

        ``poll_interval`` — seconds between polls (default 5). Clamped to a
        minimum of 3 seconds to avoid tripping the API's per-key rate limit on
        long builds; a :class:`UserWarning` is emitted when the supplied value
        is below the floor. The effective interval widens gently with each
        stale poll (no forward progress) and resets on progress.

        **Long ontology builds.** ``domains.build_ontology`` on a hard domain
        (complex domains) can take 15-20 minutes, so the default
        ``timeout=600`` is not enough. Use
        ``wait_for_job(job_id, timeout=1800, poll_interval=10, stall_timeout=300)``:
        the ontology job reports a rising ``progress`` and a descriptive
        ``current_step`` throughout the build, so a ``stall_timeout`` of 300s
        distinguishes a slow-but-progressing build from a stuck one.

        **Stuck-job detection.** A job that stays ``pending`` with
        ``started_at`` null for longer than the server's watchdog threshold
        (default 30 minutes) is automatically failed by a server-side watchdog
        with ``error_message`` containing "watchdog". This means
        ``wait_for_job`` will eventually raise :class:`AmbertraceError` for a
        stuck job rather than polling indefinitely. Client-side, you can also
        detect a stuck job early using ``stall_timeout`` (no forward progress
        for N seconds).

        On a terminal FAILED status (``error`` / ``failed``) this **raises**
        :class:`AmbertraceError`, surfacing the job's ``error_message`` so the
        failure is explicit at build time rather than surfacing later as a
        "Platform is not active" error on ``platforms.query()``. On a success
        status (``ready`` / ``active`` / ``completed``) it returns the full job
        dict. A build that completes with
        ``build_quality.status == "needs_review"`` (warnings only) is NOT a
        failure — its status is a success status, so it still returns normally.

        Pass the **platform build job** id (the ``build_job`` returned by
        :meth:`PlatformResource.create`) to get the build-generation
        diagnostics — NOT the ontology build job id (see :meth:`JobResource.get`
        for the two-job distinction).

        **Build quality.** For a platform build, the returned job's
        ``result["build_quality"]`` is the customer-facing structural-health
        summary — the honest, label-free substitute for an accuracy number
        (which can't transfer to your domain)::

            {"status": "ok" | "warnings" | "needs_review",
             "checks": [{"id": str,
                         "severity": "blocking" | "warning" | "info",
                         "ok": bool, "detail": str, "items": [str, ...]}, ...]}

        ``status`` is ``needs_review`` whenever any *blocking* check fails — the
        platform cannot reach a declared decision class, or
        it has no restrictive (deny / block) decision and so permits everything.
        The same block is persisted on the platform and readable later via
        :meth:`PlatformResource.build_quality` / :meth:`PlatformResource.blocking_checks`.

        **Build-generation diagnostics.** For a platform build, the returned
        job's ``result["generation_diagnostics"]`` is the underlying detail
        behind ``build_quality`` — it reports what rule generation produced and
        how the rule set behaves. It is the fastest way to explain why a built
        platform reaches (or never reaches) an adverse decision. Fields:

        * ``rule_count``, ``classifier_count``, ``verdict_conclusion_count``,
          ``connected_restrictive_count`` (ints) — counts of generated rules,
          classifier rules, deny/block conclusion rules, and restrictive rules
          actually wired into a conclusion.
        * ``can_decide_adversely`` (bool) — ``False`` means the rule set
          classifies inputs but has no deny/block conclusion, so the platform
          *permits everything* and can never refuse.
        * ``decision_coverage_warnings`` (list[str]) — human-readable reasons the
          rule set may under-decide (e.g. a missing deny path).
        * ``non_discriminating_rules`` (list[str]) — rules that fire on every
          input (carry no discriminating signal).
        * ``unbound_references`` (list) — references to atoms/predicates that are
          never defined.
        * ``orphan_derived`` (list[str]) — derived atoms that no conclusion
          consumes.

        Interpreting it: ``verdict_conclusion_count == 0`` (equivalently
        ``can_decide_adversely is False``) means the platform reached no
        deny/block decision; ``decision_coverage_warnings`` explains why.

        **Polling backoff** — to avoid tripping the API's per-key rate limit on
        long builds, ``poll_interval`` is clamped to a floor of 3 seconds, and
        the effective interval increases gently with each poll (by 0.5s per poll,
        capped at 30s). Forward progress (a status or progress change) resets
        the backoff to the base ``poll_interval``. This is backward-compatible:
        an explicit ``poll_interval=5`` (the default) polls at 5s initially and
        widens only on a long, stalled-progress wait.

        **Progress + stall detection** (feature-sdk-dx item 6; both optional and
        back-compatible — the existing two-arg signature is unchanged):

        * ``on_progress`` — a callback invoked with the full job dict after every
          poll (terminal poll included). Use it to surface live progress, e.g.
          ``on_progress=lambda j: print(j.get("status"), j.get("progress"))``.
          Exceptions raised by the callback propagate to the caller.
        * ``stall_timeout`` — if set, raise :class:`TimeoutError` when the job
          makes **no forward progress** for this many seconds, even though the
          overall ``timeout`` has not elapsed. "Forward progress" is a change in
          either ``status`` or ``progress`` between polls. This catches a build
          that hangs (e.g. stuck at ``building_ontology`` progress ``0``) without
          waiting out the full ``timeout`` — so a caller can detect a hang and
          delete-and-recreate rather than hand-rolling a ``build_resilient``
          retry wrapper.
        """
        base_interval = max(poll_interval, _MIN_POLL_INTERVAL)
        if poll_interval < _MIN_POLL_INTERVAL:
            warnings.warn(
                f"wait_for_job: poll_interval={poll_interval}s is below the "
                f"{_MIN_POLL_INTERVAL}s floor — clamped to {_MIN_POLL_INTERVAL}s "
                f"to avoid tripping the API rate limit.",
                UserWarning,
                stacklevel=2,
            )
        deadline = time.monotonic() + timeout
        last_progress_marker: Any = _UNSET
        last_progress_at = time.monotonic()
        polls_since_progress = 0
        while True:
            job = self.jobs.get(job_id, type=type)
            status = job.get("status", "")
            if on_progress is not None:
                on_progress(job)

            # Stall detection: a change in status OR progress counts as forward
            # progress and resets the stall clock and the backoff counter.
            marker = (status, job.get("progress"))
            now = time.monotonic()
            if marker != last_progress_marker:
                last_progress_marker = marker
                last_progress_at = now
                polls_since_progress = 0

            if status in ("ready", "active", "error", "failed", "completed"):
                if status in ("error", "failed"):
                    raise AmbertraceError(
                        500, "job_failed",
                        f"Job {job_id} failed (job {job_id}: "
                        f"{job.get('error_message') or status})",
                    )
                return job
            if now >= deadline:
                raise TimeoutError(f"Job {job_id} did not complete within {timeout}s (last status: {status})")
            if stall_timeout is not None and (now - last_progress_at) >= stall_timeout:
                raise TimeoutError(
                    f"Job {job_id} stalled — no forward progress for "
                    f"{stall_timeout:.0f}s (last status: {status}, "
                    f"progress: {job.get('progress')})"
                )
            # Keep the UI process (the health-gated one) warm alongside the API
            # status polls, so a long build doesn't let the machine suspend
            # mid-job. Best-effort.
            self._ping_health()
            # Gentle backoff: widen by 0.5s per poll without progress, capped.
            effective = min(base_interval + polls_since_progress * _POLL_BACKOFF_STEP,
                           _MAX_POLL_INTERVAL)
            polls_since_progress += 1
            time.sleep(effective)
