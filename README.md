# B-Roll Studio

App open source. .exe + _internal em pp/BrollStudio. Codigo em source/.

## Usar
Baixe o app/BrollStudio (exe + _internal) e rode BrollStudio.exe.
Releases: veja aba Releases. Requer Windows + WebView2. versao 0.2.0 beta.

## Build (source)
`
python -m venv .venv; .venv\Scripts\Activate.ps1
pip install -r source\requirements.txt pyinstaller
python -m PyInstaller source\app_webview.py --name BrollStudio --onedir --noconsole --noconfirm 
  --add-data "source\webapp;web" --hidden-import=webview --hidden-import=yt_dlp --hidden-import=ddgs --hidden-import=PIL
`
Overlay _internal original + source/overrides/broll. WebView2.

## Contribuir
Veja CONTRIBUTING.md. good first issue. PRs bem-vindos. MIT.
Creditos: by Perebinha Edits.
