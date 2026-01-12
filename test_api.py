#!/usr/bin/env python3
"""
Teste da API HTML Slides to PDF
"""
import requests
import json

# URL da API
API_URL = "http://localhost:3000"

# Teste 1: Converter HTML string
print("=== Teste 1: Converter HTML String ===")

html_content = """
<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8">
  <title>Teste API</title>
  <style>
    .slide {
      width: 1920px;
      height: 1080px;
      display: flex;
      justify-content: center;
      align-items: center;
      font-size: 72px;
      background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
      color: white;
      margin: 0;
      padding: 0;
    }
  </style>
</head>
<body>
  <div class="slide">Slide 1 - Teste API</div>
  <div class="slide" style="background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%);">Slide 2 - Teste API</div>
</body>
</html>
"""

try:
    response = requests.post(
        f"{API_URL}/generate-pdf",
        json={
            "html": html_content,
            "output_filename": "teste_api.pdf"
        }
    )
    
    if response.status_code == 200:
        with open("teste_api.pdf", "wb") as f:
            f.write(response.content)
        print("✅ PDF gerado com sucesso: teste_api.pdf")
    else:
        print(f"❌ Erro: {response.status_code} - {response.text}")
        
except requests.exceptions.ConnectionError:
    print("❌ Erro: API não está rodando. Execute 'python api.py' primeiro.")
except Exception as e:
    print(f"❌ Erro: {e}")

print("\n=== Teste 2: Verificar endpoints ===")

try:
    response = requests.get(f"{API_URL}/")
    if response.status_code == 200:
        print("✅ API está respondendo")
        print(json.dumps(response.json(), indent=2))
    else:
        print(f"❌ Erro: {response.status_code}")
        
except requests.exceptions.ConnectionError:
    print("❌ Erro: API não está rodando")
except Exception as e:
    print(f"❌ Erro: {e}")

print("\n=== Teste 3: cURL Examples ===")
print("Para testar manualmente:")
print()
print("HTML:")
print('''curl -X POST http://localhost:3000/generate-pdf \\
  -H "Content-Type: application/json" \\
  -d '{"html": "<html><body><div class=\\"slide\\">Slide Test</div></body></html>", "output_filename": "test.pdf"}' \\
  -o test.pdf''')
print()
print("URL:")
print('''curl -X POST http://localhost:3000/generate-pdf \\
  -H "Content-Type: application/json" \\
  -d '{"url": "https://example.com/slides.html", "output_filename": "slides.pdf"}' \\
  -o slides.pdf''')