"""Return-shape ``TypedDict``s for the convenience layer.

(Module named ``responses`` — NOT ``types`` — so it never collides with the
generated client's own ``ambertraceai/types.py``, which defines ``Unset`` /
``Response`` / ``File`` and is imported across the generated models. The overlay
is copied over the generated tree at build time, so a ``types.py`` here would
clobber that and break the client.)

These annotate what each :class:`~ambertraceai.convenience` method returns so an
IDE can autocomplete the fields and a type-checker can catch a typo
(``result["desicion"]``) — WITHOUT changing anything at runtime. Every
convenience method still returns a plain ``dict`` / :class:`AttrDict`, so
``result["answer"]`` / ``result.answer`` / ``.get(...)`` / ``**spread`` /
``json.dumps(...)`` keep working byte-for-byte. This is purely additive typing.

Design notes:

* ``TypedDict`` is a STRUCTURAL type only. At runtime a ``TypedDict`` *is* a
  ``dict`` — annotating ``-> QueryResult`` does not wrap or validate anything;
  the object returned is a plain ``AttrDict``. So this module can
  never break a consumer's ``[...]`` access.
* ``total=False`` marks a shape whose fields are all OPTIONAL — used where the
  API only sends a field conditionally (e.g. ``explanation`` only when
  ``explain=True``, ``denied_reason`` only on a deny). Required fields (always
  present) live in a separate base the shape inherits from.
* Where the response is genuinely OPEN / dynamic (an ``explanation`` blob whose
  keys depend on the platform, a raw ``prediction`` sub-object, a CRUD echo, a
  templates/eval-config/usage/graph/drift payload the public API does not pin a
  schema for), the alias :data:`JsonDict` (``dict[str, Any]``) is used rather
  than forcing a rigid shape the server may legitimately extend. Those are
  called out in the convenience docstrings / the audit.
"""

from __future__ import annotations

from typing import Any, Required, TypedDict

# An open JSON object whose keys are not pinned by the public contract. Used
# for CRUD echoes, dynamic sub-blocks (``explanation``, the raw ``prediction``),
# and payloads the API may extend. Kept deliberately permissive so a typed
# return never lies about a shape the server is free to grow.
JsonDict = dict[str, Any]


# --- Decision Table --------------------------------------------------------

class DecisionTableRow(TypedDict, total=False):
    """One outcome (row) of a :class:`DecisionTable`.

    ``label`` is your word for the outcome, served as written in a query's
    ``decision``. ``id`` (``"o1"``, ``"o2"``, ...) is system-minted and stable:
    omit it on a new row, send it back on an edit to keep the row's identity.
    ``order`` / ``default`` / ``permits`` apply to a ``"ladder"`` table only;
    ``values`` are the data cells that denote this row when they differ from the
    label (exact, case-insensitive)."""

    id: str
    label: Required[str]
    order: int | None  # ladder: higher wins among rows that fire; distinct
    default: bool | None  # ladder: the outcome when nothing fires; exactly one row
    permits: bool | None  # ladder: may the action proceed (omitted -> order <= default's)
    values: list[str] | None


class DecisionTable(TypedDict, total=False):
    """A Decision Table: the outcomes a decision can take. Pass one to
    ``domains.set_decision_table`` / ``domains.create(decision_table=)`` /
    ``agent_policy.author(decision_table=)``; it is echoed back on
    ``domains.get`` / ``platforms.status`` / ``agent_policy.status``.

    ``mode`` is ``"ladder"`` (default: >= 2 rows, one ``default``, distinct
    ``order``; the most restrictive fired row wins) or ``"partition"`` (mutually
    exclusive cells: no default / order / permits; zero or several cells firing is
    ``status == "abstain"``). On an echoed table ``provenance`` says where it came
    from (``"data_column:<name>"``, ``"description"``, ``"customer"``,
    ``"product_default"``, ``"backfill"``) and ``applied`` is ``"inferred"`` (the
    platform proposed it from your data / description) or ``"confirmed"`` (you
    declared it). ``guessed`` lists the row fields an inference step filled by
    convention rather than read (``"default"``, ``"order"``, ``"permits"``) --
    review those first; absent on a declared table.

    ``advisories`` (on the ``set_decision_table`` / ``domains.create`` response
    only) lists non-blocking notes on the table you just declared, each
    ``{check, kind, row, message}`` (e.g. a label whose usual meaning is the
    opposite of its declared polarity); the table is stored exactly as declared.

    ``absent_verdicts`` maps an input field name to what its ABSENCE decides: a row
    label or id (a definite verdict) or ``"indeterminate"`` (the gate blocks and
    asks the caller to acknowledge). A field left undeclared defaults to
    ``"indeterminate"``; ``agent_policy.status`` echoes the resolved per-field list
    as ``absent_field_verdicts``."""

    mode: str  # "ladder" | "partition"
    rows: Required[list[DecisionTableRow]]
    provenance: str
    applied: str  # "inferred" | "confirmed"
    guessed: list[str] | None
    absent_verdicts: dict[str, str] | None
    advisories: list[JsonDict]


