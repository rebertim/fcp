import pytest

from main import build_parser


def test_server_defaults():
    args = build_parser().parse_args(["server"])
    assert args.command == "server"
    assert args.port == 5050
    assert args.insecure is False


def test_command_is_required():
    with pytest.raises(SystemExit):
        build_parser().parse_args([])
