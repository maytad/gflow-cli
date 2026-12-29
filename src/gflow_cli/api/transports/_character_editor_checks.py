"""Opt-in pre-click checks for the migrated character editor only."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from gflow_cli.errors import UiSelectorDriftError

if TYPE_CHECKING:
    from playwright.async_api import Page


# Unlike normalized composer reads, preserve blank paragraphs, repeated spaces,
# Unicode format characters and line breaks. Unknown editor nodes fail closed.
_EXACT_PARAGRAPHS = r"""selector => {
  const boxes = document.querySelectorAll(selector);
  if (boxes.length !== 1) return null;
  const lines = [];
  for (const p of boxes[0].childNodes) {
    if (p.nodeName !== 'P') return null;
    let text = '';
    for (const child of p.childNodes) {
      if (child.nodeType === Node.TEXT_NODE) text += child.nodeValue;
      else if (child.nodeName === 'BR') {
        if (!child.classList.contains('ProseMirror-trailingBreak')) text += '\n';
      } else return null;
    }
    lines.push(text);
  }
  return lines.join('\n');
}"""


async def verify_editor_text(page: Page, selector: str, prompt: str) -> None:
    if await page.evaluate(_EXACT_PARAGRAPHS, selector) != prompt:
        raise UiSelectorDriftError(
            detail="Character editor prompt unreadable or changed; generation stopped before click."
        )


async def verify_editor_model(page: Page, *, nano3: bool, select: bool) -> None:
    """Correct a known reset only before typing; never change settings at submit."""
    target, other = ("3", "2.1") if nano3 else ("2.1", "3")
    label = f"Nano Banana {target}"
    controls = page.locator('button:visible, [role="button"]:visible').filter(
        has_text=re.compile("Nano Banana", re.I)
    )
    await controls.first.wait_for(state="visible", timeout=15_000)
    labels = await controls.all_inner_texts()
    if (
        select
        and len(labels) == 1
        and re.fullmatch(rf"🍌 Nano Banana {re.escape(other)}\s+arrow_drop_down", labels[0].strip())
    ):
        button = page.get_by_role("button", name="Select model family", exact=True)
        await button.click(timeout=5_000)
        menu = page.get_by_role("menu")
        await menu.get_by_text(f"🍌 {label}", exact=True).click(timeout=5_000)
        await menu.wait_for(state="hidden", timeout=5_000)
        await button.filter(has_text=label).wait_for(state="visible", timeout=5_000)
        labels = await controls.all_inner_texts()
    if len(labels) != 1 or not re.fullmatch(
        rf"(?:🍌\s*)?{re.escape(label)}(?:\s+arrow_drop_down)?", labels[0].strip()
    ):
        raise UiSelectorDriftError(
            detail=f"Cannot verify {label}; generation stopped before click."
        )