class DecisionTableCheckItem(TypedDict, total=False):
    """One consistency finding between your data, description and decision table.
    ``check`` is ``"C1"`` (field named in the description but absent from the
    data), ``"C2"`` (a decision-column value mapping to no row, or a row with no
    value -- BLOCKS the build), ``"C3"`` (a row never mentioned in the description),
    ``"C4"`` (the default row not named in an "otherwise" sentence, or a row the
    text refuses but the table permits) or ``"C6"`` (a declared relation the
    description never mentions) or ``"C9"`` / ``kind == "claim_contradicted"`` (the
    description's "otherwise" claim contradicts the decisions the built table serves
    over your ingested rows; carries ``sentence``, ``row`` and ``witnesses`` --
    ``[{"row": {...}, "served": "<label>"}]``). A C4 entry with
    ``kind == "ambiguous_otherwise"`` is a non-blocking ambiguity advisory: a
    description sentence whose default the gate had to interpret (``case`` is
    ``"scoped_otherwise"``, ``"multiple_residuals"`` or ``"no_stated_default"``);
    it carries ``sentence``, ``interpretation`` and ``rephrase``. ``message`` names the value /
    sentence / field / row. Only C2 (and an invalid stored table) blocks the
    pre-build checks; C9 REFUSES the build itself when the refusal is
    enabled on your deployment (the refusal message carries the same
    sentence + witnesses) and is advisory otherwise; the rest are advisory."""

    check: str
    kind: str
    message: str
    value: str
    row: str
    field: str
    sentence: str
    relation: str
    claim_kind: str
    case: str
    interpretation: str
    rephrase: str
    witnesses: list[JsonDict]


class DecisionTableChecks(TypedDict, total=False):
    """``{"blocking": [...], "warnings": [...]}`` -- see
    :class:`DecisionTableCheckItem` (warnings are ordered C4, C3, C1, C6)."""

    blocking: list[DecisionTableCheckItem]
    warnings: list[DecisionTableCheckItem]


class DecisionTableQuality(TypedDict, total=False):
    """The ``decision_table`` section of ``datasets.quality(id)``: what the
    platform would use and what it proposes, BEFORE you build.

    * ``label_column`` -- ``{"name", "source": "declared" | "proposed"}`` or None.
    * ``table`` -- the table that applies now (stored, with ``provenance`` /
      ``applied`` / ``guessed``), or None.
    * ``proposal`` -- the table the label column's distinct values would seed.
    * ``description_scaffold`` -- text drawn from your schema to start the
      domain description from (never written into the domain for you).
    * ``checks`` -- :class:`DecisionTableChecks`.
    * ``note`` -- ``"no decisions declared"`` when there is no table (the
      platform then builds as a Q&A / classifier platform with no ``decision``)."""

    label_column: JsonDict | None
    table: DecisionTable | None
    proposal: DecisionTable | None
    description_scaffold: str
    checks: DecisionTableChecks
    note: str | None


class QualityReport(TypedDict, total=False):
    """What ``datasets.quality`` returns. ``decision_table`` is present on a
    domain's primary dataset (not on a relation dataset)."""

    overall_score: float
    row_count: int
    column_count: int
    completeness: JsonDict
    uniqueness: JsonDict
    consistency: JsonDict
    recommendations: list[str]
    warnings: list[JsonDict]
    decision_table: DecisionTableQuality | None


# --- Resource records (derived from the generated OpenAPI models) ----------

class DomainOut(TypedDict, total=False):
    """A domain record (``domains.get`` / ``create`` / ``update`` / an item of
    ``domains.list``). Mirrors the ``DomainOut`` OpenAPI model."""

    id: Required[int]
    name: Required[str]
    organisation_id: Required[str]
    status: Required[str]
    description: str | None
    visibility: str
    owner_user_id: int | None
    team_id: int | None
    created_at: str | None
    updated_at: str | None
    # The declared Decision Table; None until declared (domains.set_decision_table
    # or domains.create(decision_table=)) or inferred at upload.
    decision_table: DecisionTable | None


class DomainCreateOut(DomainOut, total=False):
    """The ``domains.create`` response: :class:`DomainOut` plus ``advisories``."""

    # Non-blocking notes on a table submitted via domains.create(decision_table=),
    # each {check, kind, row, message}; empty when no table is submitted. Present
    # on the create response only -- never on reads (get / list / update).
    advisories: list[JsonDict]
    # Set when a domain with the same name already exists (the new one is still
    # created); names the existing id. Use domains.get_or_create to reuse.
    warning: str | None


class DomainEnsureOut(DomainOut, total=False):
    """The ``domains.get_or_create`` response: :class:`DomainOut` plus ``created``
    (``True`` when this call created the domain, ``False`` when reused)."""

    created: Required[bool]


class DomainDetail(DomainOut, total=False):
    """The full domain record ``domains.get`` returns: :class:`DomainOut` plus the
    ontology, eval config, entities and relationships."""

    ontology: JsonDict | None
    eval_config: JsonDict | None
    entities: list[JsonDict]
    relationships: list[JsonDict]


class DatasetOut(TypedDict, total=False):
    """A dataset record (``datasets.get`` / ``upload`` / an item of
    ``datasets.list``). Mirrors the ``DatasetOut`` OpenAPI model. Note the
    async connector fetches (``fetch`` / ``fetch_multi`` / ``clean``) return
    this shape with ``status == "processing"`` until the fetch settles — poll
    ``datasets.get`` until ``status == "ready"``."""

    id: Required[int]
    name: Required[str]
    domain_id: Required[int]
    organisation_id: Required[str]
    source_type: Required[str]
    status: Required[str]
    row_count: int | None
    column_count: int | None
    decision_column: str | None
    description: str | None
    schema_info: JsonDict | None
    relation_name: str | None
    relation_join_key: str | None
    created_at: str | None
    updated_at: str | None


