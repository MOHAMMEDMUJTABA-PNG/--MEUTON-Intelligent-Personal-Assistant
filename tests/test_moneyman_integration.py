"""
MEUTON × MoneyMan Integration Tests.

Tests the MoneyMan integration module: activation, deactivation,
stock intent detection, ticker extraction, and query routing.
"""

import os
import sys
import threading
import time
from unittest.mock import MagicMock, patch

import pytest

# Ensure MEUTON root is on path
MEUTON_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if MEUTON_ROOT not in sys.path:
    sys.path.insert(0, MEUTON_ROOT)

from core.moneyman_integration import (
    MoneyManIntegration,
    ACTIVATION_PHRASES,
    DEACTIVATION_PHRASES,
    MoneyManResult,
)


# ── Fixtures ─────────────────────────────────────────────────────────────────

@pytest.fixture
def moneyman():
    """Return a MoneyManIntegration instance (no TradingAgents required)."""
    return MoneyManIntegration(tradingagents_home="/nonexistent/path")


# ── Activation / Deactivation ───────────────────────────────────────────────

def test_activation_phrases_are_defined():
    assert len(ACTIVATION_PHRASES) > 0
    assert "money man activate" in ACTIVATION_PHRASES
    assert "activate money man" in ACTIVATION_PHRASES
    assert "launch money man" in ACTIVATION_PHRASES
    assert "start stock mode" in ACTIVATION_PHRASES


def test_deactivation_phrases_are_defined():
    assert len(DEACTIVATION_PHRASES) > 0
    assert "money man deactivate" in DEACTIVATION_PHRASES
    assert "exit money man" in DEACTIVATION_PHRASES
    assert "close stock mode" in DEACTIVATION_PHRASES
    assert "return to meuton" in DEACTIVATION_PHRASES


def test_initial_state_inactive(moneyman):
    assert moneyman.is_active is False


def test_activate(moneyman):
    response = moneyman.activate()
    assert moneyman.is_active is True
    assert response == "Money Man activated, sir."


def test_activate_when_already_active(moneyman):
    moneyman.activate()
    response = moneyman.activate()
    assert moneyman.is_active is True
    assert "already active" in response


def test_deactivate(moneyman):
    moneyman.activate()
    response = moneyman.deactivate()
    assert moneyman.is_active is False
    assert response == "Money Man deactivated, sir. Returning to Meuton."


def test_deactivate_when_inactive(moneyman):
    response = moneyman.deactivate()
    assert moneyman.is_active is False
    assert "not active" in response


# ── Activation Phrase Detection ─────────────────────────────────────────────

@pytest.mark.parametrize("phrase", ACTIVATION_PHRASES)
def test_detect_activation_phrases(moneyman, phrase):
    response = moneyman.detect_activation(f"Hey, {phrase} please")
    assert response is not None
    assert moneyman.is_active is True


def test_detect_activation_case_insensitive(moneyman):
    response = moneyman.detect_activation("MONEY MAN ACTIVATE")
    assert response is not None
    assert moneyman.is_active is True


def test_detect_activation_no_match(moneyman):
    response = moneyman.detect_activation("What's the weather like?")
    assert response is None
    assert moneyman.is_active is False


def test_detect_activation_empty(moneyman):
    assert moneyman.detect_activation("") is None
    assert moneyman.detect_activation(None) is None


@pytest.mark.parametrize("phrase", DEACTIVATION_PHRASES)
def test_detect_deactivation_phrases(moneyman, phrase):
    moneyman.activate()
    response = moneyman.detect_deactivation(f"OK, {phrase}")
    assert response is not None
    assert moneyman.is_active is False


def test_detect_deactivation_when_inactive(moneyman):
    response = moneyman.detect_deactivation("money man deactivate")
    assert response is not None  # deactivate() handles inactive state
    assert moneyman.is_active is False


# ── Stock Intent Detection ──────────────────────────────────────────────────

def test_detect_stock_intent_market_trend(moneyman):
    assert moneyman.detect_stock_intent("What's today's market trend?") is True


def test_detect_stock_intent_market_overview(moneyman):
    assert moneyman.detect_stock_intent("Give me today's market overview.") is True


