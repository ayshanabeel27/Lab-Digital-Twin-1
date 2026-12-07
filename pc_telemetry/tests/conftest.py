import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent.config import AgentConfig  # noqa: E402


@pytest.fixture
def config(tmp_path):
    return AgentConfig(computer_id="PC01", room_id="LAB01", server_url="http://127.0.0.1:1",
                       api_key="ldt_test", data_dir=tmp_path, read_hardware_sensors=False,
                       request_timeout_s=2)