class DatasetEnsureOut(DatasetOut, total=False):
    """The ``datasets.get_or_create`` response: :class:`DatasetOut` plus
    ``created`` (``True`` when this call fetched a new dataset, ``False`` when an
    existing one with the same connector descriptor was reused)."""

    created: Required[bool]


class PlatformOut(TypedDict, total=False):
    """A platform record (``platforms.get`` / an item of ``platforms.list``).
    Mirrors the ``PlatformOut`` OpenAPI model. ``build_quality`` is the
    structural-health summary (see :class:`BuildQuality`).

    ``error_message`` (str | None) — present when the platform build failed;
    carries the human-readable failure reason (persisted at build time).
    ``None`` on a healthy platform."""

    id: Required[int]
    name: Required[str]
    domain_id: Required[int]
    organisation_id: Required[str]
    status: Required[str]
    version: int
    # Ids of the datasets the platform is built from (its domain's datasets).
    dataset_ids: list[int]
    domain_name: str | None
    visibility: str
    verified_profile: bool
    verified_min_confidence: float | None
    build_quality: BuildQuality | None
    config: JsonDict | None
    neural_config: JsonDict | None
    error_message: str | None
    description: str | None
    owner_user_id: int | None
    team_id: int | None
    created_at: str | None
    updated_at: str | None


class PlatformStatusOut(TypedDict, total=False):
    """A platform status record (``platforms.status``). Mirrors
    ``PlatformStatusOut``."""

    platform_id: Required[int]
    name: Required[str]
    status: Required[str]
    version: int
    # The Decision Table the platform was built with ("provenance": "backfill" marks
    # a table derived for a platform built before tables existed); None when the
    # platform decides nothing.
    decision_table: DecisionTable | None
    # Advisory consistency findings (C4, C3, C1, C6, C9 claim_contradicted) recorded at build.
    decision_table_warnings: list[DecisionTableCheckItem]
    # "no decisions declared" when decision_table is None; else None.
    decision_table_note: str | None


class BuildQualityCheck(TypedDict, total=False):
    """One structural-health check inside :class:`BuildQuality`."""

    id: str
    severity: str  # "blocking" | "warning" | "info"
    ok: bool
    detail: str
    items: list[str]


class BuildQuality(TypedDict, total=False):
    """The customer-facing build-quality summary
    (``platforms.build_quality`` / ``wait_for_job(...)["result"]["build_quality"]``)."""

    status: str  # "ok" | "warnings" | "needs_review"
    checks: list[BuildQualityCheck]


class StatedConstraintFinding(TypedDict, total=False):
    """A single finding from the stated-constraint faithfulness diagnostic
    (``domains.get(id)["ontology"]["stated_constraint_diagnostics"]``).

    Each finding reports a constraint the domain description STATES (e.g.
    "debt must not exceed 40% of income") that no rule in the built program
    encodes. Advisory only -- it never gates the build. Fields:

    - ``type``: always ``"stated_constraint_not_encoded"``.
    - ``comparison_field`` / ``coefficient_field``: the two data columns in
      the stated relation (from the customer's own description + data).
    - ``coefficient``: the numeric multiplier (e.g. 0.4 for "40%").
    - ``direction``: the comparison direction (e.g. ``"lte"``).
    - ``sentence``: the source sentence from the domain description.
    """

    type: str
    comparison_field: str
    coefficient_field: str
    coefficient: float | None
    direction: str | None
    sentence: str | None


class GenerationDiagnostics(TypedDict, total=False):
    """The build-generation diagnostics behind :class:`BuildQuality`
    (``wait_for_job(...)["result"]["generation_diagnostics"]``)."""

    rule_count: int
    classifier_count: int
    verdict_conclusion_count: int
    connected_restrictive_count: int
    can_decide_adversely: bool
    decision_coverage_warnings: list[str]
    non_discriminating_rules: list[str]
    unbound_references: list[Any]
    orphan_derived: list[str]


class JobResult(TypedDict, total=False):
    """A build/ontology job's ``result`` payload (present on a platform build)."""

    build_quality: BuildQuality
    generation_diagnostics: GenerationDiagnostics


class JobOut(TypedDict, total=False):
    """A job record (``jobs.get`` / the dict ``wait_for_job`` returns). Mirrors
    the ``JobOut`` OpenAPI model. ``result`` carries the build-quality /
    generation-diagnostics for a platform build."""

    id: Required[int]
    status: Required[str]
    type: str  # the OpenAPI model exposes ``type_``; the JSON key is ``type``
    progress: int | None  # 0-100; rises while the job runs
    step: str | None  # current milestone label, e.g. "fitting_symbolic"
    error_message: str | None
    result: JobResult | None  # None on a slim poll (``include_result=False``)
    created_at: str | None
    updated_at: str | None


class PredictionConfigOut(TypedDict, total=False):
    """A prediction-config record (``predictions.create_config`` /
    ``list_configs`` items / the trained config ``train`` returns). Mirrors the
    ``PredictionConfigOut`` OpenAPI model. ``output_space`` /
    ``resolved_target_transform`` echo the resolved forecast space."""

    id: int
    platform_id: int
    organisation_id: str
    status: str
    target_field: str
    model_type: str
    model_tier: str
    eval_metric: str
    mode: str  # "cross_sectional" | "timeseries"
    autoregressive: str
    max_ar_lag: int | None
    time_index_field: str | None
    horizon: int | None
    frequency: str | None
    feature_fields: list[str] | None
    feature_config: JsonDict | None
    backtest_config: JsonDict | None
    eval_metric_config: JsonDict | None
    output_space: str | None  # "level" | "change"
    resolved_target_transform: str | None
    target_transform_reason: str | None
    error_message: str | None
    created_at: str | None
    updated_at: str | None
    active_model_version: int | None  # id of the serving model version (None until trained)


