# Run on the playlist desktop only. Never send prompts, provision agents or invoke production jobs.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Gram,
    [string]$HostAlias,
    [switch]$Navigate,
    [string]$Paseo = "$env:ProgramFiles\Paseo\Paseo.exe"
)
$ErrorActionPreference = 'Stop'
if ($Gram -notmatch '^[a-zA-Z0-9_][a-zA-Z0-9_.-]*@[a-zA-Z0-9][a-zA-Z0-9.-]*$') {throw 'Expected account@host'}
if ($HostAlias -and $HostAlias -notmatch '^[a-zA-Z0-9][a-zA-Z0-9.-]*$'){throw 'Invalid SSH host alias'}
$probe = @'
import json,re
import agent_workspace as aw
rows=aw.records()
host=(aw.D.parent/"daemon"/"server-id").read_text(encoding="utf-8-sig").strip()
assert re.fullmatch("srv_[a-zA-Z0-9_-]+",host)
result=[]
for n,(row,title) in sorted(rows.items()):
    assert row["name"]==title, "name mismatch at "+n
    assert not row.get("archivedAt")
    assert row["id"]==aw.cfg()["agents"][n]
    result.append(dict(role=n,agent=row["id"],title=title,host=host,state=row["status"],
                       busy=bool(row.get("waitingOn") or row["status"] not in ("idle","closed","stopped"))))
print(json.dumps(result,ensure_ascii=True))
'@
$payload=[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($probe))
$check = '$ProgressPreference="SilentlyContinue"; $ErrorActionPreference="Stop"; Set-Location -LiteralPath (Join-Path $env:LOCALAPPDATA "Paseo-Connect\playlist"); python.exe -B -X utf8 -c "import base64;exec(base64.b64decode(''' + $payload + '''))"; exit $LASTEXITCODE'
$cmd=[Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($check))
function Read-PaneRegistry {
    $local = & powershell.exe -NoProfile -NonInteractive -EncodedCommand $cmd
    if ($LASTEXITCODE){throw 'Local identity or provider check failed'}
    $params=@('-T','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10')
    if($HostAlias){$params+=@('-o',"HostKeyAlias=$HostAlias")}
    $remote = & ssh.exe @params $Gram "powershell.exe -NoProfile -NonInteractive -EncodedCommand $cmd"
    if($LASTEXITCODE){throw 'Gram identity or provider check failed'}
    $desk=(ConvertFrom-Json -InputObject ($local -join ''))
    $gramRows=(ConvertFrom-Json -InputObject ($remote -join ''))
    $rows=$desk+$gramRows
    if (($desk.role -join ',') -ne '01,02,03,04,05,06,07,08' -or
        ($gramRows.role -join ',') -ne '09,10,11,12,13' -or
        @($rows.host|Sort-Object -Unique).Count -ne 2 -or
        @($rows.agent|Sort-Object -Unique).Count -ne 13){throw 'Incorrect roles or duplicate agents'}
    foreach($row in $rows){
        if($row.agent -notmatch '^[0-9a-fA-F-]{36}$' -or $row.host -notmatch '^srv_[a-zA-Z0-9_-]+$'){throw 'Malformed destination'}
        Write-Host "Verified $($row.role) $($row.state)"
    }
    return $rows
}
$rows=@(Read-PaneRegistry)
if(!$Navigate){return}
if(@($rows|Where-Object {$_.busy}).Count){throw 'Busy or waiting agent. Navigation check deferred.'}
$exe=(Get-Item -LiteralPath $Paseo)
if($exe.VersionInfo.ProductName -ne 'Paseo'){throw 'Unexpected application'}
function Get-PaseoTitle {
    $apps=@(Get-Process -Name Paseo | Where-Object {$_.MainWindowHandle -ne 0 -and $_.Path -eq $exe.FullName})
    if($apps.Count -ne 1){throw 'Expected exactly one open Paseo window'}
    return $apps[0].MainWindowTitle
}
function Show-ExistingAgent($row){
    $link="paseo://h/$($row.host)/agent/$($row.agent)"
    Start-Process -FilePath $exe.FullName -ArgumentList $link -WorkingDirectory $exe.DirectoryName -WindowStyle Hidden
    for($i=0;$i -lt 36;$i++){
        Start-Sleep -Milliseconds 300
        if((Get-PaseoTitle).StartsWith($row.title)){
            Start-Sleep -Milliseconds 350
            if((Get-PaseoTitle).StartsWith($row.title)){Write-Host "Opened $($row.role)";return}
        }
    }
    throw "Agent title not confirmed for $($row.role)"
}
$opening=Get-PaseoTitle
$match=@($rows|Where-Object {$opening.StartsWith($_.title)})
if($match.Count -ne 1){throw 'Open one playlist agent before navigation checks'}
$initial=$match[0]
$last=$initial
try{
    foreach($row in $rows){
        if(!(Get-PaseoTitle).StartsWith($last.title)){throw 'View changed during navigation'}
        if($row.role -ne $initial.role){Show-ExistingAgent $row;$last=$row}
    }
}finally{
    if($last.role -ne $initial.role -or !(Get-PaseoTitle).StartsWith($initial.title)){
        Show-ExistingAgent $initial
    }
}
$after=@(Read-PaneRegistry)
if(($after.agent -join ',') -ne ($rows.agent -join ',')){throw 'Session mapping changed'}
Write-Host "Verified 13 agent windows and restored $($initial.role)"
