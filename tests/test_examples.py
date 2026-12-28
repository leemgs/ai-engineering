"""Run the actual Markdown snippets with synthetic SDK responses."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import json
import re
import sys
import textwrap
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def snippets(provider):
    source = (ROOT / "documents" / f"{provider}.md").read_text(encoding="utf-8")
    return [textwrap.dedent(code) for code in re.findall(
        r"^    ```python\n(.*?)^    ```", source, flags=re.M | re.S)]


def run(provider, code, replies):
    calls = []

    def request(**kwargs):
        calls.append(kwargs)
        payload = next(responses)
        return NS(choices=[NS(message=NS(content=payload))],
                  content=[NS(text=payload)], text=payload)

    responses = iter(replies)
    client = NS(chat=NS(completions=NS(create=request)),
                messages=NS(create=request), models=NS(generate_content=request))
    genai = NS(Client=lambda: client, types=NS(GenerateContentConfig=NS))
    modules = {
        "openai": NS(OpenAI=lambda: client),
        "anthropic": NS(Anthropic=lambda: client),
        "google": NS(genai=genai),
        "google.genai": genai,
    }
    out = StringIO()
    with patch.dict(sys.modules, modules), redirect_stdout(out):
        exec(compile(code, provider, "exec"), {})
    return out.getvalue(), calls


class Examples(unittest.TestCase):
    def test_harness(self):
        for provider in ("chatgpt", "claude", "gemini"):
            harness, _ = snippets(provider)
            for raw in ('{}', '[]', 'null', 'not json', None, '{"book": "x"}'):
                with self.subTest(provider=provider, raw=raw):
                    output, calls = run(provider, harness, [raw])
                    self.assertIn("응답 형식 오류", output)
                    self.assertEqual(len(calls), 1)
            output, _ = run(provider, harness, ['{"book":"X","reason":"Y"}'])
            self.assertIn("추천 도서: X", output)

    def test_loop(self):
        draft = json.dumps({"book_title": "X", "reason": "Y"})
        reject = json.dumps({"is_passed": False, "feedback": "retry"})
        approve = json.dumps({"is_passed": True, "feedback": "ok"})
        for provider in ("chatgpt", "claude", "gemini"):
            _, loop = snippets(provider)
            with self.subTest(provider=provider):
                output, calls = run(provider, loop, [draft, reject, draft, approve])
                self.assertIn("최종 추천 도서: X", output)
                self.assertIn("원래 사용자 요구사항", repr(calls[2]))
                output, calls = run(provider, loop, [draft, reject] * 3)
                self.assertEqual(len(calls), 6)
                self.assertNotIn("최종 추천 도서:", output)
                for malformed in ['{}', '{"is_passed":"false","feedback":"x"}', 'null', None]:
                    output, _ = run(provider, loop, [draft, malformed])
                    self.assertNotIn("최종 추천 도서:", output)
                output, _ = run(provider, loop, ["{}", approve])
                self.assertNotIn("최종 추천 도서:", output)


if __name__ == "__main__":
    unittest.main()
