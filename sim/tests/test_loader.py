import pytest

from sim.loaders import load_dataset
from sim.loaders.mammotab25 import require_policy_columns


def test_policy_cannot_request_banned_column():
    with pytest.raises(PermissionError):
        require_policy_columns(["system_disagreement", "correct"])


def test_policy_view_rejects_banned_column():
    dataset = load_dataset("mammotab25", limit=20)
    with pytest.raises(PermissionError):
        _ = dataset.observations["official_label"]
