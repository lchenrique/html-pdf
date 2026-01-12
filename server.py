#!/usr/bin/env python3
"""
API HTTP Simples para converter slides HTML em PDF
"""

import asyncio
import http.server
import json
import os
import requests
import smtplib
import socketserver
import tempfile
import uuid
from datetime import datetime
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formatdate
from pathlib import Path
from typing import Optional, Dict, Any

from playwright.async_api import async_playwright
from PyPDF2 import PdfMerger

# Carrega variáveis de ambiente do arquivo .env (se existir)
try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass  # dotenv é opcional


# Configurações Supabase (podem ser sobrescritas pelo request)
DEFAULT_SUPABASE_URL = os.getenv("VITE_SUPABASE_URL")
DEFAULT_SUPABASE_KEY = os.getenv("VITE_SUPABASE_PUBLISHABLE_KEY")


def update_analysis_status(
    analysis_id: str,
    step: str,
    progress: int,
    message: str,
    supabase_url: str = None,
    supabase_key: str = None
):
    """
    Atualiza o status na tabela 'analyses' do Supabase via REST API

    Args:
        analysis_id: ID da análise no Supabase
        step: 'preparing' | 'generating' | 'downloading' | 'sending_email' | 'completed' | 'error'
        progress: 0-100
        message: Mensagem de status
        supabase_url: URL do Supabase (opcional, usa da env se não fornecido)
        supabase_key: Chave do Supabase (opcional, usa da env se não fornecido)
    """
    url = supabase_url or DEFAULT_SUPABASE_URL
    key = supabase_key or DEFAULT_SUPABASE_KEY

    if not url or not key:
        print("⚠️ Supabase não configurado, pulando atualização de status")
        return False

    # Nome da tabela é 'analyses' (conforme seu frontend)
    table_name = "analyses"

    api_url = f"{url}/rest/v1/{table_name}"

    # Headers para autenticação
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Prefer": "return=representation"
    }

    # Estrutura do generation_status conforme seu frontend
    generation_status = {
        "step": step,
        "progress": progress,
        "message": message,
        "updated_at": datetime.utcnow().isoformat() + "Z"
    }

    try:
        # Faz o PATCH no registro específico
        response = requests.patch(
            f"{api_url}?id=eq.{analysis_id}",
            json={"generation_status": generation_status},
            headers=headers,
            timeout=10
        )

        if response.status_code in [200, 204]:
            print(f"✅ Status atualizado: {step} ({progress}%) - {message}")
            return True
        else:
            print(f"❌ Erro ao atualizar status: {response.status_code} - {response.text}")
            return False

    except Exception as e:
        print(f"❌ Erro ao conectar com Supabase: {e}")
        return False


