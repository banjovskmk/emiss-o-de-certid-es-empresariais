"""Integração real: TJBA — Certidão Judicial de 1º Grau."""
from __future__ import annotations

import json
import urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

from core.download_manager import unique_path, validate_file
from core.errors import IntegrationError, ManualActionRequired, TransientError
from core.models import ServiceResult, Status
from core.validators import clean_cnpj
from integrations.base import BaseIntegration, RunContext
from integrations.browser_utils import (check_for_captcha, close_browser_safely, create_browser_context,
                                         describe_browser_state, pause_for_captcha, save_page_as_pdf,
                                         save_page_debug)


def _pagina_ativa(context, preferida=None):
    """Retorna a última página aberta do portal, inclusive se ele trocar de aba."""
    paginas = [p for p in context.pages if not p.is_closed()]
    if preferida is not None and preferida in paginas:
        return preferida
    return paginas[-1] if paginas else None



def _pagina_com_impressao(context, preferida=None):
    """Prefere a aba mais recente que já exponha um controle de impressão."""
    paginas = [p for p in context.pages if not p.is_closed()]
    seletor = "input[value*='Imprimir'], button:has-text('Imprimir'), a:has-text('Imprimir')"
    for candidata in reversed(paginas):
        try:
            botao = candidata.locator(seletor).first
            if botao.count() and botao.is_visible():
                return candidata
        except Exception:
            continue
    if preferida is not None and not preferida.is_closed():
        return preferida
    return paginas[-1] if paginas else None

def _qr_visivel(page) -> bool:
    """Detecta indicação textual ou elemento comum de QR Code no portal."""
    try:
        texto = page.locator("body").inner_text(timeout=2000).casefold()
        if any(t in texto for t in (
            "qr code", "código qr", "codigo qr", "leia o qr", "escaneie o qr",
            "validar qr", "validação por qr", "validacao por qr"
        )):
            return True
    except Exception:
        pass
    for seletor in (
        'img[alt*="qr" i]', 'img[src*="qr" i]',
        '[id*="qrcode" i]', '[class*="qrcode" i]',
        '[id*="qr-code" i]', '[class*="qr-code" i]',
    ):
        try:
            itens = page.locator(seletor)
            for i in range(min(itens.count(), 3)):
                if itens.nth(i).is_visible():
                    return True
        except Exception:
            continue
    return False


def _obter_dados_empresa(cnpj: str, extra: dict) -> tuple[str, str]:
    """Obtém Razão Social e Endereço a partir de extra ou via consulta automática pública."""
    razao = str(extra.get("razao_social", "")).strip()
    endereco = str(extra.get("endereco", "")).strip()
    if razao and endereco:
        return razao, endereco

    try:
        clean = clean_cnpj(cnpj)
        url = f"https://brasilapi.com.br/api/cnpj/v1/{clean}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=4) as resp:
            if resp.status == 200:
                data = json.loads(resp.read().decode("utf-8"))
                if not razao:
                    razao = (data.get("razao_social") or data.get("nome_fantasia") or "").strip()
                if not endereco:
                    logr = data.get("logradouro", "").strip()
                    num = str(data.get("numero", "")).strip()
                    bairro = data.get("bairro", "").strip()
                    municipio = data.get("municipio", "").strip()
                    uf = data.get("uf", "").strip()
                    end_parts = []
                    if logr:
                        end_parts.append(f"{logr}, {num}" if num else logr)
                    if bairro:
                        end_parts.append(bairro)
                    if municipio or uf:
                        end_parts.append(f"{municipio}/{uf}".strip("/"))
                    endereco = " - ".join(end_parts)
    except Exception:
        pass

    return razao, endereco


