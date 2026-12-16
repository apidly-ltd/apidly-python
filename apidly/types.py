"""Response shapes of API v1 as TypedDicts. A key the OpenAPI schema lists as ``required`` is required here too (so
``page["plans"]`` type-checks without a guard); every other key is optional, and a response may carry more keys than listed.

Money fields come as ``...Micros`` (a string of integer millionths of a US dollar, exact) with a ``...Usd`` twin.
"""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional, TypedDict, Union


#: Why a server is in its status (``Server.statusReason``). ``deletion_scheduled``: suspended for the balance while
#: already stopped, deleted with its disk at the scheduled date unless credit is added. New codes may be added.
ServerStatusReason = Literal[
    "start_unavailable",
    "launch_failed",
    "machine_lost",
    "machine_problem",
    "launch_retrying",
    "rental_ended",
    "start_crashed",
    "deletion_scheduled",
    "platform_stopped",
    "stopped_outside",
]


class Balance(TypedDict):
    balanceMicros: str
    balanceUsd: str
    burnPerHourMicros: str
    burnPerHourUsd: str
    runwayHours: Optional[float]
    state: str
    graceUntil: Optional[str]
    monthToDateMicros: str
    monthToDateUsd: str


class ServerOutage(TypedDict):
    """Set while a server's host is offline: nothing is charged from ``since`` on."""

    since: str


#: The last outage of a server's host that ended (`from` is a Python keyword, so this one is written as a call).
ServerLastOutage = TypedDict("ServerLastOutage", {"from": str, "to": str})


class _ServerRequired(TypedDict):
    id: str
    planId: str
    label: str
    tags: List[str]
    status: str
    createdAt: str
    deploymentId: Optional[str]
    templateId: Optional[str]
    note: Optional[str]
    pricing: str
    statusMessage: Optional[str]
    gpuModel: str
    gpuCount: int
    vramGb: int
    vcpus: int
    ramGb: int
    diskGb: int
    region: Optional[str]  # English country name; "Unknown region" when unreadable
    regionCode: Optional[str]  # ISO 3166-1 alpha-2
    continent: Optional[str]
    launchMode: str
    kind: Literal["container", "vm"]  # "vm": a full VM (SSH only)
    hourlyPriceMicros: str
    hourlyPriceUsd: str
    storageHourlyMicros: str
    storageHourlyUsd: str
    transferPriceMicrosPerGb: str
    transferPriceUsdPerGb: str
    startedAt: Optional[str]
    stoppedAt: Optional[str]
    destroyedAt: Optional[str]
    connection: Optional[Dict[str, Any]]
    launchAttempt: Optional[Dict[str, int]]
    hardware: Optional[Dict[str, Any]]
    reservedUntil: Optional[str]
    maxHourlyPriceMicros: Optional[str]
    maxHourlyPriceUsd: Optional[str]
    interruptedAt: Optional[str]
    outage: Optional[ServerOutage]
    lastOutage: Optional[ServerLastOutage]
    statusReason: Optional[ServerStatusReason]
    suspendedReason: Optional[Literal["balance", "hold"]]
    startError: Optional[
        Literal[
            "gpu_unsupported",
            "out_of_memory",
            "model_auth",
            "model_not_found",
            "port_in_use",
            "exec_format",
        ]
    ]
    startWarning: Optional[
        Literal[
            "gpu_unsupported",
            "out_of_memory",
            "model_auth",
            "model_not_found",
            "port_in_use",
            "exec_format",
        ]
    ]
    startProgress: Optional[Dict[str, Any]]
    setupState: Optional[Literal["finishing", "unconfirmed"]]
    availableUntil: Optional[str]


class Server(_ServerRequired, total=False):
    autoExtend: bool
    keepOnStartError: bool
    requested: Optional[RequestedSettings]
    metrics: Optional[Dict[str, Any]]


class Alternative(TypedDict):
    """An in-stock plan offered instead of one that could not launch. Start a new request with its ``planId``."""

    planId: str
    name: str
    hourlyPriceMicros: str
    hourlyPriceUsd: str
    withinAgreed: bool


class _DeploymentRequired(TypedDict):
    id: str
    status: str
    createdAt: str
    planId: str
    templateId: str
    label: str
    diskGb: int
    sshKeyIds: List[str]
    envKeys: List[str]
    reason: Optional[str]
    hourlyPriceMicros: str
    hourlyPriceUsd: str
    pricing: str
    fallbackPlanIds: List[str]
    allowSelfStop: bool
    instanceId: Optional[str]
    serverId: Optional[str]
    requested: RequestedSettings
    decidedAt: Optional[str]
    storageHourlyMicros: str
    storageHourlyUsd: str
    tags: List[str]


class Deployment(_DeploymentRequired, total=False):
    alternatives: List[Alternative]
    # A `rejected` request only, when staff picked a category; `reason` is then the staff note alone.
    declineCategory: Optional[
        Literal[
            "verification",
            "payment_risk",
            "usage_policy",
            "capacity",
            "info_needed",
            "other",
        ]
    ]
    startError: Literal[
        "gpu_unsupported",
        "out_of_memory",
        "model_auth",
        "model_not_found",
        "port_in_use",
        "exec_format",
    ]
    statusMessage: str
    chargedMicros: str
    chargedUsd: str
    chargedSeconds: Optional[int]
    refundedMicros: str
    refundedUsd: str


class RequestedSettings(TypedDict):
    """What a server request was made with (variable names only, never a value)."""

    planId: str
    templateId: str
    diskGb: int
    pricing: str
    fallbackPlanIds: List[str]
    constraints: Optional[LaunchConstraints]
    allowSelfStop: bool
    webTerminal: bool
    sshKeyIds: List[str]
    envKeys: List[str]
    volumeId: Optional[str]
    volumeMountPath: Optional[str]
    automation: Optional[Dict[str, Any]]


