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


def test_split_vault_storage_and_public_engine_workflow(monkeypatch):
    from app.cloud_sync import _cfg, _workflow_cfg, is_render_workflow_running

    monkeypatch.setenv("GH_STORAGE_REPO", "yousufafridi7/AutoShorts-Vault")
    monkeypatch.setenv("GH_STORAGE_TOKEN", "ghp_vault_tok")
    monkeypatch.delenv("GH_WORKFLOW_REPO", raising=False)
    monkeypatch.delenv("GH_WORKFLOW_TOKEN", raising=False)

    s_repo, _ = _cfg()
    w_repo, _ = _workflow_cfg()
    assert s_repo == "yousufafridi7/AutoShorts-Vault"
    assert w_repo == "yousufafridi7/AutoShorts-Engine"

    mock_get = MagicMock(status_code=200, json=lambda: {"total_count": 0})
    with patch("app.cloud_sync.requests.get", return_value=mock_get) as get_mock:
        assert is_render_workflow_running() is False
    assert "yousufafridi7/AutoShorts-Engine/actions/workflows/" in get_mock.call_args[0][0]

    mock_post = MagicMock(status_code=204, text="")
    with patch("app.cloud_sync.requests.post", return_value=mock_post) as post_mock:
        ok, _ = trigger_github_render_workflow()
    assert ok is True
    assert "yousufafridi7/AutoShorts-Engine/actions/workflows/" in post_mock.call_args[0][0]

    monkeypatch.setenv("GH_WORKFLOW_REPO", "custom/Other-Engine")
    assert _workflow_cfg()[0] == "custom/Other-Engine"