class StalenessOut(TypedDict, total=False):
    """Result of ``predictions.check_staleness``. Mirrors the ``StalenessOut``
    OpenAPI model. ``data_changed`` is True when the datasets a retrain would
    use now differ from the ones the active model trained on; a model trained
    before provenance was recorded has ``training_data_fingerprint`` None and
    reports ``data_changed`` True."""

    data_changed: Required[bool]
    current_data_fingerprint: str | None
    training_data_fingerprint: str | None
    current_dataset_ids: list[int]
    model_version: Required[int]  # id of the active model version
    trained_at: str | None


class ModelVersionOut(TypedDict, total=False):
    """One item of ``predictions.model_history``. Mirrors the ``ModelVersionOut``
    OpenAPI model. A model trained before provenance was recorded has
    ``dataset_ids`` / ``dataset_fingerprint`` None."""

    model_version: Required[int]  # id of this model version
    prediction_config_id: int
    is_active: bool  # True for the version currently serving predictions
    metrics: dict[str, Any] | None
    feature_names: list[str] | None
    dataset_ids: list[int] | None  # datasets this version was trained on
    dataset_fingerprint: str | None  # SHA-256 over their content
    trained_at: str | None
    created_at: str | None


class ForecastOut(TypedDict, total=False):
    """A stored forecast record (item of ``predictions.list_predictions``).
    Mirrors the ``ForecastOut`` OpenAPI model."""

    id: int
    prediction_model_id: int
    value: float
    actual_value: float | None
    lower_bound: float | None
    upper_bound: float | None
    horizon: int | None
    forecast_date: str | None
    features_used: JsonDict | None
    rule_adjustments: JsonDict | None
    created_at: str | None


# --- Query / decision returns (documented only in docstrings) --------------

# --- explanation sub-shapes (the dense-reward / audit contract) ------------
# These pin the documented ``explanation`` sub-blocks a verified-platform query
# returns. They are ADDITIVE typing
# only — at runtime ``explanation`` is still a plain dict the server may extend
# (hence ``total=False`` throughout and an open ``JsonDict`` fall-through for
# unmodelled keys); annotating them lets a consumer read
# ``explanation["symbolic_trace"]["rules"][i]["fired"]`` with autocomplete +
# type-checking instead of guessing at an ``Any``.


class RuleFiring(TypedDict, total=False):
    """One rule's evaluation in ``symbolic_trace.rules[]``. BOTH fired and
    unfired rules are listed (the dense-reward "which fired vs. which existed"
    signal). On a VERIFIED platform ``fired`` reflects the KERNEL-CERTIFIED
    firing set (reconciled against ``proof.firings``), not the engine
    self-report."""

    rule_id: int | None
    rule_name: Required[str]  # stable identifier
    rule_type: str  # e.g. "derive" | "constraint"
    action_type: str | None  # "derive" | "decide" once the decision-table query path ships
    fired: Required[bool]
    required: bool  # hard obligation (a `require` leaf or a deny-family verdict)?
    explanation: str


class SymbolicTrace(TypedDict, total=False):
    """``explanation.symbolic_trace`` — the per-criterion firing breakdown."""

    description: str
    rules_evaluated: int
    rules_fired: int
    rules: list[RuleFiring]


class CertifiedFact(TypedDict, total=False):
    """One accepted fact in ``explanation.certified_facts`` (verified platform):
    its value, fused confidence, and its provenance certificate."""

    field: Required[str]
    value: Any
    confidence: float
    schema_ok: bool
    witness_invalid: bool
    reasons: list[str]
    source: str
    certificate: JsonDict


class CertifiedFactSummary(TypedDict, total=False):
    """``explanation.certified_fact_summary`` — per-query fact-gate counts."""

    accepted: int
    emitted: int
    rejected: int
    witness_invalid: int


class RejectedFact(TypedDict, total=False):
    """One fact rejected at the certified-fact gate.

    Carried on BOTH surfaces: the 200 ``explanation.rejected_facts`` and
    the 503 error body's ``rejected_facts`` (read via
    ``AmbertraceError.rejected_facts``). ``field`` is the rejected field name,
    ``value`` the offending value (``None`` when the reject carries none, e.g. a
    grace/absence reject), and ``reasons`` the machine-readable rejection
    reasons (e.g. out-of-domain, below-threshold)."""

    field: Required[str]
    value: Any
    reasons: list[str]


