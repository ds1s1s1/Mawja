<#
.SYNOPSIS
    Read-only checker for open 'auto-triage' GitHub issues in ds1s1s1/ds1-router-lock.
.DESCRIPTION
    Designed for Windows Task Scheduler or manual polling. Queries GitHub via `gh issue list`
    and reports any open issues labeled `auto-triage` without modifying git or GitHub state.
.EXAMPLE
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File A:\ss\ds1-router-lock\tools\check_triage_issues.ps1
#>
[CmdletBinding()]
param(
    [string]$Repo = 'ds1s1s1/ds1-router-lock',
    [string]$Label = 'auto-triage',
    [int]$Limit = 20,
    [switch]$Json
)

$ErrorActionPreference = 'Stop'

if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
    Write-Error 'GitHub CLI (gh) is not installed or not on PATH.'
    exit 2
}

$raw = & gh issue list --repo $Repo --state open --label $Label --limit $Limit --json number,title,url,createdAt 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Error ("gh issue list failed (exit {0}): {1}" -f $LASTEXITCODE, ($raw -join "`n"))
    exit $LASTEXITCODE
}

$jsonText = ($raw -join "`n").Trim()
if (-not $jsonText) {
    $jsonText = '[]'
}

if ($Json) {
    Write-Output $jsonText
    exit 0
}

$issues = $jsonText | ConvertFrom-Json
if (-not $issues -or $issues.Count -eq 0) {
    Write-Output ("No open '{0}' issues in {1}." -f $Label, $Repo)
    exit 0
}

Write-Output ("Found {0} open '{1}' issue(s) in {2}:" -f $issues.Count, $Label, $Repo)
foreach ($issue in $issues) {
    Write-Output ("  #{0} [{1}] {2} ({3})" -f $issue.number, $issue.createdAt, $issue.title, $issue.url)
}
exit 0