def send_email_with_pdf(pdf_path, recipients, company_name=""):
    """
    Envia email com PDF anexado usando SMTP
    recipients: lista de dicts [{email: "a@b.com", name: "João"}]
    company_name: nome da empresa (opcional, para o subject)

    Configurações via variáveis de ambiente:
    - SMTP_SERVER: servidor SMTP (ex: smtp.gmail.com)
    - SMTP_PORT: porta (ex: 587)
    - SMTP_USER: email do remetente
    - SMTP_PASSWORD: senha ou app password
    - SMTP_FROM: nome do remetente (opcional)
    """
    smtp_server = os.getenv("SMTP_SERVER", "smtp.gmail.com")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER")
    smtp_password = os.getenv("SMTP_PASSWORD")
    from_name = os.getenv("SMTP_FROM", "HTML Slides PDF")

    if not smtp_user or not smtp_password:
        raise ValueError(
            "SMTP_USER e SMTP_PASSWORD são obrigatórios. "
            "Configure as variáveis de ambiente."
        )

    # Subject personalizado
    if company_name:
        subject = f"PDF - {company_name}"
    else:
        subject = "Seu PDF está pronto"

    # Cria o email
    msg = MIMEMultipart()
    msg["From"] = f"{from_name} <{smtp_user}>"
    msg["Date"] = formatdate(localtime=True)
    msg["Subject"] = subject

    # Extrai emails para o campo To (apenas o primeiro)
    if recipients and len(recipients) > 0:
        first_recipient = recipients[0]
        recipient_email = first_recipient.get("email")
        recipient_name = first_recipient.get("name", "")
        if recipient_name:
            msg["To"] = f"{recipient_name} <{recipient_email}>"
        else:
            msg["To"] = recipient_email
    else:
        raise ValueError("Lista de destinatários vazia")

    # Corpo do email personalizado
    recipient_names = ", ".join([r.get("name", "você") for r in recipients])
    body = f"""
    <html>
    <body>
        <h2>Seu PDF foi gerado com sucesso!</h2>
        <p>Olá {recipient_names},</p>
        <p>Segue em anexo o arquivo PDF solicitado{f" para {company_name}" if company_name else ""}.</p>
        <hr>
        <p><small>Gerado automaticamente por HTML Slides to PDF API</small></p>
    </body>
    </html>
    """
    msg.attach(MIMEText(body, "html"))

    # Anexa o PDF
    with open(pdf_path, "rb") as f:
        part = MIMEApplication(f.read(), Name=Path(pdf_path).name)
        part["Content-Disposition"] = f'attachment; filename="{Path(pdf_path).name}"'
        msg.attach(part)

    # Envia o email
    try:
        with smtplib.SMTP(smtp_server, smtp_port) as server:
            server.starttls()  # Segurança
            server.login(smtp_user, smtp_password)

            # Extrai todos os emails
            all_emails = [r.get("email") for r in recipients]

            # Envia para todos os destinatários (usando BCC para os extras)
            if len(recipients) == 1:
                server.sendmail(smtp_user, all_emails, msg.as_string())
            else:
                # Para múltiplos destinatários, usa BCC
                msg["Bcc"] = ", ".join(all_emails[1:])
                server.sendmail(smtp_user, all_emails, msg.as_string())

        print(f"✅ Email enviado com sucesso para {len(all_emails)} destinatário(s)")
        return True

    except Exception as e:
        print(f"❌ Erro ao enviar email: {e}")
        raise e


