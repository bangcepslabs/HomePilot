from pathlib import Path


def test_update_migration_check_uses_ephemeral_private_volume_not_host_bind():
    script = (Path(__file__).parents[1] / "deploy/scripts/update.sh").read_text(
        encoding="utf-8"
    )

    assert "docker volume create" in script
    assert 'docker volume rm "$check_volume"' in script
    assert script.count('"$check_volume:/data"') == 2
    assert "--network none --read-only" in script
    assert '"$check_dir:/data"' not in script
    assert "chmod 0777" not in script
    assert "chmod 0666" not in script
