"""DIAN document download agent using Claude Computer Use + Playwright."""

from __future__ import annotations

import asyncio
import base64
import os
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import anthropic
from playwright.async_api import Browser, Page, async_playwright

from app.config import settings

DIAN_PORTAL_URL = "https://muisca.dian.gov.co/WebArquitectura/DefLoginOld.faces"

SYSTEM_PROMPT = """Eres un agente automatizado que navega el portal de la DIAN (Direccion de Impuestos y Aduanas Nacionales de Colombia).
Tu objetivo es iniciar sesion con las credenciales proporcionadas y descargar el documento solicitado.

Instrucciones generales:
- Siempre toma un screenshot antes y despues de cada accion para verificar el resultado.
- Navega paso a paso, esperando que cada pagina cargue completamente.
- Si ves un captcha o verificacion adicional, reportalo al usuario.
- Si encuentras un error o la pagina no responde, intentalo una vez mas antes de reportar el fallo.
- Cuando descargues un archivo, usa el bash tool para verificar que existe en la carpeta de descargas.
- No cierres el navegador hasta que hayas confirmado la descarga del archivo.

Pasos generales para la DIAN:
1. Navegar al portal MUISCA de la DIAN.
2. Seleccionar tipo de documento (Cedula de Ciudadania) e ingresar el numero.
3. Ingresar la contraseña.
4. Navegar al menu correspondiente segun el documento solicitado.
5. Descargar el documento en formato PDF.
6. Verificar que el archivo fue descargado correctamente.
"""

TASK_PROMPTS = {
    "rut": (
        "Necesito descargar el RUT (Registro Unico Tributario) del contribuyente.\n"
        "Despues de iniciar sesion, busca la opcion de 'Registro Unico Tributario' o 'RUT' "
        "en el menu. Descarga la copia del RUT en PDF."
    ),
    "iva": (
        "Necesito descargar la declaracion de IVA del contribuyente para el periodo: {periodo}.\n"
        "Despues de iniciar sesion, busca 'Declaraciones' > 'IVA' en el menu. "
        "Selecciona el periodo indicado y descarga la declaracion en PDF."
    ),
    "renta": (
        "Necesito descargar la declaracion de Renta del contribuyente para el año: {periodo}.\n"
        "Despues de iniciar sesion, busca 'Declaraciones' > 'Renta' en el menu. "
        "Selecciona el año indicado y descarga la declaracion en PDF."
    ),
    "otro": (
        "Necesito descargar el siguiente documento de la DIAN: {descripcion}\n"
        "Despues de iniciar sesion, navega al area correspondiente y descarga el documento."
    ),
}


@dataclass
class DianTaskResult:
    success: bool
    message: str
    file_name: str | None = None
    file_base64: str | None = None
    steps_taken: int = 0
    screenshots: list[str] = field(default_factory=list)


async def _take_screenshot(page: Page) -> str:
    """Take a screenshot and return it as base64 PNG."""
    screenshot_bytes = await page.screenshot(type="png")
    return base64.b64encode(screenshot_bytes).decode()


async def _execute_computer_action(page: Page, action: dict) -> str | None:
    """Execute a Computer Use action on the Playwright page.

    Returns a base64 screenshot after the action, or an error message.
    """
    action_type = action.get("action")

    try:
        if action_type == "screenshot":
            return await _take_screenshot(page)

        elif action_type == "left_click":
            x, y = action["coordinate"]
            await page.mouse.click(x, y)
            await asyncio.sleep(0.5)

        elif action_type == "double_click":
            x, y = action["coordinate"]
            await page.mouse.dblclick(x, y)
            await asyncio.sleep(0.5)

        elif action_type == "right_click":
            x, y = action["coordinate"]
            await page.mouse.click(x, y, button="right")
            await asyncio.sleep(0.5)

        elif action_type == "type":
            await page.keyboard.type(action["text"], delay=50)
            await asyncio.sleep(0.3)

        elif action_type == "key":
            await page.keyboard.press(action["text"])
            await asyncio.sleep(0.3)

        elif action_type == "scroll":
            x, y = action.get("coordinate", [512, 384])
            direction = action.get("scroll_direction", "down")
            amount = action.get("scroll_amount", 3)
            delta = amount * 100 if direction == "down" else -(amount * 100)
            await page.mouse.wheel(0, delta)
            await asyncio.sleep(0.5)

        elif action_type == "drag":
            start = action["start_coordinate"]
            end = action["coordinate"]
            await page.mouse.move(start[0], start[1])
            await page.mouse.down()
            await page.mouse.move(end[0], end[1])
            await page.mouse.up()
            await asyncio.sleep(0.5)

        else:
            return None

        # Return screenshot after action
        return await _take_screenshot(page)

    except Exception as e:
        return None


async def _execute_bash(command: str, downloads_dir: str) -> str:
    """Execute a bash command in the context of the downloads directory."""
    proc = await asyncio.create_subprocess_shell(
        command,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=downloads_dir,
    )
    stdout, stderr = await proc.communicate()
    output = stdout.decode() if stdout else ""
    if stderr:
        output += f"\nSTDERR: {stderr.decode()}"
    return output.strip()