class Confidence(TypedDict, total=False):
    """``explanation.confidence`` — fused neural+symbolic confidence.

    ``overall`` measures REASONING quality (rules fired + KB relevance) and is
    approximately constant per platform.  It says nothing about how close THIS
    input is to a different answer -- use ``decision_margin`` for that.

    ``decision_margin`` (when present) is the **per-call input margin**
    (distance-to-flip): a value in [0, 1], the minimum scale-invariant distance
    ``|actual - threshold| / max(|actual|, |threshold|, 1)`` over every numeric
    threshold leaf (gt/lt/gte/lte) whose flip would change the decision --
    (a) FIRED leaves (how far from un-firing) and (b) when no restrictive
    verdict fired, the currently-FALSE leaves of restrictive verdict rules
    (how far from firing, e.g. a default-allow policy with ``deny
    credit_score < 500`` queried at 760 gives 0.342).  0 = exactly at the
    boundary, 1 = maximally far.  Computed identically on verified
    (``proof_checked``) and non-verified platforms; on verified platforms the
    leaf values are read from the proof's certified facts.  Absent when no
    such numeric leaf exists (categorical-only policies).

    ``decision_margin_basis`` lists the contributing leaves (field, operator,
    actual, threshold, leaf_margin, ``fired``: True for a fired leaf, False for
    an unfired leaf that would flip the decision if it fired).
    """

    overall: float
    neural_confidence: float
    symbolic_confidence: float
    neural_weight: float
    symbolic_weight: float
    symbolic_normaliser: int
    decision_margin: float
    decision_margin_basis: list[dict[str, object]]


class Proof(TypedDict, total=False):
    """``explanation.proof`` — the machine-checked derivation certificate
    (verified platform)."""

    inputs: JsonDict
    derived: list[JsonDict]  # [{field, value, by, stratum}]
    firings: list[JsonDict]  # [{rule, action, stratum}]
    facts: JsonDict


class QueryExplanation(TypedDict, total=False):
    """``QueryResult.explanation`` (present with ``explain=True``) — a DOCUMENTED,
    VERSIONED trace. ``schema_version`` pins the shape; ``symbolic_trace`` /
    ``certified_facts`` / ``certified_fact_summary`` / ``confidence`` / ``proof``
    are the dense-reward / audit substrate. Additional platform-shaped keys
    (``neural_trace`` / ``graph_trace`` / ``relation_provenance`` / …) may be
    present; the ``TypedDict`` is ``total=False`` and the server may extend it."""

    schema_version: int
    symbolic_trace: SymbolicTrace
    certified_facts: list[CertifiedFact]
    certified_fact_summary: CertifiedFactSummary
    rejected_facts: list[RejectedFact]
    confidence: Confidence
    proof: Proof
    decision: JsonDict  # {decision, deciding_rules: [{rule, reason}]}
    proof_checked: bool
    proof_summary: str


class QueryResult(TypedDict, total=False):
    """The shape ``platforms.query`` returns. ``answer`` / ``decision`` are the
    verdict; ``explanation`` (present with ``explain=True``) is the documented,
    versioned :class:`QueryExplanation` trace — pin ``explanation["schema_version"]``
    and read the dense-reward substrate (``symbolic_trace.rules[]``,
    ``certified_facts``, ``confidence``, ``proof``) from typed sub-shapes."""

    answer: Required[str]
    platform_id: Required[int]
    query: Required[str]
    # A declared decision-table label, as written; None on a platform that decides
    # nothing or when status != "decided".
    decision: str | None
    # "permit" iff the deciding row permits, else "deny"; None when nothing was
    # decided (or a partition-mode table).
    outcome: str | None
    permitted: bool | None  # outcome == "permit"
    # "decided" | "abstain" | "indeterminate" | "unavailable"; Optional until the
    # query path serves it (decision-table epic step 3) -- absent on older servers.
    status: str | None
    proof_checked: bool | None
    proof_summary: str | None
    explanation: QueryExplanation


class VerifyPropertySearch(TypedDict, total=False):
    """The ``search`` block of a :class:`VerifyPropertyResult`."""

    space_size: int | None  # |S| = product of the declared domain sizes
    bound: int | None  # the finiteness bound you declared
    complete: Required[bool]  # True iff the checker attests it covered ALL of S


class VerifyPropertyResult(TypedDict, total=False):
    """The certified verdict ``platforms.verify_property`` returns.

    ``result`` is ``"HOLDS"`` (the universal property holds for EVERY member of the
    space -- ``certified == "exhaustive"``, ``search.complete`` is True),
    ``"VIOLATED"`` (a certified counterexample: ``witness`` is present and was
    independently re-certified -- ``certified == "witness"``) or ``"ABSTAIN"`` (no
    verdict: the space is above your ``bound`` or the platform ceiling, the time
    budget ran out, or the request is outside the library -- ``reason`` says which;
    never a partial pass). ``result``, ``certified``, ``proof_checked``,
    ``proof_summary`` and ``search`` are all computed from ONE source (the proven
    checker's decision) and always name the same verdict. ``answer`` is a
    one-sentence rendering the SDK builds from those same fields."""

    result: Required[str]  # "HOLDS" | "VIOLATED" | "ABSTAIN"
    witness: JsonDict | None  # iff VIOLATED: every agent's type + `agent` + `misreport`
    proof_checked: Required[bool]  # AUTHORITATIVE: false on every ABSTAIN
    proof_summary: Required[str]
    search: Required[VerifyPropertySearch]
    certified: str | None  # "exhaustive" | "witness" | None (ABSTAIN)
    reason: str | None  # ABSTAIN only
    witness_index: int | None  # VIOLATED only: 0-based position in the enumeration
    witness_detail: JsonDict | None  # exactly_one_verdict VIOLATED: cell, verdicts, coverage
    witness_recertification: JsonDict | None  # VIOLATED: the two kernel derivations
    inherited_provenance: list[JsonDict] | None  # certified-output params: per-source level
    resolved_payoffs: list[JsonDict] | None  # custom-game properties: the decided payoff table
    answer: str  # SDK-rendered from result/certified/search/witness (never free text)


