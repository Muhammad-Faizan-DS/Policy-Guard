# Historical Article 13 reference snapshot

`gdpr_article13_adopted.xml` is an unchanged official XML download from the UK National Archives legislation archive, retrieved 9 October 2026. It contains Article 13 of Regulation (EU) 2016/679 **as adopted on 27 April 2016**. This archive edition is not a claim about current EU or UK law.

Source: [official Article 13 XML](https://www.legislation.gov.uk/eur/2016/679/article/13/adopted/data.xml). The download URL, date, SHA-256 and normalization rule are recorded in `manifest.json`; the loader rejects a checksum mismatch.

`rag/reference_catalog.py` extracts twelve disclosure clauses: 13(1)(a–f) and 13(2)(a–f). Every record contains the exact clause after declared whitespace normalization, its paragraph heading and Article 13(4) applicability exception. Paragraph 13(3) is retained in normalized source context, but is not a thirteenth scored requirement. Cross-referenced provisions are not independently included or interpreted by this small corpus. Simplified explanations are separately labeled and are never embedded as if they were official quotations.

The development assistant inspected the source and catalog extraction; tests verify all twelve passage/offset pairs against this snapshot. Status is **source_matched**, with **human_review_status: pending**. Software checks verify source fidelity, not legal applicability or complete coverage. There are no human-reviewed labels or legal-certification claims.

Before using this catalog for substantive audit evaluation, an independent reviewer should compare all twelve clauses, headings, exceptions and relevant cross-references against the official edition, record reviewer/date/decision, and separately determine applicable jurisdiction and edition. Record any reviewed change in the manifest, update the catalog profile/version when extraction or context changes, and rerun source/citation tests. Do not silently replace historical text or change pending status without a real review. A different raw snapshot produces a different framework version and retrieval cache scope; the current application serves one active catalog revision and rejects unknown versions.
