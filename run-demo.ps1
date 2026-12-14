# Reads every invoice in .\invoices with Claude, then opens the review page at http://127.0.0.1:8790
param([string]$Model = "claude-haiku-5-5")
$env:ANTHROPIC_API_KEY = [Environment]::GetEnvironmentVariable("ANTHROPIC_API_KEY", "User")
$env:BREWBEAN_MODEL = $Model
$env:PYTHONIOENCODING = "utf-8"
Set-Location $PSScriptRoot
.\.venv\Scripts\invoice-agent.exe process
Start-Process "http://127.0.0.1:8790"
.\.venv\Scripts\invoice-agent.exe review