class AuthorizeActionResult(TypedDict, total=False):
    """The permit/deny verdict ``agent_policy.authorize_action`` returns (and
    the ``verdict`` inside ``step``'s result). BRANCH on ``permitted`` to execute
    or not, on ``decision`` for label-specific logic (e.g. an ``escalate`` row), and
    on ``status`` to tell a proven deny from "no verdict reached"."""

    decision: Required[str]  # the deciding decision-table row's label
    permitted: Required[bool]
    proof_checked: Required[bool]
    # "decided" | "indeterminate" | "unavailable" -- branch on this for "no
    # verdict was reached" (replaces outcome == "indeterminate" / "unavailable").
    status: str
    outcome: str | None  # "permit" | "deny"; None when status != "decided"
    proof_summary: str
    denied_reason: str | None
    deciding_rule: Any
    certified_facts: list[Any]
    rejected_facts: list[Any]
    missing_inputs: list[str]
    stalled_stage: str | None
    query_diagnostics: JsonDict
    # On status == "indeterminate": which authored rules could not evaluate
    # ([{rule, description, fields}]) and what the default posture would decide
    # on acknowledge ({decision, outcome, permitted}).
    unevaluable_rules: list[JsonDict]
    posture_verdict: JsonDict | None


class SessionStep(TypedDict, total=False):
    """The ``step`` block of a :class:`StepResult`."""

    verdict: AuthorizeActionResult
    executed: bool
    effect: Any


class StepResult(TypedDict, total=False):
    """What ``agent_policy.step`` returns: the updated session + the mediated
    step (its ``verdict`` has the :class:`AuthorizeActionResult` shape)."""

    session: SessionResult
    step: SessionStep


class SessionResult(TypedDict, total=False):
    """A mediated agent session (``create_session`` / ``get_session``)."""

    id: str
    platform_id: int
    goal: str | None
    trace: list[Any]


class AdmittedControl(TypedDict, total=False):
    """One admitted control in an :class:`AuthorResult` / :class:`AgentPolicyStatus`."""

    name: str
    description: str
    kind: str


class RejectedProposal(TypedDict, total=False):
    """One rejected proposal in an :class:`AuthorResult` (surfaced, never dropped)."""

    name: str
    reason: str


class AuthorResult(TypedDict, total=False):
    """What ``agent_policy.author`` returns: the built gate + the admitted /
    rejected read-back. ``platform`` is the built gate platform record."""

    platform: PlatformOut
    admitted: list[AdmittedControl]
    rejected: list[RejectedProposal]
    policy_text: str
    decision_table: DecisionTable | None
    # Advisory consistency findings / declared rows no probe reached.
    warnings: list[JsonDict]
    unreached_rows: list[JsonDict]


class InputField(TypedDict, total=False):
    """A declared input field in :class:`AgentPolicyStatus`."""

    name: str
    type: str
    enum_values: list[Any]
    min_value: float
    max_value: float
    description: str


class RelationDecl(TypedDict, total=False):
    """A declared relation in :class:`AgentPolicyStatus`."""

    name: str
    columns: list[JsonDict]
    max_rows: int


class AgentPolicyStatus(TypedDict, total=False):
    """What ``agent_policy.status`` returns: the org's live gate + the declared
    input-field / relation contract for ``authorize_action`` / ``step``."""

    enabled: bool
    platform: PlatformOut | None
    policy_text: str
    admitted_controls: list[AdmittedControl]
    input_fields: list[InputField]
    relations: list[RelationDecl]
    decision_table: DecisionTable | None
    # Advisory soundness findings are computed when the policy is COMPILED and
    # persisted; ``findings_compiled_at`` / ``findings_compiler_build`` say when
    # and by which build, ``findings_stale`` is True when the running build has
    # moved on since (re-``author`` the policy to regenerate them).
    findings: list[JsonDict]
    findings_compiled_at: str | None
    findings_compiler_build: str | None
    running_build: str | None
    findings_stale: bool | None


# --- Prediction returns ----------------------------------------------------

class DiscoverySummary(TypedDict, total=False):
    """The summary ``discover_prediction_rules`` returns (``wait=True``)."""

    prediction_config_id: int
    total_accepted: int
    total_rejected: int
    rounds: int
    converged: bool
    convergence_reason: str


class DiscoveredRule(TypedDict, total=False):
    """One accepted rule in :class:`DiscoveredRules`."""

    id: int
    name: str
    description: str
    rule_type: str
    condition: JsonDict
    action: JsonDict
    priority: int
    is_active: bool
    fire_rate: float
    delta: float
    eval_metric: str
    discovery_round: int


class DiscoveredRules(TypedDict, total=False):
    """What ``discovered_prediction_rules`` returns."""

    platform_id: int
    prediction_config_id: int
    accepted_rules: list[DiscoveredRule]
    total_accepted: int


class MetricBlock(TypedDict, total=False):
    """A ``{r2, rmse, mae, n}`` metric block in :class:`NeurosymbolicComparison`."""

    r2: float
    rmse: float
    mae: float
    n: int


class ComparisonSeriesPoint(TypedDict, total=False):
    """One per-period point of a :class:`NeurosymbolicComparison` ``series``."""

    index: int
    time: str
    actual: float
    neural: float
    neurosymbolic: float
    rule_fired: bool


