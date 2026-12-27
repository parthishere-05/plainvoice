import unittest

from plainvoice.analyzer import extract_paragraphs, review_text, split_sentences


class PlainvoiceTests(unittest.TestCase):
    def test_extracts_prose_and_skips_code_and_tables(self):
        text = """# Heading

A first paragraph with a sentence.

~~~python
print('not prose')
~~~

| a | b |
|---|---|
| 1 | 2 |

A second paragraph."""
        paragraphs = extract_paragraphs(text)
        self.assertEqual(len(paragraphs), 2)
        self.assertIn("first paragraph", paragraphs[0].text)
        self.assertEqual(paragraphs[1].line, 13)

    def test_sentence_splitter(self):
        got = split_sentences("I built Nova. It used FastAPI! Then I tested it?")
        self.assertEqual(len(got), 3)

    def test_flags_cliche_as_editing_prompt_not_authorship(self):
        report = review_text("I am passionate about building useful tools.")
        codes = {item["code"] for item in report["issues"]}
        self.assertIn("stock_phrase", codes)
        self.assertTrue(any("not determine" in x for x in report["limitations"]))

    def test_flags_unsupported_self_claim(self):
        report = review_text("I am a fast learner and a team player.")
        codes = {item["code"] for item in report["issues"]}
        self.assertIn("unsupported_self_claim", codes)

    def test_flags_repeated_paragraph_opening(self):
        text = """My project used Python for the API.

My project used React for the interface.

My project used SQLite for storage."""
        report = review_text(text)
        self.assertIn("repeated_paragraph_opening", {x["code"] for x in report["issues"]})

    def test_quantified_claim_is_prompted_for_verification(self):
        report = review_text("Latency fell from 8 seconds to 2.4 seconds in our test.")
        self.assertIn("verify_quantified_claim", {x["code"] for x in report["issues"]})

    def test_word_count_uses_reviewable_prose(self):
        draft = """Prose words.

\`\`\`python
hidden code words
\`\`\`

| table | words |
|---|---|
| hidden | content |"""
        report = review_text(draft)
        self.assertEqual(report["summary"]["words"], 2)
        self.assertEqual(report["summary"]["paragraphs"], 1)

    def test_code_does_not_inflate_repeated_transition_findings(self):
        draft = """Furthermore, one prose point.

\`\`\`text
Furthermore, code point one.
Furthermore, code point two.
\`\`\`"""
        report = review_text(draft)
        codes = {item["code"] for item in report["issues"]}
        self.assertNotIn("repeated_transition", codes)

    def test_no_ai_probability_is_returned(self):
        report = review_text("A short paragraph with an ordinary sentence.")
        self.assertNotIn("ai_probability", report)
        self.assertNotIn("ai_score", report)


if __name__ == "__main__":
    unittest.main()