class TJBAPrimeiroGrauIntegration(BaseIntegration):
    simulated = False

    def execute(self, ctx: RunContext) -> ServiceResult:
        ctx.info("Acesso", "Acessando o Portal de Certidões do TJBA (1º Grau).")
        ctx.check_cancel()

        # Obter ou buscar dados complementares da empresa
        razao, endereco = _obter_dados_empresa(ctx.cnpj, ctx.extra)

        with sync_playwright() as p:
            browser, context = create_browser_context(p)
            try:
                page = context.new_page()
                page.set_default_timeout(25000)

                try:
                    page.goto("https://portalcertidoes.tjba.jus.br/#/primeirograu", wait_until="domcontentloaded")
                    page.locator("#radioJuridica, input[value='J'], label:has-text('Jurídica')").first.wait_for(
                        state="visible", timeout=20000
                    )
                except Exception as exc:
                    raise TransientError(f"Não foi possível abrir o formulário do TJBA 1º Grau: {exc}")

                ctx.check_cancel()

                # Etapa 1: Selecionar Pessoa Jurídica e Modelo
                ctx.info("Formulário", "Selecionando Pessoa Jurídica e Modelo da certidão.")
                radio_jur = page.locator("#radioJuridica, input[value='J'], label:has-text('Jurídica')").first
                radio_jur.click()
                page.wait_for_timeout(500)

                modelo = page.locator("#selectModelo")
                if modelo.count():
                    try:
                        modelo.select_option("4")
                    except Exception:
                        pass

                page.wait_for_timeout(500)
                btn_avancar1 = page.locator(
                    "input[type='submit'][value*='Avançar'], input[value*='Avançar'], button:has-text('Avançar')"
                ).first
                btn_avancar1.click()
                page.wait_for_timeout(1500)
                ctx.check_cancel()

                # Etapa 2: Preenchimento de dados
                ctx.info("Preenchimento", "Preenchendo formulário cadastral do TJBA.")
                inp_cnpj = page.locator("#cnpj").or_(page.locator("input[name*='cnpj' i]")).first
                inp_cnpj.wait_for(state="visible", timeout=15000)
                inp_cnpj.fill(clean_cnpj(ctx.cnpj))

                inp_razao = page.locator("#razaoSocial").or_(page.locator("input[name*='razao' i]")).first
                inp_end = page.locator("#endereco").or_(page.locator("input[name*='endereco' i]")).first

                if razao and inp_razao.count():
                    inp_razao.fill(razao)
                if endereco and inp_end.count():
                    inp_end.fill(endereco)

                # Se faltar algum dado complementar, manter a janela aberta para o usuário preencher
                if not razao or not endereco:
                    ctx.warn("Dados", "Razão Social ou Endereço precisam de confirmação no portal.")
                    ctx.request_manual_action(
                        "O portal TJBA 1º Grau requer Razão Social e Endereço Completo. "
                        "Confira ou preencha esses campos diretamente na janela aberta do navegador e depois clique "
                        "em 'Concluir e continuar' para prosseguir com a emissão."
                    )

                # Checagem de captcha após a ação manual.
                pause_for_captcha(ctx, page, "TJBA — 1º Grau")
                ctx.check_cancel()

                # A janela do portal precisa continuar aberta após a confirmação
                # manual. Se foi fechada, emitir um erro claro em vez de tentar clicar
                # em um locator ligado a uma página encerrada.
                if page.is_closed():
                    estado = describe_browser_state(browser, context, page)
                    raise IntegrationError(
                        "A página do TJBA foi fechada durante a confirmação manual. "
                        "Mantenha a janela do portal aberta e clique em 'Concluir e continuar' "
                        f"somente depois de preencher os dados. Estado: {estado}"
                    )

                # Clicar em Avançar na etapa 2. Alguns formulários usam input sem
                # type=submit, por isso o seletor também contempla input[value].
                btn_avancar2 = page.locator(
                    "input[type='submit'][value*='Avançar'], input[value*='Avançar'], "
                    "button:has-text('Avançar')"
                ).first
                paginas_antes = list(context.pages)
                try:
                    btn_avancar2.wait_for(state="visible", timeout=12000)
                    btn_avancar2.click()
                except Exception as exc:
                    estado = describe_browser_state(browser, context, page)
                    acoes_visiveis = []
                    campos_invalidos = []
                    try:
                        controles = page.locator("button, input[type='submit'], input[type='button']")
                        for indice in range(min(controles.count(), 30)):
                            controle = controles.nth(indice)
                            if controle.is_visible():
                                rotulo = (
                                    controle.inner_text(timeout=500).strip()
                                    or controle.get_attribute("value")
                                    or controle.get_attribute("aria-label")
                                    or controle.get_attribute("title")
                                    or controle.get_attribute("id")
                                    or controle.get_attribute("name")
                                    or "controle sem rótulo"
                                )
                                acoes_visiveis.append(rotulo)
                    except Exception:
                        pass
                    try:
                        invalidos = page.locator("input:invalid, select:invalid, textarea:invalid")
                        for indice in range(min(invalidos.count(), 20)):
                            item = invalidos.nth(indice)
                            campos_invalidos.append({
                                "id": item.get_attribute("id"),
                                "name": item.get_attribute("name"),
                                "validation": item.evaluate("(el) => el.validationMessage"),
                            })
                    except Exception:
                        pass
                    debug_path = save_page_debug(
                        page, ctx.run_dir / f"diagnostico_tjba_1grau_{clean_cnpj(ctx.cnpj)}"
                    )
                    raise IntegrationError(
                        "O TJBA não apresentou um botão 'Avançar' visível após o preenchimento. "
                        f"Estado: {estado}. Ações visíveis: {acoes_visiveis}. "
                        f"Campos obrigatórios inválidos: {campos_invalidos}. Diagnóstico local: {debug_path}"
                    ) from exc

                # O portal pode abrir a validação/resultado em outra aba e encerrar
                # a anterior. Aguarda a transição e escolhe uma página ainda ativa.
                try:
                    page.wait_for_timeout(2500)
                except Exception:
                    pass
                novas_paginas = [
                    p for p in context.pages
                    if p not in paginas_antes and not p.is_closed()
                ]
                if novas_paginas:
                    page = novas_paginas[-1]
                else:
                    page = _pagina_ativa(context, page)
                if page is None:
                    estado = describe_browser_state(browser, context, page)
                    raise IntegrationError(
                        "O portal do TJBA encerrou a página após avançar e não deixou outra aba ativa. "
                        f"Estado: {estado}"
                    )
                page.set_default_timeout(25000)

                # QR Code não é detectado pelos seletores usuais de CAPTCHA.
                # Quando exibido, pedir ao usuário a leitura/validação no celular.
                if _qr_visivel(page):
                    ctx.warn("Verificação", "Validação por QR Code detectada no portal do TJBA.")
                    paginas_antes_qr = list(context.pages)
                    ctx.request_manual_action(
                        "O TJBA apresentou uma validação por QR Code. Leia/valide o código pelo celular, "
                        "aguarde o portal confirmar a validação e só então clique em 'Concluir e continuar'."
                    )
                    novas_paginas_qr = [
                        p for p in context.pages
                        if p not in paginas_antes_qr and not p.is_closed()
                    ]
                    page = novas_paginas_qr[-1] if novas_paginas_qr else _pagina_ativa(context, page)
                    if page is None:
                        raise IntegrationError(
                            "A página do TJBA foi encerrada durante a validação por QR Code."
                        )

                pause_for_captcha(ctx, page, "TJBA — 1º Grau")
                page = _pagina_ativa(context, page)
                if page is None:
                    raise IntegrationError("O TJBA encerrou a página após a validação manual.")
                ctx.check_cancel()

                # Etapa 3: Obter Certidão
                ctx.info("Emissão", "Aguardando geração do documento pelo TJBA.")
                path = unique_path(ctx.run_dir, f"certidao_tjba_1grau_{clean_cnpj(ctx.cnpj)}.pdf")
                downloaded = False

                btn_imprimir = page.locator(
                    "input[value*='Imprimir'], button:has-text('Imprimir'), a:has-text('Imprimir')"
                ).first

                try:
                    btn_imprimir.wait_for(state="visible", timeout=15000)
                except PlaywrightTimeoutError:
                    pagina_substituta = _pagina_com_impressao(context, page)
                    if pagina_substituta is not None and pagina_substituta is not page:
                        page = pagina_substituta
                        page.set_default_timeout(25000)
                        btn_imprimir = page.locator(
                            "input[value*='Imprimir'], button:has-text('Imprimir'), a:has-text('Imprimir')"
                        ).first
                        btn_imprimir.wait_for(state="visible", timeout=10000)
                    elif page.is_closed():
                        raise IntegrationError(
                            "O TJBA encerrou a aba depois de gerar/validar a certidão e não deixou "
                            "outra página ativa para imprimir."
                        ) from None
                try:
                    with page.expect_download(timeout=8000) as info:
                        btn_imprimir.click()
                    info.value.save_as(str(path))
                    downloaded = True
                except Exception:
                    pass

                if not downloaded:
                    page.wait_for_timeout(2000)
                    content = page.content().lower()
                    if not any(t in content for t in ("certidão", "certidao", "primeiro grau", "falência", "falencia", "resultado")):
                        raise IntegrationError("O TJBA não apresentou uma certidão válida após avançar; PDF não gerado.")
                    save_page_as_pdf(page, path)

                ok, reason = validate_file(str(path))
                if not ok:
                    raise IntegrationError(f"PDF do TJBA inválido: {reason}")

                return self.result(
                    Status.DOCUMENTO_EMITIDO,
                    "Certidão Judicial de 1º Grau do TJBA emitida e salva com sucesso.",
                    document_path=str(path),
                    official_document=True,
                )

            finally:
                close_browser_safely(browser, context, ctx, "TJBA 1º Grau")
