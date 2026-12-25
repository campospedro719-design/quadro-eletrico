@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Musica Livre
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONUTF8=1"
set "RC=1"
set "TENTOU="
set "TESTE=import sys,sysconfig as c;sys.exit(sys.version_info<(3,11) or c.get_platform() not in('win-amd64','win-arm64') or bool(c.get_config_var('Py_GIL_DISABLED')))"

pushd "%~dp0" || goto erro
if not exist "iniciar.py" goto incompleto

:procurar
echo Procurando o Python (na primeira vez pode demorar)..
set "PY="
for %%V in (3.14 3.15 3 3.13 3.12 3.11) do if not defined PY py.exe -%%V -c "%TESTE%" >nul 2>&1 && set "PY=py.exe -%%V"
for /f "delims=" %%P in ('where python.exe 2^>nul') do if not defined PY "%%P" -c "%TESTE%" >nul 2>&1 && set PY="%%P"
for /f "delims=" %%D in ('dir /b /ad /o-n "%LocalAppData%\Programs\Python\Python3*" 2^>nul') do if not defined PY "%LocalAppData%\Programs\Python\%%D\python.exe" -c "%TESTE%" >nul 2>&1 && set PY="%LocalAppData%\Programs\Python\%%D\python.exe"
if not defined PY goto sempython

%PY% iniciar.py %*
set "RC=%ERRORLEVEL%"
if "%RC%"=="0" goto fim
rem Com um comando, como "verificar", a resposta ja saiu e a pessoa esta em um terminal.
set "ARG=%~1"
if defined ARG if not "%ARG:~0,1%"=="-" goto fim
if "%RC%"=="1" if "%ARG%"=="--pasta" if not "%~3"=="" goto fim
goto erro

:sempython
echo.
echo Nao encontrei o Python 3.11 ou mais novo, de 64 bits, neste computador.
if defined TENTOU goto manual
where winget >nul 2>&1 || goto manual
choice /c SN /n /m "Instalar agora o Python 3.14 (python.org) pelo winget? [S/N] "
if not "%ERRORLEVEL%"=="1" goto manual
set "TENTOU=1"
winget install --exact --id Python.Python.3.14 --source winget --scope user --accept-package-agreements --accept-source-agreements
goto procurar

:manual
echo Instale pelo site https://www.python.org/downloads/ e abra este arquivo de novo.
goto erro

:incompleto
echo Faltam arquivos nesta pasta. Se voce abriu de dentro do ZIP, feche, clique com o
echo botao direito no ZIP, escolha "Extrair Tudo" e abra o iniciar.bat da pasta extraida.

:erro
echo.
echo O programa nao abriu (codigo %RC%). Leia as mensagens acima.
pause

:fim
popd
exit /b %RC%
