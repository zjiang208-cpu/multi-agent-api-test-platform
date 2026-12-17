param(
    [Parameter(Mandatory)][string]$Project,
    [string]$DependencyClasspath
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath $Project).Path
$work = Join-Path ([IO.Path]::GetTempPath()) ("hmdp-audit-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $work | Out-Null
$oldClasspath = $env:CLASSPATH
Push-Location -LiteralPath $root
try {
    if (!$DependencyClasspath) {
        # Use only the dependency paths from the local Maven test report.
        $report = 'target/surefire-reports/TEST-com.hmdp.HmDianPingApplicationTests.xml'
        [xml]$suite = Get-Content -LiteralPath $report -Raw -Encoding UTF8
        $DependencyClasspath = ($suite.testsuite.properties.property | Where-Object name -EQ 'java.class.path').value
    }
    $jars = $DependencyClasspath.Split(';') | Where-Object { $_ -like '*.jar' -and (Test-Path -LiteralPath $_) }
    if (!($jars -match 'spring-test-')) { throw 'Missing Spring test dependencies. Supply -DependencyClasspath.' }
    $env:CLASSPATH = "$work;" + ($jars -join ';')
    $sources = Join-Path $work 'sources.txt'
    Get-ChildItem src/main/java -Filter '*.java' -File -Recurse | ForEach-Object {
        '"' + (Resolve-Path $_.FullName -Relative).Replace('\','/') + '"'
    } | Set-Content -LiteralPath $sources -Encoding ascii
    javac -parameters -encoding UTF-8 -d $work "@$sources" (Join-Path $PSScriptRoot 'HmdpAudit.java')
    if ($LASTEXITCODE -ne 0) { throw 'Java compilation failed' }
    java HmdpAudit | Select-String '^AUDIT '
    if ($LASTEXITCODE -ne 0) { throw 'MVC characterization failed' }
} finally {
    $env:CLASSPATH = $oldClasspath
    Pop-Location
}
