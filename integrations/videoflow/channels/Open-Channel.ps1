# The shortcut keeps its original target and workspace. Execute only the selected channel.
$ErrorActionPreference='Stop'
$base=Split-Path -Parent $PSScriptRoot
$channel=Split-Path -Leaf $PSScriptRoot
if($channel -notin 'invest','curation3d','instashop'){throw 'Unknown VideoFlow channel'}
. (Join-Path $base 'Switch-VideoFlow.ps1')
$gate=[System.Threading.Mutex]::new($false,'Local\PaseoVideoFlowSwitch')
$held=$false
$log=Join-Path $PSScriptRoot 'last-app.log'
$ps=Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
try{
 $exe=Get-VideoFlowPaseoPath
 if(!$exe){throw 'Paseo unavailable'}
 if(!(Enter-ChannelTurn $channel)){return}
 $cfg=Get-Content -LiteralPath (Join-Path $PSScriptRoot 'vf-agents.json') -Raw -Encoding UTF8|ConvertFrom-Json
 $id=$cfg.agents.'01'
 $server=[IO.File]::ReadAllText((Join-Path $base 'daemon\server-id')).Trim()
 if($server -notmatch '^srv_[a-zA-Z0-9_-]+$' -or $id -notmatch '^[a-f0-9-]{36}$'){throw 'Agent binding'}
 $connection=Get-Content -LiteralPath (Join-Path $base 'playlist\dashboard.local.json') -Raw -Encoding UTF8|ConvertFrom-Json
 if($connection.gram -notmatch '^[\w.-]+@[\w.-]+$' -or $connection.alias -notmatch '^[\w.-]+$'){throw 'Gram target'}
 $remote=$false
 $report=@()
 if(!$script:playlistLocalOnly){
  try{
   $login=($connection.gram -split '@')[0]
   $cmd="powershell.exe -NoProfile -NonInteractive -File C:\Users\$login\AppData\Local\Paseo-Connect\$channel\Restore-Local.ps1"
   $out=@(& ssh.exe -T -o BatchMode=yes -o StrictHostKeyChecking=yes -o "HostKeyAlias=$($connection.alias)" -o ConnectTimeout=10 $connection.gram $cmd 2>&1)
   $expected=@{invest=3;instashop=6;curation3d=1}[$channel]
   $remote=$LASTEXITCODE -eq 0 -and ($out -contains "Paseo sessions running: $expected")
   $report+="Gram ready=$remote"
  }catch{$report+='Gram unavailable'}
 }
 if(!(Test-ChannelRequest)){return}
 $out=@(& $ps -NoProfile -NonInteractive -File (Join-Path $PSScriptRoot 'Restore-Local.ps1') 2>&1)
 if($LASTEXITCODE -ne 0 -or !($out -contains "Paseo sessions running: $($cfg.agents.psobject.Properties.Name.Count)")){throw 'Local agent verification failed'}
 if(!(Test-ChannelRequest)){return}
 [IO.File]::WriteAllText((Join-Path $base 'dashboard-channel.txt'),$channel,[Text.UTF8Encoding]::new($false))
 $report+="Desktop $out"
 Start-Process -FilePath $exe -ArgumentList "paseo://h/$server/agent/$id" -WorkingDirectory (Split-Path -Parent $exe) -WindowStyle Normal
 $report+="$(Get-Date -Format s) $channel opened"
 $report|Set-Content -LiteralPath $log -Encoding UTF8
 if(!$remote){$null=(New-Object -ComObject WScript.Shell).Popup('데스크톱을 열었습니다. 그램 연결을 확인한 뒤 바로가기를 다시 실행하세요.',8,'VideoFlow',48)}
}catch{
 Add-Content -LiteralPath $log -Encoding UTF8 -Value "$(Get-Date -Format s) $channel line $($_.InvocationInfo.ScriptLineNumber) $($_.Exception.Message)"
 $null=(New-Object -ComObject WScript.Shell).Popup("복구 점검이 필요합니다. 기록 위치 $log",10,'VideoFlow',48)
 exit 1
}finally{
 if($held){$gate.ReleaseMutex()}
 $gate.Dispose()
}