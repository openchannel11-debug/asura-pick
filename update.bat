@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo 데이터 수집 중... (몇 분 걸릴 수 있습니다)
python collector\collect.py
if errorlevel 1 goto collect_fail

git add site/data.json
git diff --cached --quiet
if not errorlevel 1 goto nochange

git commit -q -m "data: 갱신 %date% %time%"
git push -q
if errorlevel 1 goto push_fail
echo.
echo 완료. 1~2분 뒤 https://openchannel11-debug.github.io/asura-pick/ 에 반영됩니다.
pause
exit /b 0

:nochange
rem 이전에 push 실패로 남은 커밋이 있으면 같이 올림
git push -q >nul 2>&1
echo 변경된 데이터 없음
pause
exit /b 0

:collect_fail
echo.
echo [오류] 데이터 수집에 실패했습니다. 인터넷 연결을 확인하고 다시 실행하세요.
pause
exit /b 1

:push_fail
echo.
echo [오류] GitHub 업로드(push)에 실패했습니다. 인터넷 연결이나 GitHub 로그인을 확인하고 update.bat를 다시 실행하세요.
pause
exit /b 1
