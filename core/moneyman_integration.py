"""
MoneyMan Integration Module for MEUTON.

Provides the bridge between MEUTON's voice assistant and the TradingAgents
multi-agent stock analysis framework.

Key responsibilities:
- Manage MoneyMan activation/deactivation state
- Detect stock-market intent in user utterances
- Route stock commands to TradingAgents TradingAgentsGraph
- Format analysis results for TTS-friendly voice output
- Reuse existing TradingAgents graph, agents, and data providers
- Handle errors gracefully without crashing MEUTON

Usage:
    from core.moneyman_integration import MoneyManIntegration

    mm = MoneyManIntegration()
    if mm.is_active:
        result = mm.handle_stock_query("Analyze Apple stock")
"""

from __future__ import annotations

import logging
import os
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

from dotenv import load_dotenv

logger = logging.getLogger("moneyman")

# ── Activation phrases ───────────────────────────────────────────────────────

ACTIVATION_PHRASES = [
    "money man activate",
    "activate money man",
    "launch money man",
    "start stock mode",
]

DEACTIVATION_PHRASES = [
    "money man deactivate",
    "exit money man",
    "close stock mode",
    "return to meuton",
]

# ── Stock intent detection patterns ──────────────────────────────────────────

# Single-word strong signals (enough on their own)
STRONG_STOCK_KEYWORDS = [
    "stock", "stocks", "share", "shares", "ticker", "tickers",
    "trade", "trading", "buy", "sell", "hold",
    "portfolio", "watchlist", "bull", "bear",
    "earnings", "dividend", "market cap",
]

# Phrase-level signals
STOCK_PHRASES = [
    r"\bmarket\s+trend\b",
    r"\bmarket\s+overview\b",
    r"\bmarket\s+performance\b",
    r"\b(us|indian|global)\s+market\b",
    r"\bprice\s+movement\b",
    r"\btechnical\s+(indicator|analysis|signal)\b",
    r"\bfundamental\s+(analysis|statement|data)\b",
    r"\b(bullish|bearish)\s+(signal|trend|outlook)\b",
    r"\bsocial\s+sentiment\b",
    r"\bmarket\s+sentiment\b",
    r"\btrading\s+recommendation\b",
    r"\bfinal\s+portfolio\s+assessment\b",
    r"\bcompany\s+risk\b",
    r"\bprofitability\b",
    r"\brevenue\b",
    r"\bnews\s+about\b",
    r"\bsentiment\b",
    r"\bcompare\b.*\band\b",
]

# Common English words that match the ticker pattern but are not stock symbols
COMMON_WORDS = {
    "A", "I", "S", "THE", "AND", "FOR", "ARE", "BUT", "NOT", "YOU",
    "ALL", "WAS", "HER", "SHE", "HIM", "HIS", "THEY", "THEM", "WHAT",
    "WHEN", "WHERE", "WHY", "WHO", "HOW", "WHICH", "THIS", "THAT",
    "THESE", "THOSE", "THEN", "THAN", "WITH", "FROM", "ABOUT", "FOR",
    "OF", "IN", "ON", "AT", "TO", "BY", "AN", "A", "PLEASE", "CAN",
    "COULD", "SHOULD", "WOULD", "WILL", "IS", "ARE", "WAS", "WERE",
    "AM", "BE", "BEEN", "BEING", "HAVE", "HAS", "HAD", "DO", "DOES",
    "DID", "GIVE", "ME", "MY", "YOUR", "OUR", "THEIR", "ITS", "IT",
    "IT'S", "DON'T", "CAN'T", "WON'T", "ISN'T", "AREN'T", "WASN'T",
    "WEREN'T", "HAVEN'T", "HASN'T", "HADN'T", "DOESN'T", "DIDN'T",
}

# Stock ticker patterns (e.g., AAPL, NVDA, RELIANCE.NS)
TICKER_PATTERN = re.compile(r"\b[A-Z]{2,5}(\.[A-Z]{1,3})?\b")

# Common company names -> tickers (subset for voice recognition)
COMPANY_TICKERS = {
    "apple": "AAPL",
    "nvidia": "NVDA",
    "tesla": "TSLA",
    "microsoft": "MSFT",
    "amazon": "AMZN",
    "google": "GOOGL",
    "alphabet": "GOOGL",
    "meta": "META",
    "facebook": "META",
    "reliance": "RELIANCE.NS",
    "tcs": "TCS.NS",
    "infosys": "INFY.NS",
    "hdfc": "HDFCBANK.NS",
    "icici": "ICICIBANK.NS",
}

# ── Data structures ──────────────────────────────────────────────────────────

