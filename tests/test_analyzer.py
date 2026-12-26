import io
import unittest

from painel_transportes_sap.analyzer import REQUIRED_COLUMNS, load_csv


HEADER = ",".join(REQUIRED_COLUMNS)


def csv_text(rows):
    return HEADER + "\n" + "\n".join(rows) + "\n"


class AnalyzerTests(unittest.TestCase):
    def test_detects_reimport_return_and_sequence_inversion(self):
        text = csv_text([
            "REQ1,Primeira,ana,DEV,QAS,imported,2026-01-01T10:00:00,0,10",
            "REQ2,Segunda,ana,DEV,QAS,imported,2026-01-01T09:00:00,0,20",
            "REQ1,Retorno,ana,DEV,QAS,imported,2026-01-01T11:00:00,0,10",
        ])
        result = load_csv(io.StringIO(text))
        codes = {finding.code for finding in result.findings}
        self.assertTrue(result.ok)
        self.assertIn("REIMPORT_SUSPECTED", codes)
        self.assertIn("ORDER_MISMATCH", codes)
        # A segunda importação de REQ1 não deve criar falsa inversão na ordem.
        order_findings = [f for f in result.findings if f.code == "ORDER_MISMATCH"]
        self.assertEqual(len(order_findings), 1)
        self.assertEqual(order_findings[0].request_id, "REQ2")

    def test_return_codes_8_12_error_and_4_warning(self):
        text = csv_text([
            "REQ8,Erro,ana,DEV,QAS,imported,2026-01-01T10:00:00,8,10",
            "REQ4,Aviso,ana,DEV,QAS,imported,2026-01-01T11:00:00,4,20",
            "REQ12,Grave,ana,DEV,QAS,imported,2026-01-01T12:00:00,12,30",
        ])
        result = load_csv(io.StringIO(text))
        severity = {f.code: f.severity for f in result.findings}
        self.assertEqual(severity["IMPORT_RC_ERROR"], "error")
        self.assertEqual(severity["IMPORT_RC_WARNING"], "warning")
        self.assertEqual(sum(f.code == "IMPORT_RC_ERROR" for f in result.findings), 2)

    def test_missing_required_header_is_error(self):
        result = load_csv(io.StringIO("request_id,description\nREQ1,Teste\n"))
        self.assertFalse(result.ok)
        self.assertIn("Colunas obrigatórias ausentes", result.errors[0])

    def test_invalid_integer_is_error_and_suppresses_analysis(self):
        result = load_csv(io.StringIO(csv_text([
            "REQ1,Teste,ana,DEV,QAS,imported,2026-01-01T10:00:00,zero,10",
        ])))
        self.assertFalse(result.ok)
        self.assertEqual(result.findings, [])
        self.assertIn("return_code", result.errors[0])

    def test_mixed_timezone_and_naive_iso_times_are_comparable(self):
        result = load_csv(io.StringIO(csv_text([
            "REQ1,Primeira,ana,DEV,QAS,imported,2026-01-01T10:00:00,0,10",
            "REQ2,Segunda,ana,DEV,QAS,imported,2026-01-01T09:30:00+00:00,0,20",
        ])))
        self.assertTrue(result.ok)
        self.assertIn("ORDER_MISMATCH", {finding.code for finding in result.findings})

    def test_pending_event_is_not_counted_as_import(self):
        result = load_csv(io.StringIO(csv_text([
            "REQ1,Na fila,ana,DEV,QAS,pending,,,10",
        ])))
        self.assertTrue(result.ok)
        self.assertEqual(result.findings, [])


if __name__ == "__main__":
    unittest.main()
