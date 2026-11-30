# B-Roll Studio

App open source (by Perebinha Edits) que baixa **b-roll** (vídeos e imagens) automaticamente. Busca específica ou roteiro completo processado por IA; conecte sua chave de API (Gemini, OpenAI ou Claude) com provedor e modelo identificados automaticamente; modelos atualizados ao vivo; teste de conexão; tela inicial verifica e instala dependências; tema **dark glassmorphism**, 3 abas (Busca específica, Busca completa, Ajustes). Versão **0.2.0 beta**.

## Estrutura

```
app/BrollStudio/      app pronto: BrollStudio.exe + _internal
source/               código-fonte (app_webview.py, app.py, webapp/, overrides/broll/)
source/webapp/        frontend (index.html, style.css, app.js)
source/overrides/     patches sobre broll.*
```

## Usar (sem compilar)

1. Baixe `app/BrollStudio` (ou a **Release**).
2. Rode `BrollStudio.exe`.
3. Requer **Windows + WebView2**. Tela inicial verifica dependências (FFmpeg, Deno/Node, yt-dlp, ddgs) e instala.
4. Conecte sua chave de IA em **Ajustes**.

## Compilar do source

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r source\requirements.txt pyinstaller
python -m PyInstaller source\app_webview.py --name BrollStudio --onedir --noconsole --noconfirm `
  --add-data "source\webapp;web" `
  --hidden-import=webview --hidden-import=yt_dlp --hidden-import=ddgs --hidden-import=PIL
```

O build empacota `_internal`; sobreponha `_internal` original + `source/overrides/broll`. Requer **WebView2**.

## Contribuir

Projeto aberto. Fork → branch → **Pull Request**. Leia `CONTRIBUTING.md`. Issues/PRs bem-vindos, `good first issue`. **Nunca** commitar chaves de API. Licença **MIT**. Créditos: **by Perebinha Edits**.

## Licença

MIT — ver `LICENSE`.
