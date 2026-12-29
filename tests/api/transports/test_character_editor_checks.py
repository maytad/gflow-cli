"""A local Chromium editor fixture, not a live Flow or image-generation test."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest

from gflow_cli.api.character import CharacterEditorPolicy
from gflow_cli.api.transports import migrated_character as editor
from gflow_cli.api.transports._character_editor_checks import verify_editor_text
from gflow_cli.errors import UiSelectorDriftError

if TYPE_CHECKING:
    from playwright.async_api import Page


_BOX = '<flow-character-prompt-box><div class="ProseMirror" contenteditable="true">'
_END = "</div></flow-character-prompt-box>"


async def test_editor_reads_blank_lines_and_unicode_without_normalization(page: Page) -> None:
    await page.set_content(
        _BOX + '<p>เสื้อ  สีครีม</p><p><br class="ProseMirror-trailingBreak"></p><p>É<br>é</p>' + _END
    )
    await verify_editor_text(page, editor.PROMPT_BOX, "เสื้อ  สีครีม\n\nÉ\ne\u0301")
    with pytest.raises(UiSelectorDriftError):
        await verify_editor_text(page, editor.PROMPT_BOX, "เสื้อ  สีครีม\n\nÉ\nÉ")


@pytest.mark.parametrize("duplicate", [True, False])
async def test_editor_rejects_ambiguous_boxes_and_opaque_nodes(page: Page, duplicate: bool) -> None:
    html = (_BOX + "<p>coat</p>" + _END) * 2 if duplicate else _BOX + "<p><em>coat</em></p>" + _END
    await page.set_content(html)
    with pytest.raises(UiSelectorDriftError):
        await verify_editor_text(page, editor.PROMPT_BOX, "coat")


@pytest.mark.parametrize("nano3", [True, False])
@pytest.mark.parametrize("drift", [True, False])
async def test_raw_click_waits_for_enablement_before_final_check(
    page: Page, monkeypatch: pytest.MonkeyPatch, drift: bool, nano3: bool
) -> None:
    await page.set_content(
        _BOX
        + "<p>template</p>"
        + _END
        + """
        <button id="model" aria-label="Select model family"
          onclick="menu.hidden=false">🍌 Nano Banana 3 arrow_drop_down</button>
        <div role="menu" id="menu" hidden>
          <button onclick="model.textContent=this.textContent;menu.hidden=true"
            >🍌 Nano Banana 2.1</button>
        </div>
        <flow-generate-icon-button>
          <button id="send" disabled onclick="window.sent=true">
            <mat-icon>arrow_forward</mat-icon>
          </button>
        </flow-generate-icon-button>
        <script>window.sent = false;</script>"""
    )
    await page.evaluate(
        """drift => {
      const box = document.querySelector('.ProseMirror');
      box.oninput = e => {
        if (e.inputType !== 'insertText') return;
        const p = document.createElement('p');
        p.textContent = box.textContent;
        box.replaceChildren(p);
        setTimeout(() => {
          if (drift) p.textContent = 'changed';
          document.getElementById('send').disabled = false;
        }, 200);
      };
    }""",
        drift,
    )

    async def local_click(_page: Any, _rpcids: Any, action: Any, **_: Any) -> dict[str, Any]:
        await action()
        return {}

    monkeypatch.setattr(editor, "_rpc_replies", local_click)
    policy = CharacterEditorPolicy(
        raw_body_prompt=True, require_nano2=not nano3, require_nano3=nano3
    )
    if drift:
        with pytest.raises(UiSelectorDriftError):
            await editor._generate(page, "ผ้ากันเปื้อน", (), policy=policy)  # noqa: SLF001
    else:
        await editor._generate(page, "ผ้ากันเปื้อน", (), policy=policy)  # noqa: SLF001
    assert await page.evaluate("window.sent") is not drift
    expected = "🍌 Nano Banana 3 arrow_drop_down" if nano3 else "🍌 Nano Banana 2.1"
    assert await page.locator("#model").inner_text() == expected