class _PlanRequired(TypedDict):
    id: str
    name: str
    gpuModel: str
    hourlyPriceMicros: str
    availability: str
    slug: str
    gpuCount: int
    vramGb: int
    vcpus: int
    ramGb: int
    diskGb: int
    hourlyPriceUsd: str
    storageHourlyMicrosPerGb: str
    storageHourlyUsdPerGb: str
    transferPriceMicrosPerGb: str
    transferPriceUsdPerGb: str
    variants: List[List[Any]]
    fx: Optional[List[float]]
    # Apidly performance index: one GPU of the reference model = 100.
    performanceIndex: Optional[int]
    # Deprecated name of performanceIndex (same value).
    perf: Optional[float]
    endsSoon: Optional[int]
    earliestEndAt: Optional[str]
    interruptibleHourlyPriceMicros: Optional[str]
    monthlyPriceMicros: Optional[str]
    monthlyPriceUsd: Optional[str]
    tier: Literal["standard", "performance", "enterprise"]
    featured: bool
    sort: int
    priceSyncedAt: Optional[str]
    interruptibleHourlyPriceUsd: Optional[str]


class Plan(_PlanRequired, total=False):
    pass


class LaunchConstraints(TypedDict, total=False):
    """Hardware a launch needs (``constraints`` of a server request); unknown keys are refused."""

    region: Literal["na", "eu", "ap", "other"]
    hosting: Literal["enhanced", "standard"]
    reliability: Literal["high"]
    minCpuCores: int
    minRamGb: int
    minDownMbps: int
    minUpMbps: int
    minCudaMajor: int
    directPorts: bool
    cpuFamily: Literal[
        "amd-epyc", "amd-ryzen", "amd-threadripper", "intel-xeon", "intel-core", "other"
    ]
    # Disk read speed in MB per second, at least.
    minDiskBandwidthMBps: int
    # CPU-to-GPU (PCIe) bandwidth in GB per second, at least.
    minPcieBandwidthGBps: float
    # A public address that stays the same across restarts.
    staticIp: bool


class TemplateConstraints(LaunchConstraints, total=False):
    """Hardware a template needs; plans that miss it are refused at launch."""

    minGpuCount: int
    minDiskGb: int
    # ``minRamGb``, ``minCpuCores``, ``minDownMbps``, ``minCudaMajor``, ``hosting`` and ``reliability`` are inherited from
    # LaunchConstraints (same types and allowed values).


class _TemplatePortRequired(TypedDict):
    port: int
    protocol: Literal["tcp", "udp"]


class TemplatePort(_TemplatePortRequired, total=False):
    label: str


class _TemplateRequired(TypedDict):
    id: str
    name: str
    image: str
    launchMode: str
    custom: bool
    kind: Literal["container", "vm"]  # "vm": a full VM image (SSH only)
    slug: str
    summary: str
    category: str
    tag: Optional[str]
    env: Dict[str, str]
    ports: List[TemplatePort]
    defaultDiskGb: int
    minVramGb: int
    recommendedVramGb: Optional[int]
    constraints: TemplateConstraints
    latestCudaTag: bool
    args: Optional[str]
    description: str
    secretEnvKeys: List[str]
    registryId: Optional[str]
    firstBootMinutes: Optional[int]
    revision: int
    startScript: Optional[str]
    # Deprecated name of startScript (same value), answered until 2027-05-31.
    onStart: Optional[str]
    appPort: Optional[int]
    inference: Optional[Dict[str, Any]]
    sort: int
    createdAt: str


class Template(_TemplateRequired, total=False):
    pass


class SshKey(TypedDict):
    id: str
    name: str
    fingerprint: str
    publicKey: str
    createdAt: str


class LedgerEntry(TypedDict):
    id: str
    type: str
    amountMicros: str
    amountUsd: str
    balanceAfterMicros: str
    balanceAfterUsd: str
    description: Optional[str]
    instanceId: Optional[str]
    createdAt: str


class _InvoiceRequired(TypedDict):
    id: str
    kind: str
    number: Optional[str]
    amountCents: int
    currency: str
    status: str
    hostedUrl: Optional[str]
    pdfUrl: Optional[str]
    createdAt: str
    periodStart: Optional[str]
    periodEnd: Optional[str]
    amountMicros: str
    amountUsd: str


class Invoice(_InvoiceRequired, total=False):
    pass


class _MemberRequired(TypedDict):
    userId: str
    name: str
    email: Optional[str]  # null when the owner hides members' emails and the key lacks team.manage
    role: str
    roleId: Optional[str]
    roleName: str
    permissions: List[str]
    joinedAt: str


class Member(_MemberRequired, total=False):
    spendingLimit: Dict[str, Any]


class TeamRole(TypedDict):
    id: str
    name: str
    description: str
    builtin: bool
    permissions: List[str]
    memberCount: int


class RolesResponse(TypedDict):
    roles: List[TeamRole]


class GpuModel(TypedDict):
    gpuModel: str
    vramGb: int
    fromHourlyPriceMicros: str
    fromHourlyPriceUsd: str
    availability: str
    gpuCounts: List[int]
    plans: int


class ServerEvent(TypedDict):
    id: str
    type: str
    message: Optional[str]
    actorType: str
    createdAt: str
    code: Optional[str]
    params: Optional[Dict[str, Union[str, float]]]
    reason: Optional[str]
    keyName: Optional[str]


class _UsageRowRequired(TypedDict):
    key: str
    totalMicros: str
    label: Optional[str]
    destroyed: bool
    computeMicros: str
    storageMicros: str
    totalUsd: str
    transferMicros: str
    transferUsd: str
    transferTenths: Optional[int]
    tags: List[str]
    computeUsd: str
    computeSeconds: int
    storageUsd: str
    storageSeconds: int
    volumeMicros: str
    volumeUsd: str
    volumeSeconds: int