@dataclass
class MoneyManResult:
    """Result of a MoneyMan stock analysis request."""
    success: bool
    response: str          # TTS-friendly spoken response
    detailed: str          # Full analysis text (may contain markdown)
    ticker: Optional[str] = None
    date: Optional[str] = None
    error: Optional[str] = None
    latency_ms: float = 0.0


@dataclass
class _PendingRequest:
    """Tracks an in-flight TradingAgents request to prevent duplicates."""
    query: str
    start_time: float
    done: bool = False
    result: Optional[MoneyManResult] = None


class MoneyManIntegration:
    """
    Integration layer between MEUTON and TradingAgents.

    Manages activation state, intent detection, and delegation of stock
    queries to the TradingAgents graph. All TradingAgents calls run on a
    background thread so MEUTON's voice interface stays responsive.
    """

    # ── Construction & lifecycle ───────────────────────────────────────────

    def __init__(self, tradingagents_home: Optional[str] = None):
        self._active = False
        self._lock = threading.Lock()
        self._pending: Optional[_PendingRequest] = None

        # Resolve TradingAgents path
        self._ta_home = tradingagents_home or os.path.join(
            os.path.expanduser("~"), "MEUTON", "treading agents"
        )
        if not os.path.isdir(self._ta_home):
            # Fallback: check common locations
            for candidate in [
                os.path.join(os.path.expanduser("~"), "MEUTON", "treading agents"),
                os.path.join(os.getcwd(), "treading agents"),
                os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "treading agents"),
            ]:
                if os.path.isdir(candidate):
                    self._ta_home = candidate
                    break

        self._ta_available = os.path.isdir(self._ta_home)
        if not self._ta_available:
            logger.warning(
                "TradingAgents not found at %s — MoneyMan will report unavailability",
                self._ta_home,
            )

        self._graph = None
        self._graph_lock = threading.Lock()
        self._graph_config = None

        # Callback for GUI updates (set by GUI integrator)
        self.on_status_change: Optional[Callable[[bool], None]] = None
        self.on_analysis_progress: Optional[Callable[[str], None]] = None
        self.on_analysis_complete: Optional[Callable[[MoneyManResult], None]] = None

        load_dotenv()

    # ── Activation state ───────────────────────────────────────────────────

    @property
    def is_active(self) -> bool:
        with self._lock:
            return self._active

    def activate(self) -> str:
        """Activate MoneyMan mode. Returns the spoken response."""
        with self._lock:
            if self._active:
                return "Money Man is already active, sir."
            self._active = True
            self._pending = None
        logger.info("MoneyMan activated")
        if self.on_status_change:
            try:
                self.on_status_change(True)
            except Exception:
                pass
        return "Money Man activated, sir."

    def deactivate(self) -> str:
        """Deactivate MoneyMan mode. Returns the spoken response."""
        with self._lock:
            if not self._active:
                return "Money Man is not active, sir."
            self._active = False
            self._pending = None
        logger.info("MoneyMan deactivated")
        if self.on_status_change:
            try:
                self.on_status_change(False)
            except Exception:
                pass
        return "Money Man deactivated, sir. Returning to Meuton."

    # ── Intent detection ───────────────────────────────────────────────────

    def detect_activation(self, text: str) -> Optional[str]:
        """
        Check if text contains an activation phrase.
        Returns the response to speak, or None if no activation detected.
        """
        if not text:
            return None
        normalized = text.lower().strip()
        for phrase in ACTIVATION_PHRASES:
            if phrase in normalized:
                return self.activate()
        return None

    def detect_deactivation(self, text: str) -> Optional[str]:
        """
        Check if text contains a deactivation phrase.
        Returns the response to speak, or None if no deactivation detected.
        """
        if not text:
            return None
        normalized = text.lower().strip()
        for phrase in DEACTIVATION_PHRASES:
            if phrase in normalized:
                return self.deactivate()
        return None

    def detect_stock_intent(self, text: str) -> bool:
        """
        Detect whether a text utterance is a stock-market query.
        Returns True if the text appears to be about stocks/markets.
        """
        if not text:
            return False
        normalized = text.lower()

        # Check phrase-level patterns first
        for pattern in STOCK_PHRASES:
            if re.search(pattern, normalized):
                return True

        # Check for company names
        for company in COMPANY_TICKERS:
            if re.search(rf"\b{company}\b", normalized):
                return True

        # Check for explicit tickers (filtered)
        if self.extract_tickers(text):
            return True

        # Check for strong keywords combined with financial context
        words = set(normalized.split())
        if words & set(STRONG_STOCK_KEYWORDS):
            return True

        return False

    def extract_tickers(self, text: str) -> list[str]:
        """
        Extract stock ticker symbols from text.
        Returns a list of normalized ticker strings.
        """
        if not text:
            return []
        found = set()

        # Check company names first
        normalized = text.lower()
        for company, ticker in COMPANY_TICKERS.items():
            if re.search(rf"\b{company}\b", normalized):
                found.add(ticker)

        # Check explicit tickers (filter out common English words)
        for match in TICKER_PATTERN.finditer(text.upper()):
            symbol = match.group(0)
            if symbol not in COMMON_WORDS:
                found.add(symbol)

        return sorted(found)

    # ── TradingAgents graph access ─────────────────────────────────────────

    def _get_graph(self):
        """Lazily initialize and return the TradingAgentsGraph."""
        if not self._ta_available:
            return None

        with self._graph_lock:
            if self._graph is not None:
                return self._graph

            try:
                import sys
                if self._ta_home not in sys.path:
                    sys.path.insert(0, self._ta_home)

                from tradingagents.graph.trading_graph import TradingAgentsGraph
                from tradingagents.default_config import DEFAULT_CONFIG

                config = DEFAULT_CONFIG.copy()
                config["llm_provider"] = "ollama"
                config["deep_think_llm"] = "qwen3:8b"
                config["quick_think_llm"] = "qwen3:1.7b"
                config["deep_think_backend_url"] = os.getenv(
                    "OLLAMA_HOST", "http://localhost:11434"
                ) + "/v1"
                config["quick_think_backend_url"] = os.getenv(
                    "OLLAMA_HOST", "http://localhost:11434"
                ) + "/v1"
                config["max_debate_rounds"] = 1
                config["max_risk_discuss_rounds"] = 1
                config["output_language"] = "English"
                config["debug"] = False

                self._graph_config = config
                self._graph = TradingAgentsGraph(
                    selected_analysts=("market", "social", "news", "fundamentals"),
                    debug=False,
                    config=config,
                )
                logger.info("TradingAgentsGraph initialized for MoneyMan")
                return self._graph

            except Exception as exc:
                logger.error("Failed to initialize TradingAgentsGraph: %s", exc)
                self._graph = None
                return None

    # ── Query handling ─────────────────────────────────────────────────────

    def is_available(self) -> bool:
        """Return True if MoneyMan can process requests (TradingAgents available)."""
        return self._ta_available and self._get_graph() is not None

    def handle_stock_query(
        self,
        query: str,
        callback: Optional[Callable[[MoneyManResult], None]] = None,
    ) -> MoneyManResult:
        """
        Process a stock-market query through TradingAgents.

        Runs the graph on a background thread if callback is provided,
        otherwise runs synchronously.
        """
        if not self._active:
            return MoneyManResult(
                success=False,
                response="Money Man is not active. Say 'Money Man activate' to enable stock analysis.",
                detailed="",
                error="inactive",
            )

        if not self._ta_available:
            return MoneyManResult(
                success=False,
                response="TradingAgents is not available on this system.",
                detailed="",
                error="unavailable",
            )

        # Prevent duplicate requests
        with self._lock:
            if self._pending and not self._pending.done:
                return MoneyManResult(
                    success=False,
                    response="An analysis is already in progress. Please wait.",
                    detailed="",
                    error="duplicate",
                )
            self._pending = _PendingRequest(
                query=query,
                start_time=time.time(),
            )

        tickers = self.extract_tickers(query)
        ticker = tickers[0] if tickers else None
        today = time.strftime("%Y-%m-%d")

        def _run():
            start = time.time()
            result = self._execute_graph(query, ticker, today)
            result.latency_ms = (time.time() - start) * 1000
            with self._lock:
                if self._pending:
                    self._pending.done = True
                    self._pending.result = result
            if callback:
                try:
                    callback(result)
                except Exception:
                    pass
            if self.on_analysis_complete:
                try:
                    self.on_analysis_complete(result)
                except Exception:
                    pass

        if callback:
            threading.Thread(target=_run, daemon=True).start()
            return MoneyManResult(
                success=True,
                response="Starting analysis. I'll let you know when it's ready.",
                detailed="",
                ticker=ticker,
                date=today,
            )
        else:
            _run()
            with self._lock:
                if self._pending:
                    result = self._pending.result
            return result if result else MoneyManResult(
                success=False,
                response="Analysis failed to complete.",
                detailed="",
                error="unknown",
            )

    def _execute_graph(
        self,
        query: str,
        ticker: Optional[str],
        today: str,
    ) -> MoneyManResult:
        """Execute the TradingAgents graph and return a MoneyManResult."""
        graph = self._get_graph()
        if graph is None:
            return MoneyManResult(
                success=False,
                response="TradingAgents could not be initialized.",
                detailed="",
                error="init_failed",
                ticker=ticker,
                date=today,
            )

        try:
            if self.on_analysis_progress:
                try:
                    self.on_analysis_progress(f"Analyzing {ticker or 'market'}...")
                except Exception:
                    pass

            # Use the company name from the query or ticker
            company_name = ticker if ticker else query
            state, decision = graph.propagate(company_name, today)

            # Extract the analysis text from state
            detailed = self._extract_analysis_text(state, decision)

            # Generate TTS-friendly spoken response
            spoken = self._format_for_voice(state, decision, detailed)

            return MoneyManResult(
                success=True,
                response=spoken,
                detailed=detailed,
                ticker=ticker,
                date=today,
            )

        except Exception as exc:
            logger.error("TradingAgents graph execution failed: %s", exc)
            return MoneyManResult(
                success=False,
                response=(
                    "I couldn't complete the analysis right now. "
                    "Please check that Ollama is running and try again."
                ),
                detailed=f"Error: {exc}",
                error=str(exc),
                ticker=ticker,
                date=today,
            )

    # ── Response formatting ────────────────────────────────────────────────

    def _extract_analysis_text(
        self,
        state: dict,
        decision: str,
    ) -> str:
        """Extract readable analysis text from the graph state."""
        parts = []

        # Collect available reports
        for key, label in [
            ("market_report", "Market Analysis"),
            ("fundamentals_report", "Fundamentals"),
            ("sentiment_report", "Sentiment"),
            ("news_report", "News"),
        ]:
            value = state.get(key, "")
            if value and value.strip():
                parts.append(f"### {label}\n{value.strip()}")

        if decision:
            parts.append(f"### Trading Decision\n{decision}")

        if not parts:
            parts.append("Analysis completed but no detailed report was generated.")

        return "\n\n".join(parts)

    def _format_for_voice(
        self,
        state: dict,
        decision: str,
        detailed: str,
    ) -> str:
        """
        Format the analysis result for TTS-friendly voice output.
        Strips markdown, keeps it concise and speakable.
        """
        # Start with the decision
        lines = []

        if decision:
            # Clean up the decision for speaking
            clean_decision = re.sub(r"[*_#`]", "", decision).strip()
            # Take just the first sentence or two
            sentences = re.split(r"[.!?]+", clean_decision)
            short = sentences[0].strip() if sentences else clean_decision
            if len(short) > 200:
                short = short[:200] + "..."
            lines.append(f"The trading decision is: {short}")

        # Add key highlights from reports
        market_report = state.get("market_report", "")
        if market_report:
            clean = re.sub(r"[*_#`]", "", market_report).strip()
            # Take first meaningful sentence
            sentences = re.split(r"[.!?]+", clean)
            for s in sentences:
                s = s.strip()
                if len(s) > 20 and len(s) < 150:
                    lines.append(s)
                    break

        fundamentals = state.get("fundamentals_report", "")
        if fundamentals:
            clean = re.sub(r"[*_#`]", "", fundamentals).strip()
            sentences = re.split(r"[.!?]+", clean)
            for s in sentences:
                s = s.strip()
                if len(s) > 20 and len(s) < 150:
                    lines.append(s)
                    break

        sentiment = state.get("sentiment_report", "")
        if sentiment:
            clean = re.sub(r"[*_#`]", "", sentiment).strip()
            sentences = re.split(r"[.!?]+", clean)
            for s in sentences:
                s = s.strip()
                if len(s) > 20 and len(s) < 150:
                    lines.append(s)
                    break

        news = state.get("news_report", "")
        if news:
            clean = re.sub(r"[*_#`]", "", news).strip()
            sentences = re.split(r"[.!?]+", clean)
            for s in sentences:
                s = s.strip()
                if len(s) > 20 and len(s) < 150:
                    lines.append(s)
                    break

        if not lines:
            lines.append("Analysis completed. Please check the detailed report on screen.")

        # Limit total length for voice
        spoken = " ".join(lines)
        if len(spoken) > 500:
            spoken = spoken[:500] + "..."

        # Add disclaimer
        spoken += ". This is research output, not financial advice."

        return spoken

    # ── GUI status ─────────────────────────────────────────────────────────

    def get_status(self) -> dict:
        """Return current MoneyMan status for GUI display."""
        with self._lock:
            return {
                "active": self._active,
                "available": self.is_available(),
                "ta_home": self._ta_home,
                "pending": self._pending is not None and not self._pending.done,
                "deep_model": "qwen3:8b",
                "quick_model": "qwen3:1.7b",
            }
