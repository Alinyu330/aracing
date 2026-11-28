param(
    [string]$RepoSlug = "Alinyu330/aracing",
    [string]$Version = "0.4.0",
    [string]$OutFile = ""
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$sdk = Join-Path $env:LOCALAPPDATA "Android\Sdk"
$bt = Join-Path $sdk "build-tools\34.0.0"
$androidJar = Join-Path $sdk "platforms\android-35\android.jar"
$build = Join-Path $PSScriptRoot "build"
$res = Join-Path $PSScriptRoot "res"
$src = Join-Path $PSScriptRoot "src"
$manifest = Join-Path $PSScriptRoot "AndroidManifest.xml"
$buildConfig = Join-Path $src "com\aracing\companion\BuildConfig.java"
$keystoreDir = Join-Path $env:USERPROFILE ".aracing"
$keystore = Join-Path $keystoreDir "android.keystore"
$alias = "aracing"
$pass = if ($env:ARACING_KEYSTORE_PASS) { $env:ARACING_KEYSTORE_PASS } else { "aracing2026" }

if (-not $OutFile) {
    $OutFile = Join-Path $root ("dist\ARacing-Companion-{0}.apk" -f $Version)
}
if (-not (Test-Path $bt)) { throw "Android build-tools not found: $bt" }
if (-not (Test-Path $androidJar)) { throw "android.jar not found: $androidJar" }

$javaExe = (Get-Command java.exe -ErrorAction SilentlyContinue).Source
if (-not $javaExe) { throw "java.exe not found in PATH" }
$env:JAVA_HOME = Split-Path -Parent (Split-Path -Parent $javaExe)

New-Item -ItemType Directory -Force -Path $build, $res, $keystoreDir | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $res "mipmap-xxxhdpi") | Out-Null
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $OutFile) | Out-Null
Remove-Item -Recurse -Force (Join-Path $build "classes"), (Join-Path $build "dex"), (Join-Path $build "res"), (Join-Path $build "gen") -ErrorAction SilentlyContinue

$icon = Join-Path $res "mipmap-xxxhdpi\ic_launcher.png"
if (-not (Test-Path $icon)) {
    & py -3.13 -c "from PIL import Image; Image.open(r'packaging/aracing.ico').convert('RGBA').resize((192,192), Image.LANCZOS).save(r'android/res/mipmap-xxxhdpi/ic_launcher.png')"
    if ($LASTEXITCODE -ne 0) { throw "icon generation failed" }
}

$releaseUrl = "https://github.com/$RepoSlug/releases/latest"
$buildConfigText = @"
package com.aracing.companion;

final class BuildConfig {
    static final String VERSION = "$Version";
    static final String RELEASE_URL = "$releaseUrl";
    static final String MIRROR_PREFIX = "https://gh-proxy.com/";
}
"@
[System.IO.File]::WriteAllText($buildConfig, $buildConfigText, (New-Object System.Text.UTF8Encoding($false)))

Write-Output "== aapt2 compile =="
& (Join-Path $bt "aapt2.exe") compile --dir $res -o (Join-Path $build "res.zip")
if ($LASTEXITCODE -ne 0) { throw "aapt2 compile failed" }

Write-Output "== aapt2 link =="
$unsigned = Join-Path $build "app-unsigned.apk"
& (Join-Path $bt "aapt2.exe") link `
    -o $unsigned `
    -I $androidJar `
    --manifest $manifest `
    -R (Join-Path $build "res.zip") `
    --auto-add-overlay `
    --min-sdk-version 23 `
    --target-sdk-version 34
if ($LASTEXITCODE -ne 0) { throw "aapt2 link failed" }

Write-Output "== javac =="
$classesDir = Join-Path $build "classes"
New-Item -ItemType Directory -Force -Path $classesDir | Out-Null
& javac -encoding UTF-8 -source 8 -target 8 -bootclasspath $androidJar -d $classesDir `
    $buildConfig (Join-Path $src "com\aracing\companion\MainActivity.java")
if ($LASTEXITCODE -ne 0) { throw "javac failed" }

Write-Output "== d8 =="
$classesJar = Join-Path $build "classes.jar"
& jar cf $classesJar -C $classesDir .
if ($LASTEXITCODE -ne 0) { throw "jar failed" }
$dexDir = Join-Path $build "dex"
New-Item -ItemType Directory -Force -Path $dexDir | Out-Null
& (Join-Path $bt "d8.bat") --release --lib $androidJar --min-api 23 --output $dexDir $classesJar
if ($LASTEXITCODE -ne 0) { throw "d8 failed" }

Write-Output "== add classes.dex =="
& py -3.13 -c "import shutil, zipfile; src=r'$unsigned'; dst=r'$(Join-Path $build 'app-with-dex.apk')'; shutil.copyfile(src,dst); z=zipfile.ZipFile(dst,'a'); z.write(r'$dexDir\classes.dex','classes.dex'); z.close()"
if ($LASTEXITCODE -ne 0) { throw "adding classes.dex failed" }

Write-Output "== zipalign =="
$aligned = Join-Path $build "app-aligned.apk"
& (Join-Path $bt "zipalign.exe") -f 4 (Join-Path $build "app-with-dex.apk") $aligned
if ($LASTEXITCODE -ne 0) { throw "zipalign failed" }

if (-not (Test-Path $keystore)) {
    Write-Output "== keytool =="
    & keytool -genkeypair -v -keystore $keystore -storepass $pass -keypass $pass `
        -alias $alias -keyalg RSA -keysize 2048 -validity 10000 `
        -dname "CN=ARacing, OU=ARacing, O=ARacing, L=China, ST=China, C=CN"
    if ($LASTEXITCODE -ne 0) { throw "keytool failed" }
}

Write-Output "== apksigner =="
& (Join-Path $bt "apksigner.bat") sign --ks $keystore --ks-key-alias $alias `
    --ks-pass "pass:$pass" --key-pass "pass:$pass" --out $OutFile $aligned
if ($LASTEXITCODE -ne 0) { throw "apksigner failed" }

Write-Output "== verify =="
& (Join-Path $bt "apksigner.bat") verify --verbose --print-certs $OutFile
if ($LASTEXITCODE -ne 0) { throw "apksigner verify failed" }
& (Join-Path $bt "aapt2.exe") dump badging $OutFile | Select-Object -First 5

Write-Output "APK: $OutFile"
Get-Item $OutFile | Select-Object FullName, Length