class UsageRow(_UsageRowRequired, total=False):
    isVolume: bool


WebhookEventType = Literal[
    "server.requested",
    "server.approved",
    "server.rejected",
    "server.cancelled",
    "server.provisioning",
    "server.running",
    "server.stopped",
    "server.interrupted",
    "server.failed",
    "server.destroyed",
    "server.resumed",
    "server.offline",
    "server.back_online",
    "server.disk_low",
    "server.gpu_idle",
    "server.rental_ending",
    "server.rental_ended",
    "plan.available",
    "endpoint.created",
    "endpoint.paused",
    "endpoint.resumed",
    "endpoint.stopped",
    "endpoint.deleted",
    "endpoint.scaled",
    "endpoint.job.completed",
    "endpoint.key_limit_reached",
    "payment.failed",
    "balance.low",
    "balance.exhausted",
    "balance.topped_up",
    "invoice.created",
    "budget.threshold",
    "alert.triggered",
    "member.invited",
    "member.joined",
    "member.removed",
    "api_key.created",
    "api_key.revoked",
    "api_key.rotated",
    "api_key.updated",
    "api_key.limit_reached",
    "transfer.completed",
    "transfer.failed",
    "transfer.unverified",
    "volume.created",
    "volume.deleted",
    "server.contract_expiring",
    "server.contract_expired",
]


class _WebhookRequired(TypedDict):
    id: str
    url: str
    description: str
    events: List[WebhookEventType]
    active: bool
    format: Literal["json", "slack", "discord", "teams", "gchat"]
    disabledReason: Optional[str]
    secretHint: str
    consecutiveFailures: int
    lastDeliveryAt: Optional[str]
    lastSuccessAt: Optional[str]
    createdAt: str


class Webhook(_WebhookRequired, total=False):
    pass


class WebhookDelivery(TypedDict):
    id: str
    eventId: str
    type: str
    status: str
    attempts: int
    responseCode: Optional[int]
    durationMs: Optional[int]
    createdAt: str
    endpointId: str
    isTest: bool
    responseSnippet: Optional[str]
    lastAttemptAt: Optional[str]
    nextAttemptAt: Optional[str]


class _GroupRequired(TypedDict):
    id: str
    name: str
    planId: str
    templateId: str
    diskGb: int
    sshKeyIds: List[str]
    envKeys: List[str]
    maxHourlyPriceMicros: Optional[str]
    maxHourlyPriceUsd: Optional[str]
    # Hardware requirements of every server the group launches; None for none.
    constraints: Optional[LaunchConstraints]
    desiredCount: int
    minCount: Optional[int]
    maxCount: Optional[int]
    scaleDown: str
    schedule: Optional[Dict[str, Any]]
    status: str
    pausedReason: Optional[str]
    pausedAt: Optional[str]
    createdAt: str


class Group(_GroupRequired, total=False):
    pass


class GroupDistributedNode(TypedDict):
    id: str
    label: str
    status: str
    host: Optional[str]  # None while the server has no address
    rank: int  # NODE_RANK: 0 is the first server launched
    env: Dict[str, str]  # ``common`` plus this server's NODE_RANK; rank 0 may get 127.0.0.1 and the container port when the port is remapped


class GroupDistributed(TypedDict):
    """Environment for PyTorch distributed over a group's servers (``groups.get``)."""

    common: Dict[str, str]  # MASTER_ADDR, MASTER_PORT, WORLD_SIZE, NNODES; empty until the first server has an address
    ready: bool  # every server running with an address; read again after a server is replaced
    note: Optional[str]  # why ``ready`` is False
    nodes: List[GroupDistributedNode]


# Pages: ``nextCursor`` is None on the last page.
class ServersPage(TypedDict):
    servers: List[Server]
    nextCursor: Optional[str]


class PlansPage(TypedDict):
    plans: List[Plan]
    nextCursor: Optional[str]


class TemplatesPage(TypedDict):
    templates: List[Template]
    nextCursor: Optional[str]


class SshKeysPage(TypedDict):
    keys: List[SshKey]
    nextCursor: Optional[str]


class DeploymentsPage(TypedDict):
    deployments: List[Deployment]
    nextCursor: Optional[str]


class LedgerPage(TypedDict):
    entries: List[LedgerEntry]
    nextCursor: Optional[str]


class InvoicesPage(TypedDict):
    invoices: List[Invoice]
    nextCursor: Optional[str]


class MembersPage(TypedDict):
    members: List[Member]
    nextCursor: Optional[str]


class GpuBenchmarkMetric(TypedDict):
    id: str
    benchmark: str
    metric: str
    unit: str
    median: float
    runs: int
    samples: List[float]
    perDollar: Optional[float]


class GpuBenchmark(TypedDict):
    gpuModel: str
    gpuCount: int
    runs: int
    measuredAt: str
    source: str
    metrics: List[GpuBenchmarkMetric]


class BenchmarksPage(TypedDict):
    benchmarks: List[GpuBenchmark]
    nextCursor: Optional[str]


class GpusPage(TypedDict):
    gpus: List[GpuModel]
    nextCursor: Optional[str]


class EventsPage(TypedDict):
    events: List[ServerEvent]
    nextCursor: Optional[str]


class _EndpointRolloutRequired(TypedDict):
    state: str
    startedAt: str
    total: int
    replaced: int
    finishedAt: Optional[str]
    reasonCode: Optional[str]
    reason: Optional[str]
    canRollBack: bool
    automatic: bool


class EndpointRollout(_EndpointRolloutRequired, total=False):
    pass