async def run_dian_task(
    cedula: str,
    password: str,
    task_type: str,
    periodo: str | None = None,
    descripcion: str | None = None,
    max_iterations: int = 25,
) -> DianTaskResult:
    """Run a DIAN document download task using Claude Computer Use.

    Args:
        cedula: Client's cedula number for DIAN login.
        password: Client's DIAN password (decrypted).
        task_type: One of "rut", "iva", "renta", "otro".
        periodo: Period for IVA/Renta declarations (e.g. "2024", "2024-01").
        descripcion: Free-text description for "otro" task type.
        max_iterations: Maximum number of agent loop iterations.

    Returns:
        DianTaskResult with downloaded file or error info.
    """
    session_id = str(uuid.uuid4())[:8]
    downloads_dir = os.path.join(settings.downloads_dir, f"session_{session_id}")
    os.makedirs(downloads_dir, exist_ok=True)

    # Build task prompt
    task_prompt = TASK_PROMPTS.get(task_type, TASK_PROMPTS["otro"])
    task_prompt = task_prompt.format(
        periodo=periodo or "no especificado",
        descripcion=descripcion or "documento general",
    )

    user_prompt = (
        f"Credenciales DIAN:\n"
        f"- Tipo de documento: Cedula de Ciudadania\n"
        f"- Numero de cedula: {cedula}\n"
        f"- Contraseña: {password}\n\n"
        f"Tarea: {task_prompt}\n\n"
        f"La carpeta de descargas es: {downloads_dir}\n"
        f"El navegador ya esta abierto en la pagina de la DIAN. "
        f"Primero toma un screenshot para ver el estado actual de la pagina."
    )

    client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)

    # Launch browser
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context(
            viewport={"width": 1024, "height": 768},
            accept_downloads=True,
        )
        # Set download path
        page = await context.new_page()

        # Navigate to DIAN portal
        try:
            await page.goto(DIAN_PORTAL_URL, timeout=30000)
            await asyncio.sleep(2)
        except Exception:
            pass  # Page may have slow loading; continue anyway

        # Initial screenshot
        initial_screenshot = await _take_screenshot(page)

        messages: list[dict] = [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": "image/png",
                            "data": initial_screenshot,
                        },
                    },
                    {"type": "text", "text": user_prompt},
                ],
            }
        ]

        tools = [
            {
                "type": "computer_20251124",
                "name": "computer",
                "display_width_px": 1024,
                "display_height_px": 768,
            },
            {
                "type": "bash_20250124",
                "name": "bash",
            },
        ]

        steps = 0
        screenshots: list[str] = [initial_screenshot]
        final_message = ""

        for _ in range(max_iterations):
            try:
                response = await client.beta.messages.create(
                    model="claude-sonnet-4-6",
                    max_tokens=4096,
                    system=SYSTEM_PROMPT,
                    messages=messages,
                    tools=tools,
                    betas=["computer-use-2025-11-24"],
                )
            except Exception as e:
                return DianTaskResult(
                    success=False,
                    message=f"Error al comunicarse con Claude: {str(e)}",
                    steps_taken=steps,
                    screenshots=screenshots[-3:],
                )

            # Add assistant response to conversation
            messages.append({"role": "assistant", "content": response.content})

            # Check if Claude is done (no tool use)
            tool_uses = [b for b in response.content if b.type == "tool_use"]
            if not tool_uses:
                # Extract final text message
                for block in response.content:
                    if hasattr(block, "text"):
                        final_message = block.text
                break

            # Process each tool use
            tool_results = []
            for block in response.content:
                if block.type != "tool_use":
                    continue

                steps += 1

                if block.name == "computer":
                    screenshot_b64 = await _execute_computer_action(page, block.input)
                    if screenshot_b64:
                        screenshots.append(screenshot_b64)
                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": [
                                {
                                    "type": "image",
                                    "source": {
                                        "type": "base64",
                                        "media_type": "image/png",
                                        "data": screenshot_b64,
                                    },
                                }
                            ],
                        })
                    else:
                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": "Accion ejecutada. Toma un screenshot para verificar.",
                        })

                elif block.name == "bash":
                    command = block.input.get("command", "")
                    output = await _execute_bash(command, downloads_dir)
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": output or "(sin salida)",
                    })

            messages.append({"role": "user", "content": tool_results})

        # Check for downloaded files
        downloaded_files = []
        for f in Path(downloads_dir).iterdir():
            if f.is_file():
                downloaded_files.append(f)

        await browser.close()

    if downloaded_files:
        # Return the most recently modified file
        latest_file = max(downloaded_files, key=lambda f: f.stat().st_mtime)
        file_bytes = latest_file.read_bytes()
        return DianTaskResult(
            success=True,
            message=final_message or f"Documento descargado: {latest_file.name}",
            file_name=latest_file.name,
            file_base64=base64.b64encode(file_bytes).decode(),
            steps_taken=steps,
            screenshots=screenshots[-3:],
        )

    return DianTaskResult(
        success=False,
        message=final_message or "No se pudo descargar el documento. Revisa los screenshots.",
        steps_taken=steps,
        screenshots=screenshots[-3:],
    )
