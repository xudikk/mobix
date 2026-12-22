# Makes this Windows refuse one program with a real App Control policy (Smart App Control uses the same
# mechanism). For CI only: everything else stays allowed.
param([Parameter(Mandatory)][string]$Program)
$ErrorActionPreference = "Stop"
$dir = New-Item -ItemType Directory -Force (Join-Path $env:RUNNER_TEMP "policy")
$xml = Join-Path $dir "policy.xml"
$deny = New-CIPolicyRule -DriverFilePath $Program -Level Hash -Deny
$base = Join-Path $dir "allow.xml"              # Merge-CIPolicy opens it for writing
Get-Content "$env:windir\schemas\CodeIntegrity\ExamplePolicies\AllowAll.xml" -Raw | Set-Content $base -Encoding UTF8
Merge-CIPolicy -PolicyPaths $base -Rules $deny -OutputFilePath $xml | Out-Null
$id = (Set-CIPolicyIdInfo -FilePath $xml -PolicyName "Mobix test" -ResetPolicyID) -replace ".*(\{[0-9A-Fa-f-]+\}).*", '$1'
Set-RuleOption -FilePath $xml -Option 0            # user mode programs too
Set-RuleOption -FilePath $xml -Option 3 -Delete    # refuse, don't only log
$cip = Join-Path $dir "$id.cip"
ConvertFrom-CIPolicy -XmlFilePath $xml -BinaryFilePath $cip | Out-Null
CiTool.exe --update-policy $cip -json
Start-Sleep 3
try {
  $p = Start-Process $Program -PassThru
  Stop-Process $p -Force
  throw "Windows still starts $Program"
} catch [System.InvalidOperationException] {
  "Windows says: $($_.Exception.Message)"
}