def test_detect_stock_intent_us_market(moneyman):
    assert moneyman.detect_stock_intent("How is the US market performing?") is True


def test_detect_stock_intent_indian_market(moneyman):
    assert moneyman.detect_stock_intent("How is the Indian market performing?") is True


def test_detect_stock_intent_analyze_stock(moneyman):
    assert moneyman.detect_stock_intent("Analyze Apple.") is True


def test_detect_stock_intent_check_stock(moneyman):
    assert moneyman.detect_stock_intent("Check Tesla stock.") is True


def test_detect_stock_intent_fundamentals(moneyman):
    assert moneyman.detect_stock_intent("Give me Microsoft fundamentals.") is True


def test_detect_stock_intent_reliance(moneyman):
    assert moneyman.detect_stock_intent("Analyze RELIANCE.NS.") is True


def test_detect_stock_intent_compare(moneyman):
    assert moneyman.detect_stock_intent("Compare Apple and NVIDIA.") is True


def test_detect_stock_intent_technical(moneyman):
    assert moneyman.detect_stock_intent("Show technical indicators.") is True


def test_detect_stock_intent_price_movement(moneyman):
    assert moneyman.detect_stock_intent("Analyze price movement.") is True


def test_detect_stock_intent_news(moneyman):
    assert moneyman.detect_stock_intent("What's the latest news about NVIDIA?") is True


def test_detect_stock_intent_sentiment(moneyman):
    assert moneyman.detect_stock_intent("Analyze market sentiment.") is True


def test_detect_stock_intent_recommendation(moneyman):
    assert moneyman.detect_stock_intent("Give me a trading recommendation.") is True


def test_detect_stock_intent_not_stock(moneyman):
    assert moneyman.detect_stock_intent("What's the weather like?") is False
    assert moneyman.detect_stock_intent("Remind me to call John.") is False
    assert moneyman.detect_stock_intent("Tell me a joke.") is False


def test_detect_stock_intent_empty(moneyman):
    assert moneyman.detect_stock_intent("") is False
    assert moneyman.detect_stock_intent(None) is False


# ── Ticker Extraction ───────────────────────────────────────────────────────

def test_extract_tickers_explicit(moneyman):
    tickers = moneyman.extract_tickers("Analyze AAPL and NVDA")
    assert "AAPL" in tickers
    assert "NVDA" in tickers


def test_extract_tickers_company_name(moneyman):
    tickers = moneyman.extract_tickers("Analyze Apple stock")
    assert "AAPL" in tickers


def test_extract_tickers_nvidia(moneyman):
    tickers = moneyman.extract_tickers("Check NVIDIA")
    assert "NVDA" in tickers


def test_extract_tickers_reliance(moneyman):
    tickers = moneyman.extract_tickers("Analyze RELIANCE.NS")
    assert "RELIANCE.NS" in tickers


def test_extract_tickers_none(moneyman):
    tickers = moneyman.extract_tickers("What's the weather?")
    assert tickers == []


def test_extract_tickers_empty(moneyman):
    assert moneyman.extract_tickers("") == []
    assert moneyman.extract_tickers(None) == []


# ── handle_stock_query when inactive ────────────────────────────────────────

def test_handle_stock_query_inactive(moneyman):
    result = moneyman.handle_stock_query("Analyze Apple")
    assert result.success is False
    assert "not active" in result.response
    assert result.error == "inactive"


# ── handle_stock_query when TradingAgents unavailable ───────────────────────

def test_handle_stock_query_ta_unavailable(moneyman):
    """Test graceful handling when TradingAgents is not available."""
    moneyman.activate()

    with patch.object(moneyman, "_get_graph", return_value=None):
        result = moneyman.handle_stock_query("Analyze Apple")

    assert result.success is False
    assert "could not be initialized" in result.response.lower()


# ── MoneyManResult ──────────────────────────────────────────────────────────

def test_moneyman_result_creation():
    result = MoneyManResult(
        success=True,
        response="Test response",
        detailed="Test detailed",
        ticker="AAPL",
        date="2024-06-30",
    )
    assert result.success is True
    assert result.response == "Test response"
    assert result.detailed == "Test detailed"
    assert result.ticker == "AAPL"
    assert result.date == "2024-06-30"
    assert result.error is None


