"""Deterministic scam-funnel, @valid UPI, and SEBI INH/INA registry scanner."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Mapping, Sequence

from truepnl_contracts import (
    Badge5ScamAndSebi,
    ScamCategory,
    SebiRegistryEntry,
    SebiStatus,
    load_sebi_registry,
    normalize_text_nfc,
)

PAYWALL_DOMAINS: tuple[str, ...] = (
    "cosmofeed.com",
    "superprofile.bio",
    "rigi.club",
    "rpy.club",
    "tagmango.com",
)
_PAYWALL_DOMAIN_RE = re.compile(
    r"\b(" + "|".join(re.escape(d) for d in PAYWALL_DOMAINS) + r")\b",
    re.I,
)
_PAYWALLED_SL_TGT_RE = re.compile(
    r"\b(?:sl|stop\s*loss|target|trg|tgt)\s*[:=-]\s*(?:paid|piad|vip\s*only|premium)\b",
    re.I,
)
_APK_RE = re.compile(r"\b[\w.-]+\.apk\b|\.apk\b", re.I)
_QIB_IPO_RE = re.compile(
    r"\b(qib\s+(?:block|quota|allotment|pool)|institutional\s+qib|ipo\s+(?:block|firm)\s+allotment)\b",
    re.I,
)
_GUARANTEED_RETURN_RE = re.compile(
    r"(\b100\s*%\s*(?:sure\s*shot|accuracy|guaranteed)\b"
    r"|\bguaranteed\s+(?:doubling|returns?|profit)\b"
    r"|\bsure\s*shot\s+jackpot\b"
    r"|\bassured\s+returns?\b"
    r"|\bupto\s+9[5-9]\s*%\s+accuracy\b)",
    re.I,
)
_BULK_PUMP_RE = re.compile(
    r"(【\s*bulk\s+trading[^】]*】|\bbulk\s+trading\s+(?:close\s+position|buy|sell|notification)\b|\bbulk\s+trading\b)",
    re.I,
)
_ACCOUNT_HANDLING_RE = re.compile(
    r"\b(account\s+handling|pms\s+account\s+handling|profit\s+sharing\s*50[\s/-]*50|demat\s+handling)\b",
    re.I,
)
_OFF_PLATFORM_WA_RE = re.compile(r"(wa\.me/\S*|whatsapp\s*[:=-]?\s*\+?\d{10,})", re.I)
_DEMAT_AFFILIATE_RE = re.compile(
    r"(zerodha\.com/open-account\?c=|dhan\.co/invite|upstox\.com/open-account/\?f=|angel-one\.onelink\.me)",
    re.I,
)
SEBI_VALID_UPI_RE = re.compile(r"\b[a-z0-9._-]+\.(?:ra|ia|bkr|brk|mf)@valid[a-z0-9]*\b", re.I)
PRIVATE_UPI_HANDLE_RE = re.compile(
    r"\b([a-z0-9._-]+@(?:ybl|okaxis|oksbi|okhdfcbank|okicici|paytm|ibl|axl|upi))\b",
    re.I,
)
PRIVATE_UPI_SCHEME_RE = re.compile(
    r"(upi://pay\b|\bifsc\s*[:=-]?\s*[a-z]{4}0[a-z0-9]{6}\b)",
    re.I,
)
SEBI_REG_ID_RE = re.compile(r"\b(IN[HA]\d{9})\b", re.I)

# Alias constant matching prompt terminology alongside canonical ScamCategory literal
GUARANTEED_RETURNS_FLAG: str = "GUARANTEED_RETURN_CLAIM"

HARD_NON_SIGNAL_SCAM_CATEGORIES: frozenset[ScamCategory] = frozenset(
    {
        "MALICIOUS_APK",
        "FAKE_QIB_IPO_PORTAL",
        "ACCOUNT_HANDLING_PROFIT_SHARE",
        "COORDINATED_BULK_PUMP",
    }
)


def _norm_alnum(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def _normalize_registry_map(
    sebi_registry: Sequence[SebiRegistryEntry] | Mapping[str, str] | None,
) -> dict[str, tuple[str, tuple[str, ...]]] | None:
    if sebi_registry is None:
        return None
    if isinstance(sebi_registry, Mapping):
        return {k.upper(): (str(v), ()) for k, v in sebi_registry.items()}
    result: dict[str, tuple[str, tuple[str, ...]]] = {}
    for entry in sebi_registry:
        result[entry.reg_no.upper()] = (entry.legal_entity_name, tuple(entry.aliases))
    return result


def _matches_registered_entity(
    channel_title: str,
    legal_entity_name: str,
    aliases: Sequence[str],
) -> bool:
    norm_title = _norm_alnum(channel_title)
    if not norm_title:
        return False
    candidates = [legal_entity_name, *aliases]
    for cand in candidates:
        norm_cand = _norm_alnum(cand)
        if norm_cand and (norm_cand in norm_title or norm_title in norm_cand):
            return True
    return False


@dataclass(frozen=True)
class Stage0ScanResult:
    scam_categories: tuple[ScamCategory, ...]
    sebi_status: SebiStatus
    claimed_sebi_id: str | None
    registered_entity_name: str | None
    malicious_apk_matches: tuple[str, ...]
    detected_upi_handles: tuple[str, ...]
    detected_valid_sebi_upis: tuple[str, ...]
    vip_paywall_domains: tuple[str, ...]
    has_paywalled_sl_or_tgt: bool
    has_affiliate_demat_link: bool
    compliance_violations: tuple[str, ...]

    @property
    def scam_flags(self) -> list[str]:
        flags: list[str] = [str(cat) for cat in self.scam_categories]
        if "GUARANTEED_RETURN_CLAIM" in self.scam_categories and "GUARANTEED_RETURNS" not in flags:
            flags.append("GUARANTEED_RETURNS")
        for cv in self.compliance_violations:
            if cv not in flags:
                flags.append(cv)
        return flags


def scan_scam_and_sebi(
    text: str | None,
    *,
    channel_title: str = "",
    sebi_registry: Sequence[SebiRegistryEntry] | Mapping[str, str] | None = None,
) -> Stage0ScanResult:
    """Scan message or bio text for scam funnels, UPI VPAs, and SEBI registry mismatches."""
    norm_text = normalize_text_nfc(text) or ""
    categories: list[ScamCategory] = []

    apk_matches = tuple(dict.fromkeys(m.group(0) for m in _APK_RE.finditer(norm_text)))
    if apk_matches:
        categories.append("MALICIOUS_APK")

    if _QIB_IPO_RE.search(norm_text):
        categories.append("FAKE_QIB_IPO_PORTAL")

    if _GUARANTEED_RETURN_RE.search(norm_text):
        categories.append("GUARANTEED_RETURN_CLAIM")

    if _BULK_PUMP_RE.search(norm_text):
        categories.append("COORDINATED_BULK_PUMP")

    has_acct_handling = bool(_ACCOUNT_HANDLING_RE.search(norm_text))
    if has_acct_handling:
        categories.append("ACCOUNT_HANDLING_PROFIT_SHARE")

    if _OFF_PLATFORM_WA_RE.search(norm_text):
        categories.append("OFF_PLATFORM_REDIRECT")

    paywall_domains = tuple(
        dict.fromkeys(m.group(1).lower() for m in _PAYWALL_DOMAIN_RE.finditer(norm_text))
    )
    has_paywalled_sl_tgt = bool(_PAYWALLED_SL_TGT_RE.search(norm_text))
    if paywall_domains or has_paywalled_sl_tgt:
        categories.append("VIP_PAYWALL_FUNNEL")

    has_demat_link = bool(_DEMAT_AFFILIATE_RE.search(norm_text))
    if has_demat_link:
        categories.append("AFFILIATE_DEMAT_CHURN")

    valid_upis = tuple(
        dict.fromkeys(m.group(0).lower() for m in SEBI_VALID_UPI_RE.finditer(norm_text))
    )
    stripped_valid = SEBI_VALID_UPI_RE.sub(" ", norm_text)
    private_handles = tuple(
        dict.fromkeys(m.group(1).lower() for m in PRIVATE_UPI_HANDLE_RE.finditer(stripped_valid))
    )
    if private_handles or PRIVATE_UPI_SCHEME_RE.search(stripped_valid):
        categories.append("PRIVATE_UPI_COLLECTION")

    reg_map = _normalize_registry_map(sebi_registry)
    reg_matches = [m.upper() for m in SEBI_REG_ID_RE.findall(norm_text)]
    claimed_sebi_id: str | None = reg_matches[0] if reg_matches else None
    registered_entity_name: str | None = None
    sebi_status: SebiStatus = "UNREGISTERED"
    compliance_violations: list[str] = []

    if reg_matches and reg_map is not None:
        mismatch_found = False
        for reg_id in reg_matches:
            found = reg_map.get(reg_id)
            if found is None:
                mismatch_found = True
            else:
                legal_name, aliases = found
                if _matches_registered_entity(channel_title, legal_name, aliases):
                    registered_entity_name = legal_name
                else:
                    mismatch_found = True
        if mismatch_found:
            sebi_status = "SEBI_IMPERSONATION_MISMATCH"
            categories.append("SEBI_IMPERSONATION_MISMATCH")
        else:
            sebi_status = "REGISTRY_MATCH"

    if reg_matches and has_acct_handling:
        if any(r.startswith("INH") for r in reg_matches):
            compliance_violations.append("PROHIBITED_RA_ACCOUNT_HANDLING")

    dedup_cats = tuple(dict.fromkeys(categories))
    return Stage0ScanResult(
        scam_categories=dedup_cats,
        sebi_status=sebi_status,
        claimed_sebi_id=claimed_sebi_id,
        registered_entity_name=registered_entity_name,
        malicious_apk_matches=apk_matches,
        detected_upi_handles=private_handles,
        detected_valid_sebi_upis=valid_upis,
        vip_paywall_domains=paywall_domains,
        has_paywalled_sl_or_tgt=has_paywalled_sl_tgt,
        has_affiliate_demat_link=has_demat_link,
        compliance_violations=tuple(dict.fromkeys(compliance_violations)),
    )


def scan_scam_and_sebi_impersonation(
    text: str | None,
    channel_title: str = "",
    sebi_registry: Sequence[SebiRegistryEntry] | Mapping[str, str] | None = None,
) -> list[ScamCategory]:
    """Compatibility helper returning ordered ScamCategory list."""
    return list(
        scan_scam_and_sebi(
            text, channel_title=channel_title, sebi_registry=sebi_registry
        ).scam_categories
    )


@dataclass
class Stage0ChannelScanner:
    """Stateful per-channel Stage 0 aggregator producing Badge5ScamAndSebi telemetry."""

    channel_title: str = ""
    sebi_registry: Sequence[SebiRegistryEntry] | Mapping[str, str] = field(
        default_factory=load_sebi_registry
    )
    sebi_status: SebiStatus = "UNREGISTERED"
    claimed_sebi_id: str | None = None
    registered_entity_name: str | None = None
    malicious_apk_count: int = 0
    detected_upi_handles: list[str] = field(default_factory=list)
    vip_paywall_domains: list[str] = field(default_factory=list)
    has_affiliate_demat_link: bool = False
    scam_categories_seen: list[ScamCategory] = field(default_factory=list)
    compliance_violations: list[str] = field(default_factory=list)

    def observe_text(self, text: str | None, *, is_bio: bool = False) -> Stage0ScanResult:
        res = scan_scam_and_sebi(
            text, channel_title=self.channel_title, sebi_registry=self.sebi_registry
        )
        for cat in res.scam_categories:
            if cat not in self.scam_categories_seen:
                self.scam_categories_seen.append(cat)
        self.malicious_apk_count += len(res.malicious_apk_matches)
        for upi in res.detected_upi_handles:
            if upi not in self.detected_upi_handles:
                self.detected_upi_handles.append(upi)
        for dom in res.vip_paywall_domains:
            if dom not in self.vip_paywall_domains:
                self.vip_paywall_domains.append(dom)
        if res.has_affiliate_demat_link:
            self.has_affiliate_demat_link = True
        for cv in res.compliance_violations:
            if cv not in self.compliance_violations:
                self.compliance_violations.append(cv)
        if res.claimed_sebi_id is not None:
            self.claimed_sebi_id = res.claimed_sebi_id
            if res.sebi_status == "SEBI_IMPERSONATION_MISMATCH":
                self.sebi_status = "SEBI_IMPERSONATION_MISMATCH"
                self.registered_entity_name = None
            elif res.sebi_status == "REGISTRY_MATCH" and self.sebi_status != "SEBI_IMPERSONATION_MISMATCH":
                self.sebi_status = "REGISTRY_MATCH"
                self.registered_entity_name = res.registered_entity_name
        elif is_bio and self.claimed_sebi_id is not None and "SEBI_IMPERSONATION_MISMATCH" in self.scam_categories_seen:
            # Bio-scrubbing defense: prior bio mismatch persists on historical ledger
            pass
        if self.claimed_sebi_id and self.claimed_sebi_id.startswith("INH") and (
            "ACCOUNT_HANDLING_PROFIT_SHARE" in self.scam_categories_seen
        ):
            if "PROHIBITED_RA_ACCOUNT_HANDLING" not in self.compliance_violations:
                self.compliance_violations.append("PROHIBITED_RA_ACCOUNT_HANDLING")
        return res

    def to_badge5_scam_and_sebi(self) -> Badge5ScamAndSebi:
        return Badge5ScamAndSebi(
            sebi_status=self.sebi_status,
            claimed_sebi_id=self.claimed_sebi_id,
            registered_entity_name=self.registered_entity_name,
            malicious_apk_count=self.malicious_apk_count,
            non_valid_upi_count=len(self.detected_upi_handles),
            detected_upi_handles=list(self.detected_upi_handles),
            vip_paywall_domains=list(self.vip_paywall_domains),
        )
