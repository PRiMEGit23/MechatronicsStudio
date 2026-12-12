# start_brain.ps1 — launch llama-server for the Mechatronics Engineer Agent (16 GB VRAM profile)
#
# Usage:  .\start_brain.ps1 -Model "D:\models\Qwen4-35B-A3B-Q4_K_M.gguf"
# If scripts are blocked:  powershell -ExecutionPolicy Bypass -File .\start_brain.ps1
#
# Optional flags are probed against `llama-server --help`; unsupported ones are skipped.
param(
    [string]$LlamaServer = "llama-server.exe",
    [string]$Model       = "$env:USERPROFILE\models\Qwen4-35B-A3B-Q4_K_M.gguf",
    [string]$BindHost    = "127.0.0.1",
    [int]   $Port        = 8080,
    [int]   $Ctx         = 65536,
    [int]   $Ngl         = 99,
    [int]   $NCpuMoe     = 16,   # MoE layers whose experts stay in RAM; raise on OOM
    [int]   $Threads     = [Environment]::ProcessorCount,
    [string]$ExtraArgs   = ""
)
$ErrorActionPreference = "Stop"

if (-not (Get-Command $LlamaServer -ErrorAction SilentlyContinue) -and -not (Test-Path $LlamaServer)) {
    Write-Error "llama-server not found: $LlamaServer (add llama.cpp\build\bin to PATH or pass -LlamaServer)"
}
if (-not (Test-Path $Model)) { Write-Error "Model not found: $Model" }

$help = (& $LlamaServer --help 2>&1 | Out-String)
function Has([string]$flag) { return $help -match ("(^|[\s,])" + [regex]::Escape($flag) + "([\s,=]|$)") }

$argsList = [System.Collections.Generic.List[string]]::new()
$argsList.AddRange([string[]]@("-m", $Model, "--host", $BindHost, "--port", "$Port",
                                "--ctx-size", "$Ctx", "--jinja", "-t", "$Threads"))

function Opt([string]$flag, [string[]]$values) {
    if (Has $flag) { $argsList.Add($flag); if ($values) { $argsList.AddRange($values) } }
    else { Write-Host "  [skip] $flag not supported by this llama-server build" -ForegroundColor Yellow }
}

Write-Host "Probing llama-server flags..."
Opt "-ngl"               @("$Ngl")
Opt "--load-mode"        @("mmap")
Opt "--lazy-mode"        @("on")
Opt "-ot"                @("per_layer_token_embd=CPU")
Opt "--n-cpu-moe"        @("$NCpuMoe")
Opt "-ctk"               @("q8_0")
Opt "-ctv"               @("q8_0")
Opt "--flash-attn"       @("on")
Opt "--spec-type"        @("draft-mtp")
Opt "--spec-draft-n-max" @("2")
Opt "--metrics"          @()

if ($ExtraArgs) { $argsList.AddRange([string[]]($ExtraArgs -split '\s+')) }

Write-Host ""
Write-Host "Starting: $LlamaServer $($argsList -join ' ')" -ForegroundColor Cyan
Write-Host "OpenAI-compatible endpoint -> http://${BindHost}:$Port/v1   (health: /health)"
Write-Host "VRAM tuning: OOM -> raise -NCpuMoe or lower -Ctx; spare VRAM -> lower -NCpuMoe."
& $LlamaServer @argsList
