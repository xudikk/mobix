# Makes this Windows refuse one program with a real App Control policy (Smart App Control uses the same
# mechanism). For CI only: everything else stays allowed.
param([Parameter(Mandatory)][string]$Program)
$ErrorActionPreference = "Stop"
function Say($t) { Write-Host "$(Get-Date -Format HH:mm:ss) $t" }
$dir = New-Item -ItemType Directory -Force (Join-Path $env:RUNNER_TEMP "policy")
$xml = Join-Path $dir "policy.xml"
$base = Join-Path $dir "allow.xml"              # a copy: Merge-CIPolicy opens it for writing
Get-Content "$env:windir\schemas\CodeIntegrity\ExamplePolicies\AllowAll.xml" -Raw | Set-Content $base -Encoding UTF8
Say "rules for $Program"
$deny = New-CIPolicyRule -FilePathRule $Program -Deny      # by its place: a rule by hash scans for minutes
Say "merge"
Merge-CIPolicy -PolicyPaths $base -Rules $deny -OutputFilePath $xml | Out-Null
$said = "$(Set-CIPolicyIdInfo -FilePath $xml -PolicyName 'Mobix test' -ResetPolicyID)"
$id = ([regex]"\{[0-9A-Fa-f-]+\}").Match($said).Value
Set-RuleOption -FilePath $xml -Option 0            # user mode programs too
Set-RuleOption -FilePath $xml -Option 3 -Delete    # refuse, don't only log
$cip = Join-Path $dir "$id.cip"
ConvertFrom-CIPolicy -XmlFilePath $xml -BinaryFilePath $cip | Out-Null
Say "policy $id"
cmd /c "echo.| CiTool.exe --update-policy `"$cip`" -json"
Say "active"
Start-Sleep 3
# Not Start-Process: it asks Explorer's way, with a dialog. Python and Mobix start programs like this.
$info = New-Object System.Diagnostics.ProcessStartInfo $Program
$info.UseShellExecute = $false
$started = $null
try { $started = [System.Diagnostics.Process]::Start($info) } catch { Say "Windows says: $($_.Exception.InnerException.Message)" }
if ($started) { Stop-Process $started -Force; throw "Windows still starts $Program" }