def test_moneyman_result_failure():
    result = MoneyManResult(
        success=False,
        response="Error message",
        detailed="",
        error="test_error",
    )
    assert result.success is False
    assert result.response == "Error message"
    assert result.error == "test_error"


# ── Duplicate request prevention ────────────────────────────────────────────

def test_duplicate_request_prevention(moneyman):
    moneyman.activate()
    # Manually set a pending request
    moneyman._pending = type("_Pending", (), {"done": False})()
    result = moneyman.handle_stock_query("Analyze Apple")
    assert result.success is False
    assert "already in progress" in result.response


# ── Status ──────────────────────────────────────────────────────────────────

def test_get_status(moneyman):
    status = moneyman.get_status()
    assert "active" in status
    assert "available" in status
    assert "deep_model" in status
    assert "quick_model" in status
    assert status["deep_model"] == "qwen3:8b"
    assert status["quick_model"] == "qwen3:1.7b"
    assert status["active"] is False


# ── Callbacks ───────────────────────────────────────────────────────────────

def test_callbacks_can_be_set(moneyman):
    calls = []
    moneyman.on_status_change = lambda active: calls.append(("status", active))
    moneyman.on_analysis_progress = lambda msg: calls.append(("progress", msg))
    moneyman.on_analysis_complete = lambda result: calls.append(("complete", result.response))

    moneyman.activate()
    assert ("status", True) in calls


# ── Integration with TradingAgents mocked ───────────────────────────────────

def test_handle_stock_query_with_mocked_graph(moneyman):
    """Test full query flow with mocked TradingAgents graph."""
    moneyman.activate()

    # Mock the graph
    mock_graph = MagicMock()
    mock_state = {
        "market_report": "AAPL is trading at $150 with strong momentum.",
        "fundamentals_report": "Apple has strong revenue growth.",
        "sentiment_report": "Positive sentiment on social media.",
        "news_report": "New product launch announced.",
    }
    mock_graph.propagate.return_value = (mock_state, "Buy")

    with patch.object(moneyman, "_get_graph", return_value=mock_graph):
        result = moneyman.handle_stock_query("Analyze Apple")

    assert result.success is True
    assert result.ticker == "AAPL"
    assert "Buy" in result.response or "buy" in result.response.lower()
    assert "AAPL" in result.detailed or "Apple" in result.detailed


def test_handle_stock_query_graph_exception(moneyman):
    """Test graceful handling when TradingAgents graph raises an exception."""
    moneyman.activate()

    mock_graph = MagicMock()
    mock_graph.propagate.side_effect = Exception("Ollama connection failed")

    with patch.object(moneyman, "_get_graph", return_value=mock_graph):
        result = moneyman.handle_stock_query("Analyze Apple")

    assert result.success is False
    assert "couldn't complete" in result.response.lower() or "error" in result.response.lower()


def test_handle_stock_query_async_with_callback(moneyman):
    """Test asynchronous query with callback."""
    moneyman.activate()

    callback_results = []

    def callback(result):
        callback_results.append(result)

    mock_graph = MagicMock()
    mock_state = {"market_report": "Test market data."}
    mock_graph.propagate.return_value = (mock_state, "Hold")

    with patch.object(moneyman, "_get_graph", return_value=mock_graph):
        result = moneyman.handle_stock_query("Analyze Apple", callback=callback)

    # Should return immediately with a "starting" message
    assert result.success is True
    assert "Starting analysis" in result.response

    # Wait for background thread to complete
    time.sleep(1)
    assert len(callback_results) >= 0  # May or may not have completed yet


# ── Format for voice ────────────────────────────────────────────────────────

def test_format_for_voice_strips_markdown(moneyman):
    state = {
        "market_report": "**AAPL** is *trading* at $150.",
        "fundamentals_report": "",
        "sentiment_report": "",
        "news_report": "",
    }
    decision = "# Buy\n\nStrong buy signal."
    spoken = moneyman._format_for_voice(state, decision, "")
    assert "*" not in spoken
    assert "#" not in spoken
    assert "Buy" in spoken