class APIHandler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        # CORS headers
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Expose-Headers", "*")
        self.send_header("Access-Control-Max-Age", "86400")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.end_headers()

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()

        response = {
            "message": "HTML Slides to PDF API",
            "endpoint": "POST /generate-pdf - Convert HTML or URL to PDF",
        }
        self.wfile.write(json.dumps(response).encode())

    def do_GET(self):
        # Endpoint de download para SSE
        if self.path.startswith("/download/"):
            filename = self.path.replace("/download/", "")
            pdf_path = f"temp_{filename}"

            if not Path(pdf_path).exists():
                self.send_response(404)
                self.end_headers()
                self.wfile.write(json.dumps({"error": "File not found"}).encode())
                return

            with open(pdf_path, "rb") as f:
                self.send_response(200)
                self.send_header("Content-Type", "application/pdf")
                self.send_header(
                    "Content-Disposition", f'attachment; filename="{filename}"'
                )
                self.end_headers()
                self.wfile.write(f.read())

            # Remove após download
            Path(pdf_path).unlink(missing_ok=True)
            return

        # Endpoint GET padrão
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()

        response = {
            "message": "HTML Slides to PDF API",
            "endpoints": {
                "POST /generate-pdf": "Generate PDF and return as download or send via email",
                "POST /generate-pdf-stream": "Generate PDF with SSE progress updates",
                "GET /download/{filename}": "Download generated PDF (for SSE mode)"
            },
        }
        self.wfile.write(json.dumps(response).encode())

    def do_POST(self):
        content_length = int(self.headers["Content-Length"])
        post_data = self.rfile.read(content_length)

        try:
            data = json.loads(post_data.decode("utf-8"))
        except:
            self.send_response(400)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"error": "Invalid JSON"}).encode())
            return

        if self.path == "/generate-pdf":
            self.handle_generate_pdf(data)
        else:
            self.send_error(404)

    def handle_generate_pdf(self, data):
        try:
            # Parâmetros obrigatórios
            url = data.get("url")
            total_slides = data.get("totalSlides")

            # Parâmetros opcionais
            analysis_id = data.get("analysisId")  # ID da análise no Supabase
            company_name = data.get("companyName", "")
            email_recipients = data.get("emailRecipients", [])  # Lista de {email, name}
            output_filename = data.get("output_filename", f"slides_{uuid.uuid4()}.pdf")

            # Credenciais Supabase (podem vir do request ou das env vars)
            supabase_url = data.get("supabaseUrl")
            supabase_key = data.get("supabaseKey")

            if not url:
                raise ValueError("Deve fornecer 'url'")

            if not total_slides:
                raise ValueError("Deve fornecer 'totalSlides'")

            # Atualiza status inicial
            if analysis_id:
                update_analysis_status(
                    analysis_id,
                    step="preparing",
                    progress=0,
                    message="Preparando slides...",
                    supabase_url=supabase_url,
                    supabase_key=supabase_key
                )

            # Gera o PDF com callback de progresso
            asyncio.run(
                self.convert_multiple_urls_to_pdf_with_progress(
                    url, total_slides, output_filename,
                    analysis_id=analysis_id,
                    supabase_url=supabase_url,
                    supabase_key=supabase_key
                )
            )

            pdf_path = f"temp_{output_filename}"

            # Se veio lista de emails, envia por email
            if email_recipients and len(email_recipients) > 0:
                if analysis_id:
                    update_analysis_status(
                        analysis_id,
                        step="sending_email",
                        progress=90,
                        message="Enviando emails...",
                        supabase_url=supabase_url,
                        supabase_key=supabase_key
                    )

                # Envia email
                send_email_with_pdf(pdf_path, email_recipients, company_name)

                # Atualiza status como completo
                if analysis_id:
                    update_analysis_status(
                        analysis_id,
                        step="completed",
                        progress=100,
                        message=f"Emails enviados para {len(email_recipients)} destinatário(s)!",
                        supabase_url=supabase_url,
                        supabase_key=supabase_key
                    )

                # Retorna JSON de sucesso
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                response = {
                    "success": True,
                    "message": f"PDF enviado com sucesso para {len(email_recipients)} email(s)",
                    "filename": output_filename,
                    "recipients": [r.get("email") for r in email_recipients]
                }
                self.wfile.write(json.dumps(response).encode())

                # Remove o PDF temporário
                Path(pdf_path).unlink(missing_ok=True)
            else:
                # Modo download
                download_url = f"/download/{output_filename}"

                # Atualiza status como completo
                if analysis_id:
                    update_analysis_status(
                        analysis_id,
                        step="downloading",
                        progress=95,
                        message="Baixando arquivo...",
                        supabase_url=supabase_url,
                        supabase_key=supabase_key
                    )

                # Retorna JSON com URL de download
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                response = {
                    "success": True,
                    "message": "PDF gerado com sucesso!",
                    "filename": output_filename,
                    "download_url": download_url
                }
                self.wfile.write(json.dumps(response).encode())

                # Marca como completo após enviar resposta
                if analysis_id:
                    update_analysis_status(
                        analysis_id,
                        step="completed",
                        progress=100,
                        message="PDF gerado com sucesso!",
                        supabase_url=supabase_url,
                        supabase_key=supabase_key
                    )

                # NOTA: O PDF não é removido aqui pois o front vai fazer download

        except Exception as e:
            # Atualiza status como erro
            if 'analysis_id' in locals() and analysis_id:
                update_analysis_status(
                    analysis_id,
                    step="error",
                    progress=0,
                    message=str(e),
                    supabase_url=data.get("supabaseUrl") if 'data' in locals() else None,
                    supabase_key=data.get("supabaseKey") if 'data' in locals() else None
                )

            self.send_response(500)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"error": str(e)}).encode())

    async def convert_multiple_urls_to_pdf_with_progress(
        self, base_url, total_slides, output_filename, analysis_id=None, supabase_url=None, supabase_key=None
    ):
        """Versão com callback de progresso"""
        async with async_playwright() as p:
            # Otimizações para velocidade
            browser = await p.chromium.launch(
                args=[
                    '--disable-dev-shm-usage',
                    '--disable-gpu',
                    '--no-sandbox',
                    '--disable-setuid-sandbox',
                    '--disable-web-security',
                ]
            )
            page = await browser.new_page()

            # Configura viewport
            slide_width = 1280
            slide_height = 750
            await page.set_viewport_size({"width": slide_width, "height": slide_height})

            temp_dir = Path(tempfile.gettempdir()) / f"slides_{uuid.uuid4()}"
            temp_dir.mkdir(parents=True, exist_ok=True)

            slide_files = []

            for i in range(1, total_slides + 1):
                url = f"{base_url}/{i}"

                try:
                    # Atualiza progresso no Supabase
                    if analysis_id:
                        progress_percent = int((i / total_slides) * 100)
                        update_analysis_status(
                            analysis_id,
                            step="generating",
                            progress=progress_percent,
                            message=f"Gerando slide {i}/{total_slides}...",
                            supabase_url=supabase_url,
                            supabase_key=supabase_key
                        )

                    print(f"Carregando: {url}")

                    import time
                    start = time.time()

                    await page.goto(url, timeout=60000, wait_until="load")
                    print(f"  - goto levou: {time.time() - start:.2f}s")

                    # DEBUG: Mostra o que está na página
                    page_text = await page.evaluate("() => document.body.innerText")
                    print(f"  - Texto na página (primeiros 200 chars): {page_text[:200]}")

                    # Espera o conteúdo carregar completamente
                    await page.wait_for_timeout(3000)

                    # Verifica se ainda tem "carregando"
                    for attempt in range(30):
                        content_check = await page.evaluate(
                            """() => {
                            const printable = document.querySelector('.printable');
                            if (!printable) return { found: false };

                            const text = printable.innerText.trim();
                            const hasLoading = text.toLowerCase().includes('carregando') ||
                                             text.toLowerCase().includes('loading');

                            return {
                                found: true,
                                textLength: text.length,
                                hasLoading: hasLoading,
                                preview: text.substring(0, 100)
                            };
                        }"""
                        )

                        if content_check.get('found'):
                            if not content_check.get('hasLoading') and content_check.get('textLength', 0) > 50:
                                print(f"  - Conteúdo pronto! ({time.time() - start:.2f}s)")
                                break
                            else:
                                print(f"  - Tentativa {attempt + 1}: ainda carregando")

                        await page.wait_for_timeout(1000)

                    # Captura PDF
                    temp_path = temp_dir / f"slide_{i}.pdf"

                    start = time.time()
                    result = await page.evaluate(
                        """() => {
                        // Remove badge do Lovable
                        const lovableBadge = document.getElementById('lovable-badge');
                        if (lovableBadge) {
                            lovableBadge.remove();
                        }

                        const printable = document.querySelector('.printable');
                        if (!printable) {
                            return { success: false, error: 'No .printable found' };
                        }

                        // Remove classes de estilo
                        printable.classList.remove('overflow-hidden',
                            'rounded-2xl', 'shadow-2xl', 'rounded-xl',
                            'shadow-xl', 'rounded', 'shadow', 'p-4', 'p-6', 'p-8');

                        // Reset completo de estilos
                        printable.style.margin = '0';
                        printable.style.padding = '0';
                        printable.style.border = 'none';
                        printable.style.boxShadow = 'none';
                        printable.style.overflow = 'hidden';
                        printable.style.width = '100vw';
                        printable.style.height = '100vh';
                        printable.style.display = 'flex';
                        printable.style.flexDirection = 'column';

                        // Também limpa o body e html
                        document.body.style.margin = '0';
                        document.body.style.padding = '0';
                        document.body.style.overflow = 'hidden';
                        document.body.style.width = '100vw';
                        document.body.style.height = '100vh';
                        document.documentElement.style.margin = '0';
                        document.documentElement.style.padding = '0';
                        document.documentElement.style.overflow = 'hidden';

                        return { success: true };
                    }"""
                    )
                    print(f"  - evaluate levou: {time.time() - start:.2f}s")

                    start = time.time()
                    await page.pdf(
                        path=str(temp_path),
                        width=f"{slide_width}px",
                        height=f"{slide_height}px",
                        print_background=True,
                        prefer_css_page_size=False,
                        page_ranges="1",
                        margin={
                            "top": "0px",
                            "right": "0px",
                            "bottom": "0px",
                            "left": "0px",
                        },
                    )
                    print(f"  - PDF gerado em: {time.time() - start:.2f}s")

                    slide_files.append(temp_path)

                    # Atualiza progresso após concluir o slide
                    if analysis_id:
                        progress_percent = int((i / total_slides) * 100)
                        update_analysis_status(
                            analysis_id,
                            step="generating",
                            progress=progress_percent,
                            message=f"Slide {i}/{total_slides} concluído",
                            supabase_url=supabase_url,
                            supabase_key=supabase_key
                        )

                except Exception as e:
                    print(f"Erro na página {i}: {e}")
                    if analysis_id:
                        update_analysis_status(
                            analysis_id,
                            step="error",
                            progress=0,
                            message=f"Erro no slide {i}: {e}",
                            supabase_url=supabase_url,
                            supabase_key=supabase_key
                        )
                    raise e

            await browser.close()

            # Mescla todos os PDFs
            output_path = f"temp_{output_filename}"
            merger = PdfMerger()
            for slide_file in sorted(slide_files):
                merger.append(str(slide_file))
            merger.write(output_path)
            merger.close()

            return output_filename

    async def convert_multiple_urls_to_pdf(
        self, base_url, total_slides, output_filename
    ):
        async with async_playwright() as p:
            # Otimizações para velocidade
            browser = await p.chromium.launch(
                args=[
                    '--disable-dev-shm-usage',
                    '--disable-gpu',
                    '--no-sandbox',
                    '--disable-setuid-sandbox',
                    '--disable-web-security',
                ]
            )
            page = await browser.new_page()

            # Configura viewport com margem de segurança para compensar cortes
            # e garantir que o conteúdo caiba em uma página
            slide_width = 1280  # 1230 + 50px margem
            slide_height = 750  # 692 + 58px margem
            await page.set_viewport_size({"width": slide_width, "height": slide_height})

            temp_dir = Path(tempfile.gettempdir()) / f"slides_{uuid.uuid4()}"
            temp_dir.mkdir(parents=True, exist_ok=True)

            slide_files = []

            for i in range(1, total_slides + 1):  # De 1 até totalSlides
                url = f"{base_url}/{i}"

                try:
                    print(f"Carregando: {url}")

                    # Debug com timestamps
                    import time

                    start = time.time()

                    # Tenta carregar a página com wait_until="load"
                    await page.goto(url, timeout=60000, wait_until="load")
                    print(f"  - goto levou: {time.time() - start:.2f}s")

                    # DEBUG: Mostra o que está na página
                    page_text = await page.evaluate("() => document.body.innerText")
                    print(f"  - Texto na página (primeiros 200 chars): {page_text[:200]}")

                    # Espera o .printable ter conteúdo de verdade
                    print(f"  - Aguardando conteúdo do .printable...")
                    start_wait = time.time()

                    for attempt in range(30):  # 30 tentativas (30 segundos max)
                        content_check = await page.evaluate(
                            """() => {
                            const printable = document.querySelector('.printable');
                            if (!printable) return { found: false };

                            const text = printable.innerText.trim();
                            const hasLoading = text.toLowerCase().includes('carregando') ||
                                             text.toLowerCase().includes('loading');

                            return {
                                found: true,
                                textLength: text.length,
                                hasLoading: hasLoading,
                                preview: text.substring(0, 100)
                            };
                        }"""
                        )

                        if content_check.get('found'):
                            if not content_check.get('hasLoading') and content_check.get('textLength', 0) > 50:
                                print(f"  - Conteúdo pronto! ({time.time() - start_wait:.2f}s)")
                                print(f"  - Preview: {content_check.get('preview', '')}")
                                break
                            else:
                                print(f"  - Tentativa {attempt + 1}: ainda carregando (length={content_check.get('textLength', 0)}, hasLoading={content_check.get('hasLoading')})")

                        await page.wait_for_timeout(1000)

                    # Captura PDF
                    temp_path = temp_dir / f"slide_{i}.pdf"

                    start = time.time()
                    result = await page.evaluate(
                        """() => {
                        // Remove badge do Lovable
                        const lovableBadge = document.getElementById('lovable-badge');
                        if (lovableBadge) {
                            lovableBadge.remove();
                        }

                        const printable = document.querySelector('.printable');
                        if (!printable) {
                            return { success: false, error: 'No .printable found' };
                        }

                        // Remove classes de estilo
                        printable.classList.remove('overflow-hidden',
                            'rounded-2xl', 'shadow-2xl', 'rounded-xl',
                            'shadow-xl', 'rounded', 'shadow', 'p-4', 'p-6', 'p-8');

                        // Reset completo de estilos
                        printable.style.margin = '0';
                        printable.style.padding = '0';
                        printable.style.border = 'none';
                        printable.style.boxShadow = 'none';
                        printable.style.overflow = 'hidden';
                        printable.style.width = '100vw';
                        printable.style.height = '100vh';
                        printable.style.display = 'flex';
                        printable.style.flexDirection = 'column';

                        // Também limpa o body e html
                        document.body.style.margin = '0';
                        document.body.style.padding = '0';
                        document.body.style.overflow = 'hidden';
                        document.body.style.width = '100vw';
                        document.body.style.height = '100vh';
                        document.documentElement.style.margin = '0';
                        document.documentElement.style.padding = '0';
                        document.documentElement.style.overflow = 'hidden';

                        return { success: true };
                    }"""
                    )
                    print(f"  - evaluate levou: {time.time() - start:.2f}s")

                    start = time.time()
                    await page.pdf(
                        path=str(temp_path),
                        width=f"{slide_width}px",
                        height=f"{slide_height}px",
                        print_background=True,
                        prefer_css_page_size=False,
                        page_ranges="1",  # Apenas primeira página
                        margin={
                            "top": "0px",
                            "right": "0px",
                            "bottom": "0px",
                            "left": "0px",
                        },
                    )
                    print(f"  - PDF gerado em: {time.time() - start:.2f}s")

                    slide_files.append(temp_path)
                    print(f"Página {i}/{total_slides} gerada")

                except Exception as e:
                    print(f"Erro na página {i}: {e}")
                    raise e

            await browser.close()

            # Mescla todos os PDFs
            output_path = f"temp_{output_filename}"
            merger = PdfMerger()
            for slide_file in sorted(slide_files):
                merger.append(str(slide_file))
            merger.write(output_path)
            merger.close()


def run_server():
    PORT = 3000

    with socketserver.TCPServer(("", PORT), APIHandler) as httpd:
        print(f"✅ API rodando em http://localhost:{PORT}")
        print("\n📌 Endpoint:")
        print("  POST /generate-pdf              - Gerar PDF")
        print("      - stream: true              → Com progresso SSE")
        print("      - stream: false (padrão)    → Retorno direto")
        print("\n  GET  /download/{filename}       - Baixar PDF (modo SSE)")
        print("\n📧 Envio automático de email:")
        print("  Inclua 'emailRecipients' para enviar por email")
        print("\nCtrl+C para parar")

        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n\n👋 Servidor parado")


if __name__ == "__main__":
    run_server()