class EndpointJobInput(TypedDict, total=False):
    """Body of ``endpoints.create_job``. ``priority`` (-10 to 10, default 0): higher goes to a worker first, oldest
    first within one priority. ``queueTtlSeconds`` (60-3600) and ``resultTtlSeconds`` (60-86400): shorter lifetimes."""

    path: str
    method: str
    query: str
    input: Any
    bodyBase64: str
    contentType: str
    webhook: bool
    cost: int
    priority: int
    queueTtlSeconds: int
    resultTtlSeconds: int


class _EndpointModelCacheRequired(TypedDict):
    enabled: bool
    sizeGb: int
    hfHome: str
    path: str
    reuse: str


class EndpointModelCache(_EndpointModelCacheRequired, total=False):
    """`modelCache` of an endpoint (only while the platform offers it). Send `{"enabled": True, "sizeGb": 50}` on
    create or update, `{"enabled": False}` to remove it. The GB are added to each worker's disk and billed as disk;
    weights are reused by the same worker on its own host, never shared between hosts."""

    hourlyPriceMicros: str
    hourlyPriceUsd: str


class _EndpointPlanPerfRequired(TypedDict):
    perf: int
    samples: int
    at: str


class EndpointPlanPerf(_EndpointPlanPerfRequired, total=False):
    pass


class EndpointWarmupCheck(TypedDict):
    """Check before traffic: a new worker takes requests only after it passes. Send it on create or update (``None``
    turns it off). ``minPerfRatio`` (0.1-1): its reported benchmark score must reach this share of its GPU plan's
    learned average; ``maxFirstResponseMs`` (50-3000): its first successful health answer must arrive within this
    time. Either may be ``None``. A worker that fails is replaced (event ``warmup_failed``; at most 3 workers per hour are failed, after that new workers join unchecked and ``warmup_relaxed`` is recorded)."""

    minPerfRatio: Optional[float]
    maxFirstResponseMs: Optional[int]


class EndpointKeyLimit(TypedDict):
    """The API key an endpoint's usage counts toward; ``reached`` = its monthly limit is reached, so no new worker starts."""

    keyId: str
    reached: bool


class _EndpointGroupRequired(TypedDict):
    name: str
    plans: List[Dict[str, Any]]
    id: Optional[str]
    implicit: bool
    position: int
    minWorkers: int
    maxWorkers: int
    maxPriceMicros: Optional[str]
    maxPriceUsd: Optional[str]
    activeWorkers: int
    readyWorkers: int


class EndpointGroup(_EndpointGroupRequired, total=False):
    pass


class SubAccount(TypedDict):
    """A sub-account: an organization under this one with its own members, servers, keys and wallet."""

    id: str
    name: str
    slug: str
    status: str
    createdAt: str
    balanceMicros: str
    balanceUsd: str
    monthSpendMicros: str
    monthSpendUsd: str
    spendLimitMicros: Optional[str]
    spendLimitUsd: Optional[str]
    members: int
    servers: int


class CreditTransfer(TypedDict):
    """Paid credit moved between an organization and one of its sub-accounts."""

    id: str
    direction: str
    parentId: str
    parentName: str
    childId: str
    childName: str
    amountMicros: str
    amountUsd: str
    note: str
    createdAt: str


class _TopupBonusTierRequired(TypedDict):
    minCents: int
    bonusCents: int
    minMicros: str
    minUsd: str
    bonusMicros: str
    bonusUsd: str


class TopupBonusTier(_TopupBonusTierRequired, total=False):
    """A paid top-up of at least ``minCents`` earns ``bonusCents`` of promotional credit."""

    firstPaymentExtraCents: int
    """Extra a first qualifying top-up inside this tier gets, after the margin cap."""
    firstPaymentExtraMicros: str
    firstPaymentExtraUsd: str


class _TopupBonusRequired(TypedDict):
    firstPayment: bool
    firstPaymentExtraCents: int
    firstPaymentMinCents: int
    tiers: List[TopupBonusTier]
    firstPaymentExtraMicros: str
    firstPaymentExtraUsd: str
    firstPaymentMinMicros: str
    firstPaymentMinUsd: str


class TopupBonus(_TopupBonusRequired, total=False):
    """``GET /billing/topup-bonus``. Promotional credit is used for servers like any credit but is never refunded or
    transferred."""



class _TopupBonusQuoteRequired(TypedDict):
    bonusCents: int
    firstExtraCents: int
    totalCents: int
    firstPayment: bool
    bonusMicros: str
    bonusUsd: str
    firstExtraMicros: str
    firstExtraUsd: str
    totalMicros: str
    totalUsd: str


class TopupBonusQuote(_TopupBonusQuoteRequired, total=False):
    """The bonus a started top-up earns, granted as promotional credit when the payment completes."""



class Error(TypedDict):
    error: Dict[str, Any]


class ServerHardware(TypedDict):
    cpuName: Optional[str]
    cudaMax: Optional[float]
    diskBwMBs: Optional[float]
    diskName: Any
    driverVersion: Optional[str]
    gpuMemBwGBs: Optional[float]
    hosting: Optional[Literal["enhanced", "standard"]]
    netDownMbps: Optional[float]
    netUpMbps: Optional[float]
    regionGroup: Optional[Literal["na", "eu", "ap", "other"]]


class _TemplateShareRequired(TypedDict):
    id: str
    templateId: str
    token: str
    status: Literal["active", "revoked", "disabled", "expired"]
    displayName: Optional[str]
    includeStartScript: bool
    expiresAt: Optional[str]
    viewCount: int
    importCount: int
    createdAt: str


class TemplateShare(_TemplateShareRequired, total=False):
    pass


class _ReferralsRequired(TypedDict):
    enabled: bool
    code: Optional[str]
    signups: int
    qualified: int


