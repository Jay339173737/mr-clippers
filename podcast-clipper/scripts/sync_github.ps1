<#
.SYNOPSIS
    Stages, commits (with Conventional Commits validation), and pushes skill updates to GitHub.

.EXAMPLE
    .\scripts\sync_github.ps1 "feat(broll): add reusable concept card engine"
    .\scripts\sync_github.ps1 "fix(captions): tighten invert box padding" -NoPush
#>
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [string]$Message,

    [switch]$NoPush
)

$ErrorActionPreference = "Stop"

# Validate Conventional Commits format (case-sensitive prefix, lowercase scope allowed)
$conventionalPattern = '^(feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)(\([a-z0-9_-]+\))?!?: .+'
if ($Message -cnotmatch $conventionalPattern) {
    Write-Error @"
Invalid commit message: "$Message"
Use Conventional Commits format: <type>(<optional-scope>): <description>
Allowed types: feat, fix, docs, style, refactor, perf, test, build, ci, chore, revert
Examples:
  feat(broll): add reusable concept-card renderer
  fix(captions): tighten invert caption spacing
  docs(skill): document thumbnail workflow
  chore: update .gitignore rules
"@
    exit 1
}

$skillDir = Split-Path -Parent $PSScriptRoot
$repoRoot = (& git -C $skillDir rev-parse --show-toplevel 2>$null)
if ($LASTEXITCODE -ne 0 -or -not $repoRoot) {
    Write-Error "Failed to locate git repository root for $skillDir"
    exit 1
}
$repoRoot = $repoRoot.Trim()

Push-Location $repoRoot
try {
    $status = & git status --porcelain -- $skillDir
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Failed to check git status in $repoRoot"
        exit 1
    }

    if ($status) {
        & git add -A -- $skillDir
        if ($LASTEXITCODE -ne 0) {
            Write-Error "git add failed."
            exit 1
        }

        # Pre-commit leak guard: prevent any private handle in local_brand.json from being staged
        $brandFile = Join-Path $skillDir "local_brand.json"
        if (Test-Path $brandFile) {
            try {
                $brandCfg = Get-Content $brandFile -Raw | ConvertFrom-Json
                $handlesToCheck = New-Object System.Collections.Generic.List[string]
                if ($brandCfg.handle) {
                    $handlesToCheck.Add([string]$brandCfg.handle)
                }
                if ($brandCfg.brands) {
                    foreach ($prop in $brandCfg.brands.PSObject.Properties) {
                        if ($prop.Value -and $prop.Value.handle) {
                            $handlesToCheck.Add([string]$prop.Value.handle)
                        }
                    }
                }
                $stagedDiff = & git diff --cached
                foreach ($rawHandle in ($handlesToCheck | Select-Object -Unique)) {
                    $needle = ($rawHandle -replace '^@', '').Trim()
                    if ($needle.Length -ge 3 -and ($stagedDiff -match [regex]::Escape($needle))) {
                        & git reset HEAD | Out-Null
                        Write-Error "ABORTED: Private handle '$rawHandle' detected in staged diff. Remove it before committing."
                        exit 1
                    }
                }
            } catch { }
        }

        & git commit -m $Message
        if ($LASTEXITCODE -ne 0) {
            Write-Error "git commit failed."
            exit 1
        }
    }
    else {
        Write-Output "Working tree clean — nothing new to commit."
    }

    $remotes = & git remote
    $hasOrigin = ($remotes -contains 'origin')

    if ($hasOrigin) {
        if (-not $NoPush) {
            & git push -u origin main
            if ($LASTEXITCODE -ne 0) {
                Write-Error "git push failed."
                exit 1
            }
            Write-Output "Synced podcast-clipper to GitHub mr-clippers (origin/main)."
        }
        else {
            Write-Output "Skipping push (-NoPush set)."
        }
    }
    else {
        Write-Output @"
Local commit saved, but no GitHub 'origin' remote is linked yet.
Run once after creating your empty GitHub repo:
  git remote add origin https://github.com/Jay339173737/mr-clippers.git
  git push -u origin main
"@
    }
}
finally {
    Pop-Location
}