class NeurosymbolicComparison(TypedDict, total=False):
    """What ``neurosymbolic_comparison`` returns (``wait=True``)."""

    platform_id: int
    prediction_config_id: int
    target: str
    neural: MetricBlock
    neurosymbolic: MetricBlock
    delta: JsonDict  # {"r2": ..., "rmse": ...}
    n_adjustment_rules: int
    n_constraint_rules: int
    n_pending_rules: int
    fire_rate: float
    mode: str  # "active" | "preview_pending"
    series: list[ComparisonSeriesPoint]


class ForecastBlock(TypedDict, total=False):
    """The ``forecast`` sub-block of a :class:`SymbolicForecastResult`."""

    value: float
    lower: float
    upper: float
    interval_basis: str


class ProbabilityBasis(TypedDict, total=False):
    """The ``probability_basis`` on a :class:`PredictionRecord` — how the
    certified probability was derived + whether it certified."""

    method: str
    interval_basis: str
    interval_z: float
    direction: str  # "up" | "down"
    sigma: float
    threshold: float
    reason: str


class PredictionRecord(TypedDict, total=False):
    """The canonical Stage-A ``prediction_record`` on a
    :class:`SymbolicForecastResult` — a ready-to-persist, LEVEL-space,
    proof-carrying record. The decision layer reads ``value`` / ``interval`` /
    ``probability`` / ``fired_signals``; ``probability`` is ``None`` unless
    ``probability_certified`` (deny-on-failure). ``probability_computable`` is
    ``False`` when the threshold equals the value (no directional signal).

    ``neural_model_name`` (str | None) — the registry key of the neural-tier
    winner (e.g. ``"gbt"``); echoed from the forecast.

    ``neural_holdout_skill`` (float | None) — the holdout
    ``skill_vs_persistence`` of the winning neural model."""

    value: Required[float]
    probability: Required[float | None]
    probability_certified: Required[bool]
    probability_computable: Required[bool]
    name: str
    model_id: str
    as_of: str | None
    target_field: str
    horizon: int
    interval: JsonDict  # {"lower", "upper", "basis"}
    probability_basis: ProbabilityBasis
    fired_signals: list[Any]
    top_drivers: list[JsonDict]
    proof_ref: JsonDict
    why_certification: JsonDict
    forecast_tier: str | None
    neural_confidence_tau: float | None
    neural_model_name: str | None
    neural_holdout_skill: float | None
    sector: str | None
    period: str | None
    entity: str | None


class SymbolicForecastResult(TypedDict, total=False):
    """What ``symbolic_forecast`` returns. ``why`` (== ``accepted_drivers``) is
    the explanation; ``prediction_record`` is the canonical Stage-A output.
    ``why_certification`` (verified) / ``set_certificate`` (verified; the
    rule-SET certificate) / ``fitted_series`` (opt-in) are open
    blocks typed as :data:`JsonDict`.

    ``hit_rate_alpha`` (float) — the significance level used for the binomial
    hit-rate pre-filter that gates driver admission. Echoes the
    server's ACTUAL fitted value (default 0.05, server-configured).

    ``sign_base_rate`` (float) — the target's own dominant-sign base rate
    (fraction of fit-window periods moving in its more-common direction).
    Every accepted driver's hit-rate must beat this at ``hit_rate_alpha``.

    ``neural_model_name`` (str | None) — the registry key of the neural-tier
    winner selected during fit (e.g. ``"gbt"``, ``"ridge"``, ``"lasso"``,
    ``"lstm"``, ``"transformer"``); ``None`` when no neural model was fitted.

    ``neural_holdout_skill`` (float | None) — the holdout
    ``skill_vs_persistence`` of the winning neural model; ``None`` when no
    neural model was fitted.

    ``prediction_react_trajectory`` (dict | None) — the iterative-fit
    trajectory summary when the prediction was built via the iterative
    rule-fitting process. Carries ``total_turns``, ``best_turn``, ``best_skill``,
    ``skill_trajectory`` (list of per-turn skills), ``stop_reason``, and
    ``screen`` (the holdout screen applied). ``None`` when the iterative fit was
    not used.

    ``prediction_screen_enabled`` (bool) — whether the holdout prediction
    screen was active for this forecast.

    **fitted_series per-point rule-firing annotations:**

    When ``include_fitted_series=True``, each point in
    ``fitted_series.series[i]`` carries:

    ``forecast_tier`` (str) — on a trained-model series, ``'combined'`` on
    points where at least one rule fired and ``'model'`` on points where none fired.

    ``fired_rules`` (list[str]) — the names of admitted driver-rules whose
    condition held on that holdout row. Empty on ``baseline_anchor`` points
    (no driver fired).

    ``rule_layer_predicted`` (float) — the symbolic rule-layer-only
    prediction (depends on ``baseline_mode``).

    **per_tier_skill per-tier trading metrics:**

    When ``include_fitted_series=True`` and the config has a ``frequency``
    set, ``per_tier_skill`` carries per-tier trading metrics alongside the
    existing skill metrics.  Each tier entry (keyed by ``forecast_tier``
    label) and the ``all_points`` entry additionally contain:

    ``directional_pnl`` (float | None), ``sharpe_ratio`` (float | None),
    ``hit_rate`` (float | None), ``max_drawdown`` (float).

    Three component-layer entries are added:

    ``composed`` — trading metrics computed over ALL holdout points using
    the composed prediction: the per-point ``combined`` value when present,
    else ``predicted``. On a config with a
    trained model this differs from ``neural``; ``all_points`` scores the
    same composed series.

    ``rule_layer`` — trading metrics computed over ALL holdout points using
    the symbolic rule-layer-only prediction (``rule_layer_predicted``).

    ``neural`` — trading metrics computed over ALL holdout points using the
    GBT baseline prediction (``neural``). Present when
    ``baseline_mode='neural'`` (the default).

    The headline ``objective_value`` is aligned to the tier the served
    ``forecast`` value comes from (the ``served_tier`` key names it). Under
    ``baseline_mode='neural'`` (the default) the served value is always the
    ``composed`` path, so
    ``served_tier == 'composed'`` and ``objective_value`` equals
    ``per_tier_skill['composed']`` on the objective metric, even when another
    tier scores higher. ``per_tier_skill`` still carries every tier's metrics
    for comparison: ``per_tier_skill['rule_layer']`` shows the symbolic rules'
    standalone trading performance, and ``per_tier_skill['neural']`` shows
    the GBT baseline's standalone trading performance.

    .. note::

       ``baseline_mode='persistence'`` is not supported.  A forecast
       derived from the last observed value moves with spot and is
       untradeable.  Persistence is retained as a reference metric
       (``skill_vs_persistence``) for comparison only."""

    forecast: Required[ForecastBlock]
    why: Required[list[JsonDict]]
    prediction_record: Required[PredictionRecord]
    model_version: int | None  # id of the serving model version (None when untrained)
    dataset_ids: list[int] | None  # datasets that model was trained on
    target_field: str
    horizon: int
    baseline: float
    skill_vs_persistence: float
    backtest_skill_vs_persistence: float
    max_standalone_holdout_skill: float
    drivers_fired: int
    point_is_persistence: bool
    accepted_drivers: list[JsonDict]
    mode: str
    hit_rate_alpha: float
    sign_base_rate: float
    neural_model_name: str | None
    neural_holdout_skill: float | None
    prediction_react_trajectory: JsonDict | None
    prediction_screen_enabled: bool
    why_certification: JsonDict
    set_certificate: JsonDict
    fitted_series: JsonDict
    unmatched_overrides: list[str]
    discovery_mode: bool
    driver_report: list[JsonDict]
    served_tier: str
    objective_value: float


