"""Tests for GitHub Releases cloud_sync helpers and Render lightweight config."""

from pathlib import Path
from unittest.mock import MagicMock, patch

from app.cloud_sync import is_cloud_sync_enabled, trigger_github_render_workflow


def test_cloud_sync_disabled_by_default(monkeypatch):
    monkeypatch.delenv("GH_STORAGE_REPO", raising=False)
    monkeypatch.delenv("GH_STORAGE_TOKEN", raising=False)
    assert is_cloud_sync_enabled() is False


def test_trigger_github_render_workflow(monkeypatch):
    monkeypatch.setenv("GH_STORAGE_REPO", "yousufafridi7/AutoShorts-Engine")
    monkeypatch.setenv("GH_STORAGE_TOKEN", "ghp_testtoken")
    assert is_cloud_sync_enabled() is True

    mock_resp = MagicMock(status_code=204, text="")
    with patch("app.cloud_sync.requests.post", return_value=mock_resp) as post_mock:
        ok, msg = trigger_github_render_workflow()

    assert ok is True
    assert "triggered" in msg.lower()
    post_mock.assert_called_once()
    assert "nightly-render.yml/dispatches" in post_mock.call_args[0][0]




