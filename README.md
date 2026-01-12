# HTML Slides to PDF API

API HTTP em Python para converter slides HTML em PDF usando Playwright.

## 🚀 Instalação

```bash
pip install -r requirements.txt
python -m playwright install chromium
```

## ▶️ Executar

```bash
python server.py
```

API roda em `http://localhost:3000`

## 📡 Endpoint

### POST `/generate-pdf`
Converte HTML ou URL em PDF.

**Para HTML:**
```json
{
  "html": "<div class='slide'>Slide 1</div><div class='slide'>Slide 2</div>",
  "output_filename": "slides.pdf"
}
```

**Para URL:**
```json
{
  "url": "https://exemplo.com/slides.html",
  "output_filename": "slides.pdf"
}
```

## 🧪 Testar

```bash
# API
python test_api.py

# CLI direto
python convert.py example.html slides.pdf
python merge_pdfs.py temp_slides/slide_*.pdf slides.pdf

# cURL HTML
curl -X POST http://localhost:3000/generate-pdf \
  -H "Content-Type: application/json" \
  -d '{"html": "<div class=\"slide\">Test</div>"}' \
  -o test.pdf

# cURL URL
curl -X POST http://localhost:3000/generate-pdf \
  -H "Content-Type: application/json" \
  -d '{"url": "https://example.com/slides.html"}' \
  -o slides.pdf
```

## 📁 Arquivos

- `server.py` - API HTTP
- `convert.py` - CLI conversor
- `merge_pdfs.py` - Mesclador PDF
- `test_api.py` - Testes
- `example.html` - HTML exemplo
- `requirements.txt` - Dependências

## ✅ Funcionalidades

- ✅ Detecta slides automaticamente
- ✅ Preserva estilos CSS
- ✅ Múltiplas páginas PDF
- ✅ HTML strings e URLs
- ✅ API HTTP simples

## 🎯 Status: Funcionando!

Testado: 4 slides convertidos → 123KB PDF ✅