class Referrals(_ReferralsRequired, total=False):
    codeActive: bool
    underReview: int
    earnedMicros: str
    earnedUsd: str
    pendingMicros: str
    pendingUsd: str
    rules: Optional[Dict[str, Any]]


class Region(TypedDict):
    region: str
    regionCode: Optional[str]
    continent: Optional[
        Literal[
            "africa",
            "antarctica",
            "asia",
            "europe",
            "north_america",
            "oceania",
            "south_america",
        ]
    ]
    servers: int


class Reservation(TypedDict):
    id: str
    serverId: str
    serverLabel: Optional[str]
    status: Literal[
        "pending", "active", "expired", "ended_early", "machine_failed", "failed"
    ]
    termMonths: int
    termDays: int
    startsAt: str
    endsAt: str
    endedAt: Optional[str]
    prepaidMicros: str
    prepaidUsd: str
    hourlyPriceMicros: str
    hourlyPriceUsd: str
    reservedHourlyMicros: str
    reservedHourlyUsd: str
    creditedMicros: str
    creditedUsd: str
    savingBps: int
    createdAt: str


class ReservationTerm(TypedDict):
    months: int
    termDays: int
    endsAt: str
    hourlyPriceMicros: str
    hourlyPriceUsd: str
    reservedHourlyMicros: str
    reservedHourlyUsd: str
    totalMicros: str
    totalUsd: str
    savingMicros: str
    savingUsd: str
    discountBps: int
    beyondAvailability: bool
    canAfford: bool


class PriceAmounts(TypedDict, total=False):
    """``details["shownPrice"]`` and ``details["currentPrice"]`` of ``price_changed`` and ``quote_changed``."""

    hourlyMicros: str
    hourlyUsd: str
    maxHourlyMicros: str
    maxHourlyUsd: str
    storageHourlyMicros: str
    storageHourlyUsd: str
    transferPriceMicrosPerGb: str
    transferPriceUsdPerGb: str
    totalMicros: str
    totalUsd: str
    maxChargeMicros: str
    maxChargeUsd: str


class _ServerQuoteRequired(TypedDict):
    planId: str
    templateId: str
    diskGb: int
    pricing: Literal["on_demand", "interruptible"]
    hourlyPriceMicros: str
    storageHourlyMicros: str
    totalHourlyMicros: str
    blockers: List[Dict[str, Any]]
    hourlyPriceUsd: str
    storageHourlyUsd: str
    totalHourlyUsd: str
    transferPriceMicrosPerGb: str
    transferPriceUsdPerGb: str
    consentHourlyMicros: Optional[str]
    consentHourlyUsd: Optional[str]


class ServerQuote(_ServerQuoteRequired, total=False):
    balanceMicros: str
    balanceUsd: str
    requiredBalanceMicros: str
    requiredBalanceUsd: str


class ServerBatch(TypedDict):
    """What ``servers.create(..., count=N)`` answers for N above 1: one entry per server, in order. Each entry has
    ``index`` and ``label`` plus either that server's one-server answer (``deployment``, ``server``, ``automation``) or
    its ``error`` (``code``, ``message``, ``status``)."""

    count: int
    launched: int
    failed: int
    servers: List[Dict[str, Any]]


class _TopupStartedRequired(TypedDict):
    amountCents: int
    checkoutUrl: str
    amountMicros: str
    amountUsd: str


class TopupStarted(_TopupStartedRequired, total=False):
    bonus: TopupBonusQuote


class _EndpointRequired(TypedDict):
    id: str
    name: str
    status: Literal["active", "paused", "stopped"]
    url: str
    planId: str
    templateId: str
    diskGb: int
    modelCache: Optional[Dict[str, Any]]
    envKeys: List[str]
    constraints: Optional[Dict[str, Any]]
    pausedReason: Optional[str]
    pausedAt: Optional[str]
    lastRequestAt: Optional[str]
    httpPort: int
    healthPath: str
    apiKind: Literal["openai", "tgi", "http"]
    minWorkers: int
    maxWorkers: int
    idleSeconds: int
    targetConcurrency: int
    startupSeconds: int
    coldStartNote: str
    maxHourlySpendMicros: Optional[str]
    maxHourlySpendUsd: Optional[str]
    monthlySpendCapMicros: Optional[str]
    monthlySpendCapUsd: Optional[str]
    resumeAtNewMonth: bool
    releaseStoppedAtCap: bool
    desiredWorkers: int
    minWarmWorkers: int
    warmPercent: int
    desiredWarm: int
    maxQueueSeconds: int
    targetQueueSeconds: int
    fallbackPlanIds: List[str]
    rollout: Union[EndpointRollout, Any]
    rolloutMaxSurge: int
    autoRollback: bool
    rateLimitPerMinute: Optional[int]
    warmupCheck: Optional[EndpointWarmupCheck]
    perfByPlan: Dict[str, EndpointPlanPerf]
    jobMode: Literal["sync", "kit"]
    jobTimeoutSeconds: int
    openaiBaseUrl: str
    createdAt: str


class Endpoint(_EndpointRequired, total=False):
    activeWorkers: int
    readyWorkers: int
    keyLimit: Optional[EndpointKeyLimit]


class EndpointWorker(TypedDict):
    id: str
    kind: Literal["deployment", "instance"]
    label: str
    status: str
    ready: bool
    inFlight: int
    requests: int
    lastProbeAt: Optional[str]
    readyAt: Optional[str]
    startProgress: Optional[Dict[str, Any]]
    warm: bool
    outdated: bool
    draining: bool
    planId: Optional[str]
    perf: Optional[float]
    warmup: Optional[Literal["pending", "passed", "failed"]]
    hourlyPriceMicros: str
    hourlyPriceUsd: str
    startedAt: Optional[str]
    createdAt: str
    directUrl: Optional[str]


