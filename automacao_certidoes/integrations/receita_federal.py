"""Integração real: Receita Federal — certidões federais."""
from __future__ import annotations
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError
from core.download_manager import unique_path, validate_file
from core.errors import IntegrationError, ManualActionRequired, TransientError
from core.models import Status
from core.validators import clean_cnpj, format_cnpj
from integrations.base import BaseIntegration, RunContext
from integrations.browser_utils import (check_for_captcha, create_browser_context, pause_for_captcha,
                                         save_page_debug)

class ReceitaFederalIntegration(BaseIntegration):
    simulated = False
    def execute(self, ctx: RunContext):
        ctx.info("Acesso", "Acessando o portal de certidões da Receita Federal.")
        ctx.check_cancel()
        with sync_playwright() as p:
            browser, context = create_browser_context(p)
            try:
                page = context.new_page(); page.set_default_timeout(25000)
                try:
                    page.goto(self.config.url, wait_until="domcontentloaded")
                    page.get_by_role("textbox", name="CNPJ").wait_for(state="visible", timeout=20000)
                except Exception as exc:
                    raise TransientError(f"Não foi possível abrir o formulário da Receita Federal: {exc}")
                ctx.info("Preenchimento", "Preenchendo o CNPJ no formulário da Receita Federal.")
                campo = page.get_by_role("textbox", name="CNPJ").first
                campo.fill(format_cnpj(ctx.cnpj))
                if clean_cnpj(campo.input_value()) != clean_cnpj(ctx.cnpj):
                    raise IntegrationError("O CNPJ preenchido pela página não corresponde ao informado; emissão interrompida para evitar consulta incorreta.")
                ctx.check_cancel()
                # Se houver CAPTCHA, pausa na interface e mantém esta mesma página aberta.
                pause_for_captcha(ctx, page, "Receita Federal")
                btn = page.get_by_role("button", name="Consultar Certidão")
                if awaitable_count(btn) == 0:
                    raise IntegrationError("Botão 'Consultar Certidão' não encontrado.")
                btn.first.click()
                ctx.info("Consulta", "Aguardando o resultado da consulta.")
                segunda_via = page.get_by_title("Segunda via").first
                try:
                    segunda_via.wait_for(state="visible", timeout=20000)
                except PlaywrightTimeoutError:
                    pause_for_captcha(ctx, page, "Receita Federal")
                
                ctx.check_cancel()
                path = unique_path(ctx.run_dir, f"certidao_receita_federal_{clean_cnpj(ctx.cnpj)}.pdf")

                # Se não houver certidão anterior para baixar, o portal atual também
                # oferece o caminho separado "Emitir Certidão". Voltar ao formulário
                # e tentar esse fluxo evita tratar ausência de 2ª via como erro final.
                if not segunda_via.count() or not segunda_via.is_visible():
                    ctx.warn(
                        "Consulta",
                        "A consulta de certidões anteriores não apresentou 'Segunda via'; tentando emissão atualizada."
                    )
                    try:
                        page.go_back(wait_until="domcontentloaded", timeout=12000)
                    except Exception:
                        page.goto(self.config.url, wait_until="domcontentloaded")
                    campo = page.get_by_role("textbox", name="CNPJ").first
                    campo.wait_for(state="visible", timeout=15000)
                    campo.fill(format_cnpj(ctx.cnpj))
                    if clean_cnpj(campo.input_value()) != clean_cnpj(ctx.cnpj):
                        raise IntegrationError("O CNPJ foi alterado ao retornar ao formulário da Receita Federal.")
                    pause_for_captcha(ctx, page, "Receita Federal")
                    emitir = page.get_by_role("button", name="Emitir Certidão", exact=True).first
                    try:
                        emitir.wait_for(state="visible", timeout=15000)
                    except PlaywrightTimeoutError:
                        texto = page.locator("body").inner_text(timeout=3000)
                        raise IntegrationError(
                            "A Receita Federal não apresentou 'Segunda via' nem o botão 'Emitir Certidão'. "
                            f"Trecho da página: {texto[:350]}"
                        ) from None
                    downloaded = False
                    try:
                        # O portal pode baixar diretamente ou abrir um aviso de certidão já válida.
                        with page.expect_download(timeout=7000) as info:
                            emitir.click()
                        info.value.save_as(str(path))
                        downloaded = True
                    except PlaywrightTimeoutError:
                        pass

                    if not downloaded:
                        aviso_valida = page.get_by_text("Certidão Válida Encontrada", exact=True).first
                        if aviso_valida.count() and aviso_valida.is_visible():
                            ctx.info(
                                "Certidão existente",
                                "A Receita Federal informou que já existe uma certidão válida; consultando a via disponível."
                            )
                            consultar_acoes = page.locator(
                                "button:has-text('Consultar Certidão'), a:has-text('Consultar Certidão')"
                            )
                            acao_consultar = None
                            for indice in range(consultar_acoes.count()):
                                candidata = consultar_acoes.nth(indice)
                                try:
                                    if candidata.is_visible():
                                        acao_consultar = candidata
                                except Exception:
                                    continue
                            if acao_consultar is None:
                                raise IntegrationError(
                                    "A Receita Federal informou que existe certidão válida, mas o botão "
                                    "'Consultar Certidão' do aviso não foi localizado."
                                )
                            acao_consultar.click()
                            segunda_via = page.get_by_title("Segunda via").first
                            try:
                                segunda_via.wait_for(state="visible", timeout=15000)
                            except PlaywrightTimeoutError:
                                texto = page.locator("body").inner_text(timeout=3000)
                                debug_path = save_page_debug(
                                    page, ctx.run_dir / f"diagnostico_receita_{clean_cnpj(ctx.cnpj)}"
                                )
                                raise IntegrationError(
                                    "A certidão válida foi localizada no aviso, mas a consulta não mostrou "
                                    "a ação 'Segunda via'. "
                                    f"Trecho da página: {texto[:500]}. Diagnóstico local: {debug_path}"
                                ) from None
                            try:
                                with page.expect_download(timeout=15000) as info:
                                    segunda_via.click()
                                info.value.save_as(str(path))
                                downloaded = True
                            except PlaywrightTimeoutError:
                                raise IntegrationError(
                                    "A Receita Federal mostrou 'Segunda via', mas não iniciou o download."
                                ) from None
                        else:
                            texto = page.locator("body").inner_text(timeout=3000)
                            debug_path = save_page_debug(
                                page, ctx.run_dir / f"diagnostico_receita_{clean_cnpj(ctx.cnpj)}"
                            )
                            raise IntegrationError(
                                "A opção 'Emitir Certidão' não iniciou download e o portal não apresentou "
                                "o aviso 'Certidão Válida Encontrada'. "
                                f"Trecho da página: {texto[:500]}. Diagnóstico local: {debug_path}"
                            ) from None
                else:
                    try:
                        with page.expect_download(timeout=20000) as info:
                            segunda_via.click()
                        info.value.save_as(str(path))
                    except PlaywrightTimeoutError:
                        raise IntegrationError(
                            "A opção 'Segunda via' foi encontrada, mas não iniciou download."
                        ) from None
                ok, reason = validate_file(str(path))
                if not ok: raise IntegrationError(f"PDF da Receita Federal inválido: {reason}")
                return self.result(Status.DOCUMENTO_EMITIDO, "Certidão da Receita Federal baixada do portal oficial.", document_path=str(path), official_document=True)
            finally:
                context.close(); browser.close()

def awaitable_count(locator):
    # Mantém a checagem síncrona explícita para a API sync do Playwright.
    return locator.count()
