from __future__ import annotations
import json
import logging
import os
import sys
from pathlib import Path
from typing import Literal, List, Optional, Dict, Any, Tuple
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from . import __version__

logger = logging.getLogger(__name__)


MAC_DESKTOP = sys.platform == "darwin" and os.environ.get("UQT_MAC_DESKTOP") == "1"


def _resolve_runtime_paths() -> Tuple[Path, Path, Path, Path, Optional[Path]]:
    """
    Resolve (root_dir, bundle_dir, config_dir, data_dir, frontend_dist_dir) cleanly
    across source execution, PyInstaller frozen execution inside the repo's dist/,
    and portable standalone deployment on another machine.
    """
    is_frozen = getattr(sys, "frozen", False)
    if is_frozen:
        exe_dir = Path(sys.executable).resolve().parent
        bundle_dir = Path(getattr(sys, "_MEIPASS", exe_dir)).resolve()
    else:
        exe_dir = Path(__file__).resolve().parent.parent.parent
        bundle_dir = exe_dir

    override_root = os.environ.get("APP_ROOT_DIR", "").strip()
    if override_root:
        root_dir = Path(override_root).resolve()
    elif is_frozen:
        has_local_state = (
            (exe_dir / ".env").exists()
            or (exe_dir / "data" / "options_skew.db").exists()
        )
        repo_candidate = exe_dir.parent.parent
        in_source_repo = (repo_candidate / "backend" / "app" / "main.py").exists()
        if has_local_state or not in_source_repo:
            root_dir = exe_dir
        else:
            root_dir = repo_candidate
    else:
        root_dir = exe_dir

    if MAC_DESKTOP or (root_dir / "config").is_dir():
        config_dir = root_dir / "config"
    elif (exe_dir / "config").is_dir():
        config_dir = exe_dir / "config"
    else:
        config_dir = bundle_dir / "config"

    data_dir = root_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    frontend_dist_dir: Optional[Path] = None
    override_frontend = os.environ.get("FRONTEND_DIST_DIR", "").strip()
    candidates: List[Path] = []
    if override_frontend:
        candidates.append(Path(override_frontend).resolve())
    if MAC_DESKTOP:
        candidates.append(bundle_dir / "frontend_dist" if is_frozen else bundle_dir / "frontend" / "out")
    else:
        candidates.extend([
            bundle_dir / "frontend_dist",
            exe_dir / "frontend_dist",
            root_dir / "frontend" / "out",
        ])
    for cand in candidates:
        if (cand / "index.html").is_file():
            frontend_dist_dir = cand
            break

    return root_dir, bundle_dir, config_dir, data_dir, frontend_dist_dir


ROOT_DIR, BUNDLE_DIR, CONFIG_DIR, DATA_DIR, FRONTEND_DIST_DIR = _resolve_runtime_paths()


CACHE_DIR = Path(os.environ["UQT_CACHE_DIR"]) if MAC_DESKTOP else DATA_DIR


def default_config(name: str) -> Path:
    return (BUNDLE_DIR / "config" if MAC_DESKTOP else CONFIG_DIR) / name