class DriverReportEntry(TypedDict, total=False):
    """One ranked driver in a :class:`FindDriversResult` ``driver_report``.

    Each entry is an aggregated base-series driver enriched with holdout
    evidence. ``holdout_skill`` is the MAX standalone holdout skill among
    contributing driver-rules; ``significance`` is the MAX fire-rate."""

    series: Required[str]
    label: Required[str]
    description: str
    known: bool
    importance: float
    importance_share: float
    strength: str  # "strong" | "moderate" | "weak"
    driver_count: int
    fired_on_latest_row: bool
    holdout_skill: float | None
    significance: float | None
    provenance: str  # "discovered" | "supplied"


class FindDriversResult(TypedDict, total=False):
    """What ``find_drivers`` returns -- a :class:`SymbolicForecastResult` with
    ``discovery_mode=True`` and a ``driver_report`` (the ranked drivers with
    their holdout evidence). The full ``why`` / ``forecast`` /
    ``prediction_record`` are still present for consumers that need them."""

    discovery_mode: Required[bool]
    driver_report: Required[list[DriverReportEntry]]
    forecast: Required[ForecastBlock]
    why: Required[list[JsonDict]]
    prediction_record: Required[PredictionRecord]
    target_field: str
    horizon: int
    baseline: float
    skill_vs_persistence: float
    backtest_skill_vs_persistence: float
    rule_layer_marginal: float | None
    max_standalone_holdout_skill: float
    drivers_fired: int
    point_is_persistence: bool
    accepted_drivers: list[JsonDict]
    aggregated_drivers: list[JsonDict]
    mode: str


class PredictionBlock(TypedDict, total=False):
    """The ``prediction`` sub-object of a :class:`PredictResult`.

    Since 1.0.0 ``value`` is LEVEL space by default for a differenced target and
    the change is exposed alongside as ``value_change`` (``value_space ==
    "level"``); on the no-history path ``value`` stays the raw change and
    ``value_space == "transformed_unreconstructed"`` (treat as unreliable). This
    is documented as an OPEN block server-side (it may carry additional keys), so
    treat these fields as the documented subset, not an exhaustive list."""

    value: Required[float]
    value_space: Required[str]  # "level" | "transformed_unreconstructed"
    value_change: float | None
    target_transform: str | None
    baseline: float | None
    lower_bound: float | None
    upper_bound: float | None
    raw_value: float | None


class PredictResult(TypedDict, total=False):
    """What ``predictions.predict`` returns. ``prediction`` is the point forecast
    (:class:`PredictionBlock`); ``explanation`` (with ``explain=True``) is an
    OPEN block (``feature_importance`` / ``model`` / rules fired / ``narrative``)
    typed as :data:`JsonDict`."""

    platform_id: Required[int]
    target: Required[str]
    mode: Required[str]  # "timeseries" | "cross_sectional"
    prediction: Required[PredictionBlock]
    horizon: int | None
    frequency: str | None
    explanation: JsonDict
    unmatched_overrides: list[str]


class ResidualDiagnosis(TypedDict, total=False):
    """What ``residual_diagnosis`` returns — a drift-vs-correction hypothesis
    with its evidence."""

    residual: float
    z: float
    breached: bool
    diagnosis: str
    decayed_drivers: list[Any]
    stable_drivers: list[Any]
    evidence: JsonDict
