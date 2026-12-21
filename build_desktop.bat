@echo off
chcp 65001 >nul
title 打包美股跨资产量化终端桌面应用
cd /d "%~dp0"
echo 正在打包美股跨资产量化终端 (US Cross-Asset Quant Terminal) 独立桌面应用...
python build_desktop.py %*
if errorlevel 1 (
    echo.
    echo 打包失败，请检查上方报错信息。
    pause
    exit /b 1
)
echo.
echo 打包完成！可直接双击桌面「美股跨资产量化终端」或 dist\USQuantTerminal\USQuantTerminal.exe 启动终端。
pause
