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

```python
hidden code words
```

| table | words |
|---|---|
| hidden | content |"""
        report = review_text(draft)
        self.assertEqual(report["summary"]["words"], 2)
        self.assertEqual(report["summary"]["paragraphs"], 1)

    def test_code_does_not_inflate_repeated_transition_findings(self):
        draft = """Furthermore, one prose point.

```text
Furthermore, code point one.
Furthermore, code point two.
```"""
        report = review_text(draft)
        codes = {item["code"] for item in report["issues"]}
        self.assertNotIn("repeated_transition", codes)


    def test_flags_vague_claims_in_user_supplied_internship_paragraph(self):
        draft = (
            "I have confidence in my ability to grow, and I understand that confidence must be supported by work. "
            "I would value the opportunity to demonstrate it through the responsibility I take, the quality of the "
            "components I deliver and the progress I make during the internship. I am willing to commit to the "
            "six-month period, learn the lab's workflow and contribute with curiosity, persistence and accountability. "
            "I am not asking you to assume that I am already an expert; I am asking for the opportunity to show what "
            "I can build and how far I can develop when given a real problem, guidance and responsibility."
        )
        report = review_text(draft)
        vague_claims = [
            issue for issue in report["issues"]
            if issue["code"] == "vague_application_claim"
        ]
        self.assertGreaterEqual(len(vague_claims), 3)
        self.assertEqual(report["summary"]["words"], 106)
        self.assertEqual(report["summary"]["paragraphs"], 1)
        self.assertEqual(report["summary"]["sentences"], 4)
        self.assertTrue(all(issue["line"] == 1 for issue in vague_claims))

    def test_specific_evidence_is_not_flagged_as_vague_application_claim(self):
        draft = (
            "I debugged a sensor timing fault by tracing the interrupt handler, "
            "then verified the fix with 40 repeat tests."
        )
        report = review_text(draft)
        self.assertNotIn(
            "vague_application_claim",
            {issue["code"] for issue in report["issues"]},
        )

    def test_graduation_year_is_not_reported_as_a_measurement(self):
        report = review_text(
            "I am a B.Tech student graduating in 2027 and applying for an internship."
        )
        self.assertNotIn(
            "verify_quantified_claim",
            {issue["code"] for issue in report["issues"]},
        )

    def test_performance_duration_is_reported_with_relevant_sentence(self):
        report = review_text(
            "I investigated the pipeline. Processing took approximately 60 minutes "
            "for longer recordings, so I profiled the post-processing stage."
        )
        issue = next(
            issue for issue in report["issues"]
            if issue["code"] == "verify_quantified_claim"
        )
        self.assertIn("60 minutes", issue["excerpt"])
        self.assertNotIn("I investigated the pipeline.", issue["excerpt"])

    def test_percentage_and_currency_claims_are_reported(self):
        for draft in ("Response time improved by 25%.", "The test cost ₹2,500."):
            with self.subTest(draft=draft):
                report = review_text(draft)
                self.assertIn(
                    "verify_quantified_claim",
                    {issue["code"] for issue in report["issues"]},
                )

    def test_repeated_opening_finding_shows_all_relevant_openings(self):
        draft = (
            "I am a student who built Nova.\\n\\n"
            "I am also developing MeetMind.\\n\\n"
            "I am applying to the lab."
        )
        report = review_text(draft)
        issue = next(
            issue for issue in report["issues"]
            if issue["code"] == "repeated_paragraph_opening"
        )
        self.assertIn("line 1:", issue["excerpt"])
        self.assertIn("line 3:", issue["excerpt"])
        self.assertIn("line 5:", issue["excerpt"])
        self.assertIn("I am", issue["label"])

    def test_no_ai_probability_is_returned(self):
        report = review_text("A short paragraph with an ordinary sentence.")
        self.assertNotIn("ai_probability", report)
        self.assertNotIn("ai_score", report)


if __name__ == "__main__":
    unittest.main()