class _EndpointModelChoiceRequired(TypedDict):
    model: Dict[str, Any]
    template: Dict[str, Any]
    plan: Dict[str, Any]
    name: str
    diskGb: int
    gpuMemoryGb: int
    readyMinutes: int
    compat: Literal["ok", "unverified"]
    minWorkers: int
    maxWorkers: int
    startupSeconds: int
    env: Dict[str, str]
    tokenSecret: Optional[str]
    workerHourlyMicros: str
    workerHourlyUsd: str
    minHourlyMicros: str
    minHourlyUsd: str
    maxHourlyMicros: str
    maxHourlyUsd: str


class EndpointModelChoice(_EndpointModelChoiceRequired, total=False):
    modelCache: Dict[str, Any]


class _EndpointCreatedRequired(TypedDict):
    endpoint: Endpoint
    monthlySpendCapFromDefault: bool


class EndpointCreated(_EndpointCreatedRequired, total=False):
    fromModel: EndpointModelChoice


class _EndpointJobRequired(TypedDict):
    id: str
    status: Literal["queued", "running", "succeeded", "failed", "cancelled", "expired"]
    path: str
    endpointId: str
    mode: Literal["sync", "kit"]
    method: str
    requestBytes: int
    cost: int
    priority: int
    queueTtlSeconds: int
    resultTtlSeconds: int
    timeoutSeconds: int
    webhook: bool
    keepRequest: bool
    retryOf: Optional[str]
    retryable: bool
    attempts: int
    errorCode: Optional[str]
    resultStatus: Optional[int]
    resultBytes: Optional[int]
    progress: Any
    createdAt: str
    startedAt: Optional[str]
    finishedAt: Optional[str]
    expiresAt: str


class EndpointJob(_EndpointJobRequired, total=False):
    pass


class _FunctionDeploymentRequired(TypedDict):
    id: str
    name: str
    version: int
    endpointId: str
    tag: Optional[str]
    entry: str
    attr: str
    files: List[str]
    requirements: List[str]
    packageHash: str
    gpu: List[str]
    planId: Optional[str]
    ttlSeconds: int
    timeoutSeconds: int
    maxWorkers: Optional[int]
    concurrency: Optional[int]
    status: str
    pausedReason: Optional[str]
    desiredWorkers: int
    lastCallAt: Optional[str]
    loadError: Optional[str]
    createdAt: str
    updatedAt: str


class FunctionDeployment(_FunctionDeploymentRequired, total=False):
    """A deployed function (the source is never returned, only the names of its files)."""


class FunctionVersionDeployedBy(TypedDict):
    userId: Optional[str]
    apiKeyId: Optional[str]
    apiKeyName: Optional[str]


class _FunctionVersionRequired(TypedDict):
    version: int
    active: bool
    createdAt: str
    deployedBy: FunctionVersionDeployedBy
    source: Literal["deploy", "rollback"]
    rolledBackFrom: Optional[int]
    packageHash: str
    tag: Optional[str]
    entry: str
    attr: str
    files: List[str]
    requirements: List[str]
    gpu: List[Any]
    ttlSeconds: int
    timeoutSeconds: int


class FunctionVersion(_FunctionVersionRequired, total=False):
    """One stored version of a deployed function (`functions.versions`)."""


class FunctionCallError(TypedDict):
    type: str
    message: str
    traceback: str


class _FunctionCallRequired(TypedDict):
    id: str
    function: str
    status: Literal["queued", "running", "succeeded", "failed", "cancelled", "expired"]
    errorCode: Optional[str]
    progress: Any
    createdAt: str
    startedAt: Optional[str]
    finishedAt: Optional[str]
    value: Any
    error: Optional[FunctionCallError]


class FunctionCall(_FunctionCallRequired, total=False):
    pass


class VolumeOutage(TypedDict):
    """The volume cannot be reached and is not charged, since `since`."""

    reason: Literal["offline", "missing"]
    since: str


#: The last outage of a volume that ended (`from` is a Python keyword, so this one is written as a call).
VolumeLastOutage = TypedDict(
    "VolumeLastOutage",
    {
        "reason": Literal["offline", "missing"],
        "from": str,
        "to": str,
    },
)


class _VolumeRequired(TypedDict):
    id: str
    name: str
    sizeGb: int
    status: str
    instanceId: Optional[str]
    region: Optional[str]
    regionCode: Optional[str]
    planId: Optional[str]
    hourlyPriceMicros: str
    hourlyPriceUsd: str
    scheduledDeletionAt: Optional[str]
    outage: Optional[VolumeOutage]
    lastOutage: Optional[VolumeLastOutage]
    attachable: bool
    legacy: bool
    createdAt: str


class Volume(_VolumeRequired, total=False):
    pass


class _TransferRequired(TypedDict):
    id: str
    kind: Literal["copy", "backup", "restore", "import"]
    status: Literal[
        "running", "verifying", "completed", "failed", "cancelled", "unverified"
    ]
    srcInstanceId: Optional[str]
    dstInstanceId: Optional[str]
    srcPath: Optional[str]
    dstPath: Optional[str]
    connectionId: Optional[str]
    scheduled: bool
    percent: Optional[int]
    phase: Optional[Literal["copying", "checking"]]
    reason: Optional[str]
    message: Optional[str]
    createdAt: str
    finishedAt: Optional[str]


class Transfer(_TransferRequired, total=False):
    pass


class _CloudConnectionRequired(TypedDict):
    id: str
    name: str
    kind: Literal["s3", "b2", "hf"]
    bucket: str


class CloudConnection(_CloudConnectionRequired, total=False):
    endpoint: Optional[str]
    region: Optional[str]
    repoType: Optional[Literal["model", "dataset"]]
    revision: Optional[str]
    prefix: Optional[str]
    keyHint: str
    status: str
    createdAt: str


