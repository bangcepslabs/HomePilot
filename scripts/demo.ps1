param(
  [ValidateSet('up', 'status', 'stop', 'frontend')]
  [string]$Action = 'status'
)

$ErrorActionPreference = 'Stop'
$Repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$ComposeFile = Join-Path $Repo 'deploy/compose.demo.yaml'
$EnvFile = Join-Path $Repo '.env.demo.example'
$Project = 'homepilot-ui-demo'

switch ($Action) {
  'up' {
    docker compose --project-name $Project --env-file $EnvFile --file $ComposeFile up --build --detach
    Write-Output 'DEMO database uses the dedicated homepilot-ui-demo_data volume. Synthetic office UI is at http://127.0.0.1:8095/demo/office.'
  }
  'status' {
    docker compose --project-name $Project --env-file $EnvFile --file $ComposeFile ps --all
  }
  'stop' {
    docker compose --project-name $Project --env-file $EnvFile --file $ComposeFile stop
  }
  'frontend' {
    Push-Location (Join-Path $Repo 'frontend')
    try { npm.cmd run dev -- --host 127.0.0.1 --port 8095 }
    finally { Pop-Location }
  }
}