VALUATION_METHOD_VERSION = "filings-v2.1"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env") if MAC_DESKTOP else (str(ROOT_DIR / ".env"), str(ROOT_DIR / "backend" / ".env")),
        env_file_encoding="utf-8",
        hide_input_in_errors=True,
        extra="ignore"
    )

    # Provider
    THETADATA_API_KEY: Optional[str] = Field(default=None)
    THETADATA_EMAIL: Optional[str] = Field(default=None)
    THETADATA_PASSWORD: Optional[str] = Field(default=None)
    DATA_PROVIDER: str = Field(default="thetadata")
    THETADATA_PLAN: str = Field(default="free")

    # DTE parameters (30D target)
    CONSTANT_MATURITY_ENABLED: bool = False
    CONSTANT_MATURITY_TARGET_DTE: Optional[int] = Field(default=None, gt=0)
    TARGET_DTE: int = Field(default=30)
    MIN_DTE: int = Field(default=21)
    MAX_DTE: int = Field(default=45)

    # Term structure DTE parameters (90D target for IV30 vs IV90 slope)
    ENABLE_TERM_STRUCTURE: bool = Field(default=True)
    TERM_TARGET_DTE: int = Field(default=90)
    TERM_MIN_DTE: int = Field(default=60)
    TERM_MAX_DTE: int = Field(default=120)

    TERM_BUCKET_7D: Tuple[int, int, int] = (7, 4, 15)
    TERM_BUCKET_60D: Tuple[int, int, int] = (60, 48, 75)
    TERM_BUCKET_180D: Tuple[int, int, int] = (180, 130, 230)
    TERM_MAX_CANDIDATES: int = Field(default=2, ge=1)

    # Data quality and EOD repair
    CARRY_RATE_TOLERANCE: float = Field(default=0.000001, gt=0)
    AMERICAN_BIAS_CRR_STEPS: int = Field(default=512, ge=1)
    FORWARD_MAX_PAIRS: int = Field(default=5, ge=1)
    FORWARD_MAX_MONEYNESS: float = Field(default=0.15, ge=0)
    FORWARD_CARRY_WARNING: float = Field(default=0.35, gt=0)
    FORWARD_CARRY_FALLBACK: float = Field(default=0.50, gt=0)
    QUOTE_REPRICE_TOLERANCE_USD: float = Field(default=0.01, gt=0)
    COVERAGE_RECENT_SESSIONS: int = Field(default=30, ge=1, le=252)
    COVERAGE_MIN_SMILE_STRIKES: int = Field(default=3, ge=3, le=11)
    EOD_REPAIR_WINDOW_DAYS: int = Field(default=14, ge=1, le=31)
    PORTFOLIO_STRICT: bool = False
    TAIL_MIN_STRIKES: int = Field(5, ge=5)
    TAIL_MIN_IV: float = Field(.01, gt=0)
    TAIL_MAX_IV: float = Field(5., gt=0)
    TAIL_LOG_WING_EXTENSION: float = Field(.08, gt=0)
    TAIL_MASS_TOLERANCE: float = Field(1e-8, ge=0, lt=1)
    SURFACE_MIN_STRIKES: int = Field(3, ge=2)
    SURFACE_REPRICE_TOLERANCE: float = Field(0.00001, gt=0)
    SURFACE_SLOPE_TOLERANCE: float = Field(0.000001, ge=0)
    PORTFOLIO_LOOKBACK_DAYS: int = Field(default=120, ge=1)
    PORTFOLIO_MIN_RETURNS: int = Field(default=11, ge=2)
    PORTFOLIO_CDS_STRESS_BPS: float = Field(default=150.0, gt=0)

    # Delta selection
    TARGET_PUT_DELTA: float = Field(default=-0.25)
    TARGET_CALL_DELTA: float = Field(default=0.25)
    TARGET_PUT_WING_DELTA: float = Field(default=-0.10, gt=-1, lt=0)
    TARGET_CALL_WING_DELTA: float = Field(default=0.10, gt=0, lt=1)
    MAX_DELTA_DISTANCE: float = Field(default=0.08)
    MAX_DELTA_BRACKET_WIDTH: float = Field(default=0.25)

    # Rate limits
    THETADATA_REQUESTS_PER_MINUTE: int = Field(default=25)
    MAX_CONCURRENT_REQUESTS: int = Field(default=2)

    # Quote filters
    MIN_OPTION_MID: float = Field(default=0.10)
    MAX_RELATIVE_SPREAD: float = Field(default=0.50)

    # IV bounds
    IV_MIN: float = Field(default=0.0001)
    IV_MAX: float = Field(default=10.0)

    # Rate settings
    THETADATA_SOFR_UNIT: Literal["percent", "decimal"] = "percent"
    RISK_FREE_RATE_MIN: float = -0.01
    RISK_FREE_RATE_MAX: float = 0.25
    CDS_SNAC_MIN: float = 0.0025
    CDS_SNAC_MAX: float = 0.10
    RISK_FREE_RATE_SOURCE: str = Field(default="treasury")  # "treasury" | "sofr" | "fallback"
    TREASURY_TENOR: str = Field(default="1M")  # "1M" (matches 30 DTE) | "3M"
    TREASURY_CACHE_TTL_HOURS: int = Field(default=12)
    RATE_FALLBACK_ENABLED: bool = Field(default=False)
    RATE_FALLBACK_VALUE: float = Field(default=0.038)

    # Scoring
    SKEW_SCORE_METHOD: Literal["52w_rank", "cross_sectional_percentile"] = Field(default="52w_rank")  # "52w_rank" | "cross_sectional_percentile"
    SCORE_LOW_MAX: float = Field(default=25.0)
    SCORE_HIGH_MIN: float = Field(default=80.0)
    MIN_HISTORY_FOR_ROLLING_52W: int = Field(default=60, ge=1)
    SKEW_HISTORY_LIMIT_VOL: float = Field(default=60.0, gt=0)
    SKEW_BASELINE_PADDING_VOL: float = Field(default=0.5, ge=0)
    IV_HISTORY_MIN: float = Field(default=0.01, gt=0)
    IV_HISTORY_MAX: float = Field(default=5.0, gt=0)
    IV_BASELINE_PADDING: float = Field(default=0.05, ge=0, lt=1)

    # IV Rank Thresholds (High Vol >= 60, Neutral 30-60, Low Vol < 30)
    IV_RANK_LOW_MAX: float = Field(default=30.0)
    IV_RANK_HIGH_MIN: float = Field(default=60.0)

    # Extreme Anomaly Alert Thresholds
    ALERT_SKEW_HIGH: float = Field(default=90.0)
    ALERT_SKEW_LOW: float = Field(default=10.0)
    ALERT_IV_HIGH: float = Field(default=80.0)
    ALERT_CDS_WIDENING_BPS: float = Field(default=15.0)
    ALERT_LIQUIDITY_STRESS: float = Field(default=60.0)
    ALERT_SOFR_IORB_BPS: float = Field(default=8.0)
    ALERT_SRF_BILLIONS: float = Field(default=1.0)

    # Optional Grounded LLM Quant Brief (strictly optional; secret key never returned in API)
    LLM_API_KEY: Optional[str] = Field(default=None)
    LLM_BASE_URL: str = Field(default="https://api.openai.com/v1")
    LLM_MODEL: str = Field(default="gpt-4o-mini")

    # Security / CORS
    CORS_ALLOW_ORIGINS: str = Field(
        default="http://localhost:3000,http://127.0.0.1:3000,http://localhost:3001,http://127.0.0.1:3001"
    )

    # Check local data when the terminal opens, independently of the daily scheduler.
    AUTO_SYNC_ON_OPEN: bool = Field(default=False)
    AUTO_SYNC_RETRY_MINUTES: int = Field(default=10, ge=1)
    AUTO_SYNC_CDS_LOOKBACK_DAYS: int = Field(default=14, ge=7, le=730)
    AUTO_SYNC_EARNINGS_TTL_HOURS: int = Field(default=24, ge=1)

    # Automated Daily EOD Scheduler (US Eastern Time)
    AUTO_SYNC_ENABLED: bool = Field(default=False)
    AUTO_SYNC_HOUR_ET: int = Field(default=9)
    AUTO_SYNC_MINUTE_ET: int = Field(default=30)

    # Post-Sync Notifications (Webhook + native desktop notifications)
    NOTIFICATION_WEBHOOK_URL: Optional[str] = Field(default=None)
    NOTIFICATION_WEBHOOK_FORMAT: str = Field(default="auto")  # auto | discord | slack | feishu | dingtalk | generic
    NOTIFICATION_DESKTOP_ENABLED: bool = Field(default=False)
    NOTIFICATION_ON_AUTO_SYNC: bool = Field(default=True)

    # Database
    DATABASE_URL: str = Field(default=f"sqlite:///{(DATA_DIR / 'options_skew.db').as_posix()}")

    # CDS / DTCC SBSDR settings
    CDS_DEFAULT_LOOKBACK_DAYS: int = Field(default=365)
    CDS_RECOVERY_RATE: float = Field(default=0.40)
    CDS_TARGET_TENOR_MIN_YEARS: float = Field(default=3.75)
    CDS_TARGET_TENOR_MAX_YEARS: float = Field(default=5.75)
    CDS_FALLBACK_RISK_FREE_RATE: float = Field(default=0.041)
    CDS_CACHE_DIR: str = Field(default=str(CACHE_DIR / "dtcc_cache"))
    CDS_FETCH_MAX_WORKERS: int = Field(default=8)
    BREADTH_WINDOW_DAYS: int = Field(365, ge=1)
    BREADTH_MIN_HISTORY: int = Field(60, ge=2)
    BREADTH_MIN_COVERAGE: float = Field(.5, gt=0, le=1)
    BREADTH_SKEW_HIGH: float = Field(80, ge=0, le=100)
    BREADTH_SKEW_LOW: float = Field(25, ge=0, le=100)
    BREADTH_IV_HIGH: float = Field(80, ge=0, le=100)
    BREADTH_IV_LOW: float = Field(20, ge=0, le=100)
    BREADTH_Z_HIGH: float = Field(2, gt=0)
    OPTIONS_MAX_SESSIONS: int = Field(2, ge=1)
    CREDIT_MAX_SESSIONS: int = Field(5, ge=0)
    LIQUIDITY_MAX_SESSIONS: int = Field(5, ge=0)
    PILLAR_CREDIT_MIN_COVERAGE: float = Field(.25, gt=0, le=1)
    PILLAR_LIQUIDITY_MIN_COVERAGE: float = Field(.6, gt=0, le=1)
    PILLAR_HIGH_COVERAGE: float = Field(.8, gt=0, le=1)
    PILLAR_LIQUIDITY_HIGH: float = Field(50, ge=0, le=100)
    PILLAR_SKEW_HIGH: float = Field(30, ge=0, le=100)
    PILLAR_IV_HIGH: float = Field(35, ge=0, le=100)
    PILLAR_CDS_HIGH: float = Field(100, gt=0)
    PILLAR_IG_HIGH: float = Field(70, gt=0)

    # Command center. Percentiles and positions use points, coverage uses fractions.
    PILLAR_VALUATION_MIN_COVERAGE: float = Field(.70, gt=0, le=1)
    PILLAR_VALUATION_MIN_WEEKS: int = Field(52, ge=2)
    PILLAR_PE_HIGH: float = Field(90, gt=50, le=100)
    PILLAR_PE_LOW: float = Field(10, ge=0, lt=50)
    PILLAR_CTA_MIN_COVERAGE: float = Field(.75, gt=0, le=1)
    PILLAR_CTA_ABS_HIGH: float = Field(70, gt=0, le=100)
    PILLAR_CFTC_HIGH: float = Field(85, gt=50, le=100)
    PILLAR_CFTC_LOW: float = Field(15, ge=0, lt=50)
    ALERT_PIVOT_DISTANCE_PCT: float = Field(2.5, gt=0)
    ALERT_IV_LOW: float = Field(20, ge=0, lt=50)
    RADAR_TERM_SCALE_VOL: float = Field(5, gt=0)
    ALERT_VRP_ABS_VOL: float = Field(10, gt=0)
    ALERT_DIVERGENCE_Z: float = Field(2, gt=0)
    ALERT_MERTON_ABS_BPS: float = Field(25, gt=0)
    CDS_ANCHOR_MAX_AGE_DAYS: int = Field(default=14, ge=0)
    CDS_STALE_THRESHOLD_DAYS: int = Field(default=7)

    # Macro Market Liquidity Monitor settings (FRED / NY Fed / OFR / Fed Board / MOVE)
    LIQUIDITY_DEFAULT_LOOKBACK_DAYS: int = Field(default=365)
    LIQUIDITY_CACHE_DIR: str = Field(default=str(CACHE_DIR / "liquidity_cache"))
    LIQUIDITY_CACHE_TTL_HOURS: int = Field(default=6)
    LIQUIDITY_HTTP_TIMEOUT_SECONDS: int = Field(default=25)
    LIQUIDITY_STALE_DAILY_DAYS: int = Field(default=7)
    LIQUIDITY_STALE_WEEKLY_DAYS: int = Field(default=14)
    LIQUIDITY_STALE_MONTHLY_DAYS: int = Field(default=45)

    # US Major Index Valuation Monitor settings (NDX / SPX / DJI via SEC EDGAR XBRL + Official ETF Holdings + Yahoo Prices)
    VALUATION_CACHE_DIR: str = Field(default=str(CACHE_DIR / "valuation_cache"))
    VALUATION_SEC_CACHE_TTL_HOURS: int = Field(default=168)  # 7 days (10-Q/10-K filings are quarterly)
    VALUATION_PRICE_CACHE_TTL_HOURS: int = Field(default=12)
    VALUATION_HOLDINGS_CACHE_TTL_HOURS: int = Field(default=24)
    VALUATION_HTTP_TIMEOUT_SECONDS: int = Field(default=25)
    VALUATION_SEC_USER_AGENT: str = Field(default=f"USQuantTerminal/{__version__} (research@example.com)")
    VALUATION_SEC_REQUESTS_PER_SECOND: float = Field(default=8.0)
    VALUATION_FETCH_MAX_WORKERS: int = Field(default=8)
    VALUATION_DEFAULT_YEARS: int = Field(default=5)
    VALUATION_MAX_YEARS: int = Field(default=10)
    VALUATION_STALE_DAYS: int = Field(default=10)
    VALUATION_SHARE_MAX_FACTOR: float = Field(default=12.0, gt=1.0)
    VALUATION_SHARE_CONFIRM_FACTOR: float = Field(default=2.0, gt=1.0)

    # Market Positioning Monitor settings (CFTC Official TFF/Disagg + Live Futures Systematic CTA + Simplify CTA Book)
    POSITIONING_CACHE_DIR: str = Field(default=str(CACHE_DIR / "positioning_cache"))
    POSITIONING_CFTC_CACHE_TTL_HOURS: int = Field(default=6)
    POSITIONING_CTA_CACHE_TTL_MINUTES: int = Field(default=10)
    POSITIONING_SIMPLIFY_CACHE_TTL_HOURS: int = Field(default=6)
    POSITIONING_HTTP_TIMEOUT_SECONDS: int = Field(default=25)
    POSITIONING_DEFAULT_LOOKBACK_DAYS: int = Field(default=730)
    POSITIONING_HISTORY_YEARS: int = Field(default=5)
    POSITIONING_CFTC_STALE_DAYS: int = Field(default=12)
    POSITIONING_CTA_STALE_DAYS: int = Field(default=5)
    POSITIONING_FETCH_MAX_WORKERS: int = Field(default=6)

    # Universe, Ranges & Metadata loaded from config files
    tickers: List[str] = Field(default_factory=list)
    ticker_metadata: Dict[str, Dict[str, str]] = Field(default_factory=dict)
    iv_ranges: Dict[str, Any] = Field(default_factory=dict)
    skew_ranges: Dict[str, Any] = Field(default_factory=dict)
    cds_entities: List[Dict[str, Any]] = Field(default_factory=list)
    liquidity_thresholds: Dict[str, Dict[str, float]] = Field(default_factory=dict)

    @property
    def TICKERS(self) -> List[str]:
        return self.tickers

    @property
    def cors_origins_list(self) -> List[str]:
        raw = [o.strip() for o in self.CORS_ALLOW_ORIGINS.split(",") if o.strip()]
        return raw or ["http://localhost:3000", "http://127.0.0.1:3000"]

    def _set_if_not_env(self, field_name: str, value: Any) -> None:
        """Applies config JSON default only when not explicitly overridden by env / .env."""
        if field_name not in self.model_fields_set:
            setattr(self, field_name, value)

    def load_configs(self) -> None:
        """Load external JSON configuration files (env vars always take precedence over thresholds.json)."""
        if self.DATABASE_URL.startswith("sqlite:///") and self.DATABASE_URL != "sqlite:///:memory:":
            db_path_str = self.DATABASE_URL.replace("sqlite:///", "")
            p = Path(db_path_str)
            if not p.is_absolute():
                p = (ROOT_DIR / p).resolve()
                self.DATABASE_URL = f"sqlite:///{p.as_posix()}"
            p.parent.mkdir(parents=True, exist_ok=True)

        if self.CDS_CACHE_DIR:
            cds_p = Path(self.CDS_CACHE_DIR)
            if not cds_p.is_absolute():
                self.CDS_CACHE_DIR = str((ROOT_DIR / cds_p).resolve())

        if self.LIQUIDITY_CACHE_DIR:
            liq_p = Path(self.LIQUIDITY_CACHE_DIR)
            if not liq_p.is_absolute():
                self.LIQUIDITY_CACHE_DIR = str((ROOT_DIR / liq_p).resolve())

        if self.VALUATION_CACHE_DIR:
            val_p = Path(self.VALUATION_CACHE_DIR)
            if not val_p.is_absolute():
                self.VALUATION_CACHE_DIR = str((ROOT_DIR / val_p).resolve())

        if self.POSITIONING_CACHE_DIR:
            pos_p = Path(self.POSITIONING_CACHE_DIR)
            if not pos_p.is_absolute():
                self.POSITIONING_CACHE_DIR = str((ROOT_DIR / pos_p).resolve())

        tickers_file = CONFIG_DIR / "tickers.local.json"
        if not tickers_file.exists():
            tickers_file = default_config("tickers.json")
        if tickers_file.exists():
            try:
                with open(tickers_file, "r", encoding="utf-8") as f:
                    self.tickers = json.load(f)
            except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as e:
                logger.warning("Failed to parse %s: %s", tickers_file, type(e).__name__)
        if not self.tickers:
            self.tickers = [
                "AAPL", "AMD", "AMZN", "ANET", "APP", "ASML", "ASTS", "AVGO", "BAC", "BRK.B",
                "CLSK", "COIN", "CRCL", "CRM", "DRAM", "GLD", "GOOG", "HYG", "IBIT", "IBM",
                "INTC", "IREN", "ISRG", "KO", "LITE", "LLY", "LMT", "LUNR", "MARA", "META",
                "MRVL", "MSFT", "MSTR", "MU", "NET", "NFLX", "NKE", "NOC", "NOK", "NVDA",
                "ORCL", "PLTR", "QCOM", "QQQ", "RIOT", "RKLB", "SATS", "SKHY", "SMH", "SNDK",
                "SOFI", "SOXX", "SPCX", "SPY", "TSLA", "TSM", "UNH", "V", "VRT", "WFC"
            ]

        metadata_file = CONFIG_DIR / "ticker_metadata.local.json"
        if not metadata_file.exists():
            metadata_file = default_config("ticker_metadata.json")
        if metadata_file.exists():
            try:
                with open(metadata_file, "r", encoding="utf-8") as f:
                    self.ticker_metadata = json.load(f)
                if MAC_DESKTOP and metadata_file.name.endswith(".local.json"):
                    public = json.loads(default_config("ticker_metadata.json").read_text(encoding="utf-8"))
                    self.ticker_metadata = {**public, **self.ticker_metadata}
            except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as e:
                logger.warning("Failed to parse %s: %s", metadata_file, type(e).__name__)

        thresholds_file = default_config("thresholds.json")
        local_file = CONFIG_DIR / "thresholds.local.json"
        if thresholds_file.exists() or local_file.exists():
            try:
                t_data = json.loads(thresholds_file.read_text(encoding="utf-8")) if thresholds_file.exists() else {}
                if local_file.exists():
                    try:
                        overrides = json.loads(local_file.read_text(encoding="utf-8"))
                        for section, values in overrides.items():
                            if isinstance(values, dict):
                                t_data.setdefault(section, {}).update(values)
                    except (ValueError, OSError, AttributeError):
                        if MAC_DESKTOP:
                            raise
                        logger.warning("Local settings unreadable. Using project defaults.")
                # Apply bundled defaults even when the Mac user's override directory is empty.
                if MAC_DESKTOP or local_file.exists():
                    if "score" in t_data:
                        self._set_if_not_env("SCORE_LOW_MAX", float(t_data["score"].get("low_max", self.SCORE_LOW_MAX)))
                        self._set_if_not_env("SCORE_HIGH_MIN", float(t_data["score"].get("high_min", self.SCORE_HIGH_MIN)))
                    if "iv_rank" in t_data:
                        self._set_if_not_env("IV_RANK_LOW_MAX", float(t_data["iv_rank"].get("low_max", self.IV_RANK_LOW_MAX)))
                        self._set_if_not_env("IV_RANK_HIGH_MIN", float(t_data["iv_rank"].get("high_min", self.IV_RANK_HIGH_MIN)))
                    if "dte" in t_data:
                        self._set_if_not_env("TARGET_DTE", int(t_data["dte"].get("target", self.TARGET_DTE)))
                        self._set_if_not_env("MIN_DTE", int(t_data["dte"].get("min", self.MIN_DTE)))
                        self._set_if_not_env("MAX_DTE", int(t_data["dte"].get("max", self.MAX_DTE)))
                    if "term_dte" in t_data:
                        self._set_if_not_env("TERM_TARGET_DTE", int(t_data["term_dte"].get("target", self.TERM_TARGET_DTE)))
                        self._set_if_not_env("TERM_MIN_DTE", int(t_data["term_dte"].get("min", self.TERM_MIN_DTE)))
                        self._set_if_not_env("TERM_MAX_DTE", int(t_data["term_dte"].get("max", self.TERM_MAX_DTE)))
                    if "delta" in t_data:
                        self._set_if_not_env("TARGET_PUT_DELTA", float(t_data["delta"].get("target_put", self.TARGET_PUT_DELTA)))
                        self._set_if_not_env("TARGET_CALL_DELTA", float(t_data["delta"].get("target_call", self.TARGET_CALL_DELTA)))
                        self._set_if_not_env("MAX_DELTA_DISTANCE", float(t_data["delta"].get("max_delta_distance", self.MAX_DELTA_DISTANCE)))
                        self._set_if_not_env("MAX_DELTA_BRACKET_WIDTH", float(t_data["delta"].get("max_bracket_width", self.MAX_DELTA_BRACKET_WIDTH)))
                    if "quote_filter" in t_data:
                        self._set_if_not_env("MIN_OPTION_MID", float(t_data["quote_filter"].get("min_option_mid", self.MIN_OPTION_MID)))
                        self._set_if_not_env("MAX_RELATIVE_SPREAD", float(t_data["quote_filter"].get("max_relative_spread", self.MAX_RELATIVE_SPREAD)))
                    if "iv" in t_data:
                        self._set_if_not_env("IV_MIN", float(t_data["iv"].get("min", self.IV_MIN)))
                        self._set_if_not_env("IV_MAX", float(t_data["iv"].get("max", self.IV_MAX)))
                    if "rolling_52w" in t_data:
                        self._set_if_not_env("MIN_HISTORY_FOR_ROLLING_52W", int(t_data["rolling_52w"].get("min_samples", self.MIN_HISTORY_FOR_ROLLING_52W)))
                    if "alerts" in t_data:
                        self._set_if_not_env("ALERT_SKEW_HIGH", float(t_data["alerts"].get("skew_high", self.ALERT_SKEW_HIGH)))
                        self._set_if_not_env("ALERT_SKEW_LOW", float(t_data["alerts"].get("skew_low", self.ALERT_SKEW_LOW)))
                        self._set_if_not_env("ALERT_IV_HIGH", float(t_data["alerts"].get("iv_high", self.ALERT_IV_HIGH)))
                        self._set_if_not_env("ALERT_CDS_WIDENING_BPS", float(t_data["alerts"].get("cds_widening_bps", self.ALERT_CDS_WIDENING_BPS)))
                        self._set_if_not_env("ALERT_LIQUIDITY_STRESS", float(t_data["alerts"].get("liquidity_stress", self.ALERT_LIQUIDITY_STRESS)))
                        self._set_if_not_env("ALERT_SOFR_IORB_BPS", float(t_data["alerts"].get("sofr_iorb_bps", self.ALERT_SOFR_IORB_BPS)))
                        self._set_if_not_env("ALERT_SRF_BILLIONS", float(t_data["alerts"].get("srf_billions", self.ALERT_SRF_BILLIONS)))
                    if "rate_limit" in t_data:
                        self._set_if_not_env("THETADATA_REQUESTS_PER_MINUTE", int(t_data["rate_limit"].get("requests_per_minute", self.THETADATA_REQUESTS_PER_MINUTE)))
                        self._set_if_not_env("MAX_CONCURRENT_REQUESTS", int(t_data["rate_limit"].get("max_concurrent_requests", self.MAX_CONCURRENT_REQUESTS)))
                    if "scoring" in t_data:
                        if "method" in t_data["scoring"]:
                            method = t_data["scoring"]["method"]
                            if method in ("52w_rank", "cross_sectional_percentile"):
                                self._set_if_not_env("SKEW_SCORE_METHOD", method)
                    if "notifications" in t_data:
                        notif = t_data["notifications"]
                        if "webhook_url" in notif and notif["webhook_url"]:
                            self._set_if_not_env("NOTIFICATION_WEBHOOK_URL", str(notif["webhook_url"]))
                        if "webhook_format" in notif:
                            self._set_if_not_env("NOTIFICATION_WEBHOOK_FORMAT", str(notif["webhook_format"]))
                        if "desktop_enabled" in notif:
                            self._set_if_not_env("NOTIFICATION_DESKTOP_ENABLED", bool(notif["desktop_enabled"]))
                        if "on_auto_sync" in notif:
                            self._set_if_not_env("NOTIFICATION_ON_AUTO_SYNC", bool(notif["on_auto_sync"]))
                    if "liquidity" in t_data and isinstance(t_data["liquidity"], dict):
                        self.liquidity_thresholds = {
                            str(k): {str(tk): float(tv) for tk, tv in v.items()}
                            for k, v in t_data["liquidity"].items()
                            if isinstance(v, dict)
                        }
            except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as e:
                if MAC_DESKTOP:
                    raise ValueError("Invalid thresholds configuration") from e
                logger.warning("Failed to parse %s: %s", thresholds_file, type(e).__name__)

        iv_ranges_file = default_config("iv_ranges.json")
        if iv_ranges_file.exists():
            try:
                with open(iv_ranges_file, "r", encoding="utf-8") as f:
                    self.iv_ranges = json.load(f)
            except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as e:
                logger.warning("Failed to parse %s: %s", iv_ranges_file, type(e).__name__)

        skew_ranges_file = default_config("skew_ranges.json")
        if skew_ranges_file.exists():
            try:
                with open(skew_ranges_file, "r", encoding="utf-8") as f:
                    self.skew_ranges = json.load(f)
            except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as e:
                logger.warning("Failed to parse %s: %s", skew_ranges_file, type(e).__name__)

        cds_entities_file = default_config("cds_entities.json")
        if cds_entities_file.exists():
            try:
                with open(cds_entities_file, "r", encoding="utf-8") as f:
                    self.cds_entities = json.load(f)
            except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as e:
                logger.warning("Failed to parse %s: %s", cds_entities_file, type(e).__name__)


settings = Settings()
settings.load_configs()