class Registry(TypedDict):
    id: str
    host: str
    username: str
    last4: str
    createdAt: str


class ServerSshKey(TypedDict):
    id: str
    name: str
    fingerprint: str
    attached: bool


class ServerSshKeys(TypedDict):
    keys: List[ServerSshKey]
    live: bool


class GatewayDomain(TypedDict):
    id: str
    status: Literal["pending", "verified", "active", "failed"]
    verifiedAt: Optional[str]
    txt: Dict[str, Any]
    cname: Dict[str, Any]


class GatewayRoute(TypedDict):
    id: str
    port: int
    host: str
    url: str
    access: Literal["public", "private"]
    allowedIps: Optional[List[str]]
    isApp: bool
    domains: List[GatewayDomain]


class GatewayView(TypedDict):
    enabled: bool
    baseDomain: Optional[str]
    customDomains: bool
    routes: List[GatewayRoute]
    available: List[int]


class _InvitationRequired(TypedDict):
    id: str
    email: str
    roleKey: str
    expiresAt: str
    role: Literal["owner", "admin", "member"]
    roleName: str
    createdAt: str


class Invitation(_InvitationRequired, total=False):
    customRoleId: Optional[str]
    customRoleName: Optional[str]
    invitedByName: Optional[str]
    invitedByEmail: Optional[str]
    expired: bool
    mailSent: bool


class _MetricSampleRequired(TypedDict):
    at: str
    cpuUtilPct: Optional[float]
    ramUsedMb: Optional[float]
    ramTotalMb: Optional[float]
    gpuUtilPct: Optional[float]
    gpuMemUsedMb: Optional[float]
    gpuMemTotalMb: Optional[float]
    gpuTempC: Optional[float]
    diskUsedPct: Optional[float]
    diskTotalGb: Optional[float]


class MetricSample(_MetricSampleRequired, total=False):
    pass


class TransferSchedule(TypedDict):
    id: str
    connectionId: str
    instanceId: str
    instancePath: str
    cloudPath: str
    enabled: bool
    frequency: Literal["hourly", "daily", "weekly"]
    weekday: Optional[int]
    hourUtc: Optional[int]
    endsAt: Optional[str]
    nextRunAt: Optional[str]
    lastRunAt: Optional[str]
    createdAt: str


StatementMonth = TypedDict(
    "StatementMonth",
    {
        "month": "str",
        "from": "str",
        "to": "str",
        "current": "bool",
    },
)


# Functional form because ``from`` is a keyword, and the functional form cannot split required from optional keys, so every
# key stays optional here (the schema requires ``month`` and ``totalMicros``).
Statement = TypedDict(
    "Statement",
    {
        "month": "str",
        "from": "str",
        "to": "str",
        "current": "bool",
        "computeMicros": "str",
        "computeUsd": "str",
        "storageMicros": "str",
        "storageUsd": "str",
        "transferMicros": "str",
        "transferUsd": "str",
        "transferTenths": "Optional[int]",
        "volumeMicros": "str",
        "volumeUsd": "str",
        "totalMicros": "str",
        "totalUsd": "str",
        "adjustments": "List[Dict[str, Any]]",
        "openingBalanceMicros": "Optional[str]",
        "openingBalanceUsd": "Optional[str]",
        "closingBalanceMicros": "Optional[str]",
        "closingBalanceUsd": "Optional[str]",
        "credits": "List[Dict[str, Any]]",
        "servers": "List[UsageRow]",
        "volumes": "List[Dict[str, Any]]",
        "days": "List[UsageRow]",
    },
    total=False,
)


class _ApiKeyRequired(TypedDict):
    id: str
    name: str
    prefix: str
    scope: Literal["read", "servers", "full"]
    expiresAt: Optional[str]
    allowedCidrs: List[str]
    permissions: Optional[List[str]]
    endpointId: Optional[str]
    lastUsedAt: Optional[str]
    lastUsedNetwork: Optional[str]
    callCount: int
    createdAt: str


class ApiKey(_ApiKeyRequired, total=False):
    monthlyLimitMicros: Optional[str]
    monthlyLimitUsd: Optional[str]
    monthToDateMicros: str
    monthToDateUsd: str


class _ApiKeyCreatedRequired(TypedDict):
    id: str
    name: str
    prefix: str
    scope: Literal["read", "servers", "full"]
    key: str
    expiresAt: Optional[str]
    allowedCidrs: List[str]
    permissions: Optional[List[str]]
    endpointId: Optional[str]
    createdAt: str


class ApiKeyCreated(_ApiKeyCreatedRequired, total=False):
    monthlyLimitMicros: Optional[str]
    monthlyLimitUsd: Optional[str]


class _BudgetRequired(TypedDict):
    hardStop: bool
    level: Literal["none", "ok", "warn", "critical", "reached"]
    month: str
    percent: int
    monthlyBudgetMicros: Optional[str]
    monthlyBudgetUsd: Optional[str]
    alertThresholds: List[int]
    lowBalanceThresholdMicros: Optional[str]
    lowBalanceThresholdUsd: Optional[str]
    spentMicros: str
    spentUsd: str


class Budget(_BudgetRequired, total=False):
    members: Optional[List[Dict[str, Any]]]


class BillingDetails(TypedDict):
    billingName: str
    line1: str
    line2: str
    city: str
    state: str
    postalCode: str
    country: str
    taxId: str
    taxIdType: Optional[str]


class _NotificationCategoryRequired(TypedDict):
    id: str
    forcedMail: bool
    email: Optional[Dict[str, Any]]
    inApp: Optional[Dict[str, Any]]
    webhook: Optional[Dict[str, Any]]
    webhookEvents: List[str]


class NotificationCategory(_NotificationCategoryRequired, total=False):
    pass


