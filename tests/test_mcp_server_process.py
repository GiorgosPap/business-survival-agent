import sys

import pytest

from mcp_server_process import ServerDidNotStart, free_port, serve_mcp_server


def test_a_server_that_exits_before_it_is_ready_fails_with_its_stderr():
    command = [sys.executable, "-c", "import sys; sys.stderr.write('no database'); sys.exit(3)"]

    with pytest.raises(ServerDidNotStart, match="no database"):
        with serve_mcp_server(command, env={}, port=free_port()):
            pass
