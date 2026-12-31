from subprocess import CompletedProcess

from scripts.ci_docker_authz_integration import safe_command_failure_detail


def test_safe_command_failure_detail_keeps_docker_error_and_masks_secrets() -> None:
    result = CompletedProcess(
        args=["docker", "run"],
        returncode=125,
        stdout="",
        stderr=(
            "docker: Error response from daemon: denied because token=private-value.\n"
            'Run "docker run --help" for more information\n'
        ),
    )

    detail = safe_command_failure_detail(result)

    assert "Error response from daemon" in detail
    assert "token=[redacted]" in detail
    assert "private-value" not in detail
    assert "--help for more information" not in detail


def test_safe_command_failure_detail_uses_bounded_fallback_for_generic_output() -> None:
    result = CompletedProcess(
        args=["docker", "run"],
        returncode=125,
        stdout="",
        stderr='Run "docker run --help" for more information\n',
    )

    assert safe_command_failure_detail(result) == "Run ?docker run --help? for more information"