class _ActivityEntryRequired(TypedDict):
    id: str
    at: str
    category: Literal["signIn", "team", "keys", "servers", "billing", "settings"]
    action: str
    actor: Dict[str, Any]
    ip: Optional[str]
    params: Dict[str, Any]


class ActivityEntry(_ActivityEntryRequired, total=False):
    pass


class _AutomationRulesRequired(TypedDict):
    maxRuntimeHours: Optional[float]
    idle: Optional[Dict[str, Any]]
    destroyAt: Optional[str]
    stopAt: Optional[str]
    spendCapCents: Optional[int]
    schedule: Optional[Dict[str, Any]]
    lastFired: Optional[Dict[str, Any]]
    spendCapMicros: Optional[str]
    spendCapUsd: Optional[str]


class AutomationRules(_AutomationRulesRequired, total=False):
    pass


class PlanHistoryDay(TypedDict):
    day: str
    priceMicros: str
    priceUsd: str
    interruptibleMicros: Optional[str]
    interruptibleUsd: Optional[str]
    availability: Literal["available", "limited", "unavailable"]


class _PlanHistoryRequired(TypedDict):
    planId: str
    days: List[Optional[PlanHistoryDay]]
    observedDays: int
    minMicros: Optional[str]
    minUsd: Optional[str]
    maxMicros: Optional[str]
    maxUsd: Optional[str]
    interruptibleMinMicros: Optional[str]
    interruptibleMinUsd: Optional[str]
    interruptibleMaxMicros: Optional[str]
    interruptibleMaxUsd: Optional[str]


class PlanHistory(_PlanHistoryRequired, total=False):
    pass


class Alert(TypedDict):
    id: str
    kind: Literal[
        "gpu_idle", "disk_full", "gpu_memory", "server_stopped", "spend_today"
    ]
    serverId: Optional[str]
    scope: Literal["server", "organization"]
    thresholdPercent: Optional[int]
    minutes: Optional[int]
    amountMicros: Optional[str]
    amountUsd: Optional[str]
    enabled: bool
    state: Literal["ok", "triggered"]
    triggeredServerIds: List[str]
    lastTriggeredAt: Optional[str]
    createdAt: str


class Ticket(TypedDict):
    id: str
    subject: str
    category: str
    status: Literal["open", "pending", "closed"]
    priority: str
    openedBy: Optional[str]
    createdAt: str
    updatedAt: str


class PlanFilterPreset(TypedDict):
    id: str
    name: str
    filters: Dict[str, Any]
    createdAt: str


class WebhookMoney(TypedDict):
    micros: str
    usd: str


class WebhookServer(TypedDict):
    id: str
    deploymentId: Optional[str]
    planId: Optional[str]
    templateId: Optional[str]
    label: str
    tags: List[str]
    status: str
    statusMessage: Optional[str]
    statusReason: Optional[str]
    suspendedReason: Optional[str]
    gpuModel: str
    gpuCount: int
    vramGb: int
    vcpus: int
    ramGb: int
    diskGb: int
    region: Optional[str]
    regionCode: Optional[str]
    continent: Optional[
        Literal[
            "africa",
            "antarctica",
            "asia",
            "europe",
            "north_america",
            "oceania",
            "south_america",
        ]
    ]
    launchMode: str
    hourlyPrice: WebhookMoney
    storageHourlyPrice: WebhookMoney
    startedAt: Optional[str]
    stoppedAt: Optional[str]
    destroyedAt: Optional[str]
    createdAt: str


class WebhookRequest(TypedDict):
    id: str
    planId: Optional[str]
    templateId: Optional[str]
    label: str
    tags: List[str]
    diskGb: int
    status: str
    reason: Optional[str]
    hourlyPrice: WebhookMoney
    storageHourlyPrice: WebhookMoney
    serverId: Optional[str]
    decidedAt: Optional[str]
    createdAt: str


class WebhookEndpoint(TypedDict):
    id: str
    name: str
    status: str
    minWorkers: int
    maxWorkers: int
    desiredWorkers: int
    pausedReason: Optional[str]


class SpendLimit(TypedDict):
    """One limit with what is used and what is left. ``limitUsd`` / ``leftUsd`` (and their ``...Micros`` twins) and
    ``reached`` are None when there is no limit."""

    known: Literal[True]
    limitUsd: Optional[float]
    limitMicros: Optional[str]
    usedUsd: float
    usedMicros: str
    leftUsd: Optional[float]
    leftMicros: Optional[str]
    reached: Optional[bool]


class SpendUnknown(TypedDict):
    """A part the key may not read: unknown, never shown as "no limit"."""

    known: Literal[False]
    reason: str


class SpendBudget(SpendLimit):
    month: Optional[str]
    level: Optional[str]
    percent: Optional[int]
    stopsServersAtBudget: bool


class SpendStatusKey(TypedDict):
    id: Optional[str]
    name: Optional[str]
    prefix: Optional[str]
    scope: Optional[str]
    permissions: List[str]
    expiresAt: Optional[str]
    monthlyLimit: Union[SpendLimit, SpendUnknown]


class SpendStatusMember(TypedDict):
    monthlyLimit: Union[SpendLimit, SpendUnknown]


class SpendStatusOrganization(TypedDict):
    balanceUsd: Optional[float]
    balanceMicros: Optional[str]
    monthToDateUsd: Optional[float]
    monthToDateMicros: Optional[str]
    runwayHours: Optional[float]
    monthlyBudget: Union[SpendBudget, SpendUnknown]


class SpendStatus(TypedDict):
    """``Client.get_spend_status()``: the same shape as the MCP tool ``get_spend_status``."""

    key: SpendStatusKey
    member: SpendStatusMember
    organization: SpendStatusOrganization
    note: str
