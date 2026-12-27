# Register a local plugin on the existing desktop daemon. No credentials are copied.
[CmdletBinding()]
param([switch]$Reload)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$base=Join-Path $env:LOCALAPPDATA 'Paseo-Connect'
$cli=Join-Path $base 'cli\node_modules\@getpaseo\cli\bin\paseo'
$folder=Join-Path $base 'playlist'
$plugin=Join-Path $root 'plugin'
$entry=Join-Path $PSScriptRoot 'native.py'
$python=(Get-Command python.exe -CommandType Application | Select-Object -First 1).Source
foreach($path in @($entry,$cli,"$plugin\paseo-plugin.json","$folder\dashboard.local.json","$folder\paseo-pli.sqlite")){
    if(!(Test-Path -LiteralPath $path -PathType Leaf)){throw 'Missing playlist or dashboard files'}
}
$state=Join-Path $folder 'dashboard.plugin.local.json'
$before=if(Test-Path -LiteralPath $state){[IO.File]::ReadAllText($state)}else{$null}
$next=@{python=$python;entry=$entry}|ConvertTo-Json -Compress
$env:PASEO_HOME=Join-Path $base 'daemon'
try{
    [IO.File]::WriteAllText($state,$next,[Text.UTF8Encoding]::new($false))
    if($Reload){node.exe $cli plugin reload playlist-dashboard}
    else{node.exe $cli plugin install $plugin}
    if($LASTEXITCODE -ne 0){throw 'Paseo plugin registration failed'}
} catch {
    if($null -ne $before){[IO.File]::WriteAllText($state,$before,[Text.UTF8Encoding]::new($false))}
    throw
}
node.exe $cli plugin ls playlist-dashboard
