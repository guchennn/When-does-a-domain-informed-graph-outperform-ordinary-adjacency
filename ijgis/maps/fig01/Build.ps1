$ErrorActionPreference='Stop'
$here=$PSScriptRoot
$build=Join-Path $env:TEMP 'ijgis_locator17'
New-Item -ItemType Directory -Force -Path $build | Out-Null
$stage=Join-Path $build 'Locator'
$shapes=Join-Path $stage 'data'
New-Item -ItemType Directory -Force -Path $shapes | Out-Null
Get-ChildItem -Path "$here\data\*.*" -File | Where-Object { $_.Extension -in '.shp','.shx','.dbf','.prj','.cpg' } | Copy-Item -Destination $shapes -Force
$refs = @('/r:System.Drawing.dll','/r:System.Core.dll','/r:Microsoft.CSharp.dll')
foreach($n in 'Version','System','SystemUI','Carto','Display','Geodatabase','Geometry','DataSourcesFile','Output'){
    $dll=Get-ChildItem -Path "C:\Windows\Microsoft.NET\assembly\GAC_MSIL\ESRI.ArcGIS.$n\*\ESRI.ArcGIS.$n.dll" | Select-Object -First 1
    $refs+="/r:$($dll.FullName)"
}
$std=Get-ChildItem -Path 'C:\Windows\assembly\GAC\stdole\*\stdole.dll' | Select-Object -First 1
$refs+="/r:$($std.FullName)"
& "$env:WINDIR\Microsoft.NET\Framework\v4.0.30319\csc.exe" /nologo /platform:x86 /target:exe /optimize+ "/out:$build\Locator.exe" $refs "$here\Locator.cs"
if($LASTEXITCODE -ne 0){exit 1}
& "$build\Locator.exe" $build @args
if($LASTEXITCODE -ne 0){exit 1}
Copy-Item -LiteralPath "$here\export.py" -Destination "$build\export.py" -Force
[IO.File]::WriteAllText("$build\folder.txt",$here)
& 'C:\Python27\ArcGIS10.8\python.exe' "$build\export.py"
if($LASTEXITCODE -ne 0){exit 1}
& python -B "$here\compose.py"
exit $LASTEXITCODE
