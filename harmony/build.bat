@echo off
setlocal
rem Build an unsigned HAP with DevEco Studio's bundled hvigor (command line only).
rem To install on a phone, open this folder in DevEco Studio, enable automatic
rem signing (Huawei account login) and click Run.
set "DEVECO=C:\Program Files\Huawei\DevEco Studio"
if not exist "%DEVECO%\tools\hvigor\bin\hvigorw.js" set "DEVECO=D:\Program Files\Huawei\DevEco Studio"
if not exist "%DEVECO%\tools\hvigor\bin\hvigorw.js" (
  echo DevEco Studio not found. Edit DEVECO in this script.
  exit /b 1
)
set "DEVECO_SDK_HOME=%DEVECO%\sdk"
set "JAVA_HOME=%DEVECO%\jbr"
set "PATH=%DEVECO%\tools\node;%DEVECO%\jbr\bin;%PATH%"
cd /d "%~dp0"
node "%DEVECO%\tools\hvigor\bin\hvigorw.js" assembleHap --mode module -p product=default -p module=entry@default -p buildMode=debug --no-daemon
