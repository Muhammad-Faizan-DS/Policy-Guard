"""Small, source-matched historical reference catalog; not legal certification."""
import json
from pathlib import Path
import xml.etree.ElementTree as ET
from pydantic import BaseModel
from domain.evidence import Citation, EvidenceError, EvidenceSpan, SourceLocation
from storage.evidence import digest

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "references"
NS = {"l": "http://www.legislation.gov.uk/namespaces/legislation"}
FRAMEWORK_ID = "gdpr-article13-disclosures"
TITLES = ["Controller identity and contact details", "Data protection officer contact details",
          "Processing purposes and legal basis", "Legitimate interests", "Recipients",
          "International transfers", "Retention period or criteria", "Data subject rights",
          "Withdrawal of consent", "Supervisory authority complaints", "Provision of personal data",
          "Automated decision-making"]


class Requirement(EvidenceSpan):
    requirement_id: str
    framework_id: str
    title: str
    official_url: str
    heading_context: str
    applicability_context: str
    explanation: str
    provenance: str = "official_legal_text"
    verification_status: str = "source_matched"
    human_review_status: str = "pending"


class ReferenceCatalog(BaseModel):
    framework_id: str
    version_id: str
    title: str
    edition: str
    source_sha256: str
    source_url: str
    retrieved_on: str
    normalized_text: str
    requirements: list[Requirement]
    limitations: list[str]

    def validate_citation(self, citation: Citation):
        requirement = next((r for r in self.requirements if r.chunk_id == citation.chunk_id and
                            r.source_id == citation.source_id), None)
        if citation.version_id != self.version_id or requirement is None:
            raise EvidenceError("Unknown framework version or reference source")
        if not requirement.start <= citation.start < citation.end <= requirement.end:
            raise EvidenceError("Citation lies outside the reference passage")
        if self.normalized_text[citation.start:citation.end] != citation.quote:
            raise EvidenceError("Reference quotation does not match the official source excerpt")
        return {"valid": True, "requirement_id": requirement.requirement_id,
                "provenance": requirement.provenance, "human_review_status": requirement.human_review_status,
                **citation.model_dump()}


def _text(element):
    if element is None:
        raise EvidenceError("Official source snapshot is missing an expected provision")
    # Exact quotations use this explicitly declared whitespace normalization.
    return " ".join("".join(element.itertext()).split())


def load_catalog(data_dir: Path = DATA_DIR) -> ReferenceCatalog:
    manifest = json.loads((data_dir / "manifest.json").read_text(encoding="utf-8-sig"))
    raw = (data_dir / "gdpr_article13_adopted.xml").read_bytes()
    if digest(raw) != manifest["source_sha256"]:
        raise EvidenceError("Reference snapshot checksum mismatch; review and version the catalog")
    root = ET.fromstring(raw)
    version_id = "fwv_" + digest(raw + b"article13-catalog-v1")
    paragraphs = {n: root.find(f".//*[@id='article-13-{n}']", NS) for n in (1, 2, 3, 4)}
    exception = _text(paragraphs[4].find("l:P2para/l:Text", NS))
    further_processing = _text(paragraphs[3].find("l:P2para/l:Text", NS))
    normalized = ""
    requirements = []
    for paragraph in (1, 2):
        heading = _text(paragraphs[paragraph].find("l:P2para/l:Text", NS))
        normalized += f"Article 13({paragraph})\n{heading}\n"
        clauses = paragraphs[paragraph].findall("l:P2para/l:P3", NS)
        if len(clauses) != 6:
            raise EvidenceError("Expected six disclosure clauses in each source paragraph")
        for clause in clauses:
            letter = _text(clause.find("l:Pnumber", NS))
            section = f"Article 13({paragraph})({letter})"
            passage = _text(clause.find("l:P3para/l:Text", NS))
            normalized += section + "\n"
            start = len(normalized)
            normalized += passage
            source_id = "ref_" + digest(version_id + section)
            title = TITLES[len(requirements)]
            requirements.append(Requirement(requirement_id=f"GDPR-13-{paragraph}-{letter}",
                framework_id=FRAMEWORK_ID, version_id=version_id, source_id=source_id,
                chunk_id="refchunk_" + digest(source_id), start=start, end=len(normalized), text=passage,
                location=SourceLocation(kind="reference", section=section), title=title,
                official_url=manifest["source_url"].replace("/data.xml", "") + f"#article-13-{paragraph}",
                heading_context=heading, applicability_context=exception,
                explanation=f"Review the notice's disclosure about {title.lower()}. This is a simplified reading aid; determine applicability from the official passage and context."))
            normalized += "\n\n"
    normalized += f"Article 13(3)\n{further_processing}\n\nArticle 13(4)\n{exception}"
    return ReferenceCatalog(framework_id=FRAMEWORK_ID, version_id=version_id,
        title="GDPR Article 13 disclosure subset (as adopted, historical reference)",
        edition="Regulation (EU) 2016/679 as adopted, 27 April 2016",
        source_sha256=manifest["source_sha256"], source_url=manifest["source_url"],
        retrieved_on=manifest["retrieved_on"], normalized_text=normalized, requirements=requirements,
        limitations=["Twelve clauses from Article 13(1) and (2) only; not comprehensive GDPR coverage.",
            "Historical as-adopted text, not a claim about current EU or UK law.",
            "Paragraph 4 and each clause's applicability conditions must be considered.",
            "Paragraph 3 is retained as context, not a thirteenth scored requirement.",
            "Source-matched by software and checked by the development assistant; independent human/legal review is pending."])
