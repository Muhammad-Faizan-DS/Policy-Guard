"""
Built-in regulatory knowledge base for the Compliance & Audit Agent.
Contains key articles, sections, and controls for supported frameworks.
"""

REGULATIONS: dict[str, dict[str, dict[str, str]]] = {

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    #  GDPR  —  General Data Protection Regulation
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    "GDPR": {
        "Article 5": {
            "title": "Principles relating to processing of personal data",
            "summary": (
                "Personal data must be processed lawfully, fairly, and transparently. "
                "It must be collected for specified, explicit, and legitimate purposes "
                "and not further processed in a manner incompatible with those purposes. "
                "Data must be adequate, relevant, limited to what is necessary, accurate, "
                "kept no longer than necessary, and processed with appropriate security."
            ),
        },
        "Article 6": {
            "title": "Lawfulness of processing",
            "summary": (
                "Processing is lawful only if at least one of the following applies: "
                "consent, contractual necessity, legal obligation, vital interests, "
                "public task, or legitimate interests. Each basis has specific requirements."
            ),
        },
        "Article 7": {
            "title": "Conditions for consent",
            "summary": (
                "Consent must be freely given, specific, informed, and unambiguous. "
                "The controller must be able to demonstrate that consent was given. "
                "Consent must be as easy to withdraw as to give."
            ),
        },
        "Article 13": {
            "title": "Information to be provided where personal data are collected",
            "summary": (
                "When collecting personal data, the controller must provide: identity and "
                "contact details, purposes and legal basis, recipients, transfer intentions, "
                "retention period, data subject rights, and right to lodge a complaint."
            ),
        },
        "Article 15": {
            "title": "Right of access by the data subject",
            "summary": (
                "Data subjects have the right to obtain confirmation of whether their personal "
                "data is being processed, access to that data, and information about purposes, "
                "categories, recipients, retention, rights, and safeguards for transfers."
            ),
        },
        "Article 17": {
            "title": "Right to erasure ('right to be forgotten')",
            "summary": (
                "Data subjects have the right to obtain erasure of their personal data when: "
                "the data is no longer necessary, consent is withdrawn, the subject objects, "
                "processing is unlawful, or erasure is required by law. Exceptions exist for "
                "freedom of expression, legal obligations, and public health."
            ),
        },
        "Article 25": {
            "title": "Data protection by design and by default",
            "summary": (
                "Controllers must implement appropriate technical and organizational measures "
                "designed to implement data protection principles effectively. By default, "
                "only personal data necessary for each specific purpose should be processed."
            ),
        },
        "Article 32": {
            "title": "Security of processing",
            "summary": (
                "Controllers and processors must implement appropriate technical and organizational "
                "measures including: pseudonymization and encryption, confidentiality/integrity/"
                "availability/resilience, ability to restore data, and regular testing of measures."
            ),
        },
        "Article 33": {
            "title": "Notification of a personal data breach to the supervisory authority",
            "summary": (
                "In case of a personal data breach, the controller must notify the supervisory "
                "authority within 72 hours. The notification must describe the nature of the breach, "
                "contact details of the DPO, likely consequences, and measures taken or proposed."
            ),
        },
        "Article 35": {
            "title": "Data protection impact assessment",
            "summary": (
                "A DPIA is required when processing is likely to result in a high risk to the "
                "rights and freedoms of natural persons, particularly with new technologies. "
                "Must include: description of processing, necessity assessment, risk assessment, "
                "and measures to address risks."
            ),
        },
    },

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    #  SOC 2  —  Trust Service Criteria
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    "SOC 2": {
        "CC1 - Control Environment": {
            "title": "Control Environment",
            "summary": (
                "The organization demonstrates a commitment to integrity and ethical values, "
                "exercises oversight responsibility, establishes structure/authority/responsibility, "
                "demonstrates commitment to competence, and enforces accountability."
            ),
        },
        "CC2 - Communication and Information": {
            "title": "Communication and Information",
            "summary": (
                "The organization uses relevant quality information to support the functioning "
                "of internal controls. It internally communicates information necessary to "
                "support functioning and communicates with external parties."
            ),
        },
        "CC3 - Risk Assessment": {
            "title": "Risk Assessment",
            "summary": (
                "The organization specifies objectives clearly, identifies and analyzes risks, "
                "assesses fraud risk, and identifies/assesses significant changes that could "
                "impact the system of internal controls."
            ),
        },
        "CC5 - Control Activities": {
            "title": "Control Activities",
            "summary": (
                "The organization selects and develops control activities that contribute to "
                "the mitigation of risks. This includes general controls over technology, "
                "deployment through policies and procedures."
            ),
        },
        "CC6 - Logical and Physical Access Controls": {
            "title": "Logical and Physical Access Controls",
            "summary": (
                "Implements logical access security (authentication, authorization), restricts "
                "access to assets, prevents/detects unauthorized access, manages credentials, "
                "and restricts physical access to facilities and assets."
            ),
        },
        "CC7 - System Operations": {
            "title": "System Operations",
            "summary": (
                "The organization manages system operations, detects/monitors security events, "
                "implements change management, and uses defined policies/procedures to address "
                "detected security incidents."
            ),
        },
        "CC8 - Change Management": {
            "title": "Change Management",
            "summary": (
                "The organization manages changes to infrastructure, data, software, and "
                "procedures that are required for the achievement of objectives. Changes "
                "are authorized, designed, developed, configured, documented, and approved."
            ),
        },
        "CC9 - Risk Mitigation": {
            "title": "Risk Mitigation",
            "summary": (
                "The organization identifies, selects, and develops risk mitigation activities "
                "for risks arising from business objectives, including vendor and business "
                "partner risk management."
            ),
        },
        "Availability": {
            "title": "Availability Criteria",
            "summary": (
                "The system is available for operation and use as committed. Includes: "
                "maintaining/monitoring system capacity, managing backups, implementing "
                "disaster recovery and business continuity planning."
            ),
        },
        "Confidentiality": {
            "title": "Confidentiality Criteria",
            "summary": (
                "Confidential information is protected as committed. Includes: identifying "
                "and maintaining confidential information, disposing of confidential "
                "information properly, and protecting information during transmission."
            ),
        },
    },

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    #  HIPAA  —  Health Insurance Portability and Accountability Act
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    "HIPAA": {
        "Privacy Rule (§164.502)": {
            "title": "Uses and disclosures of protected health information",
            "summary": (
                "Covered entities may use or disclose PHI only as permitted: for treatment, "
                "payment, or health care operations; with individual authorization; "
                "for public health activities; or as required by law. Minimum necessary "
                "standard applies to most uses and disclosures."
            ),
        },
        "Security Rule (§164.308)": {
            "title": "Administrative safeguards",
            "summary": (
                "Covered entities must implement: security management process (risk analysis, "
                "risk management, sanctions, information system activity review), assign a "
                "security official, workforce security, information access management, "
                "security awareness training, security incident procedures, contingency plan, "
                "and evaluation."
            ),
        },
        "Security Rule (§164.312)": {
            "title": "Technical safeguards",
            "summary": (
                "Requirements include: access control (unique user ID, emergency access, "
                "automatic logoff, encryption/decryption), audit controls, integrity controls "
                "(authentication of ePHI), person/entity authentication, and transmission "
                "security (integrity controls and encryption)."
            ),
        },
        "Breach Notification (§164.404)": {
            "title": "Notification to individuals",
            "summary": (
                "Following a breach of unsecured PHI, the covered entity must notify affected "
                "individuals without unreasonable delay and no later than 60 days. Notification "
                "must include: description of breach, types of information involved, steps "
                "individuals should take, what the entity is doing, and contact procedures."
            ),
        },
        "Minimum Necessary (§164.502(b))": {
            "title": "Minimum necessary standard",
            "summary": (
                "When using or disclosing PHI, covered entities must make reasonable efforts "
                "to limit PHI to the minimum necessary to accomplish the intended purpose. "
                "This applies to internal uses, routine/recurring disclosures, and non-routine "
                "disclosures (individual review required)."
            ),
        },
    },

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    #  PCI-DSS  —  Payment Card Industry Data Security Standard
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    "PCI-DSS": {
        "Requirement 1": {
            "title": "Install and maintain network security controls",
            "summary": (
                "Install and maintain a firewall configuration to protect cardholder data. "
                "Establish firewall and router configurations, restrict connections between "
                "untrusted networks and the cardholder data environment."
            ),
        },
        "Requirement 3": {
            "title": "Protect stored account data",
            "summary": (
                "Protect stored cardholder data through: retention/disposal policies, "
                "masking PAN when displayed, rendering PAN unreadable (encryption, hashing, "
                "truncation, tokenization), and securing encryption keys."
            ),
        },
        "Requirement 4": {
            "title": "Protect cardholder data with strong cryptography during transmission",
            "summary": (
                "Use strong cryptography and security protocols to safeguard sensitive "
                "cardholder data during transmission over open, public networks. Never send "
                "unprotected PANs via end-user messaging technologies."
            ),
        },
        "Requirement 7": {
            "title": "Restrict access to system components and cardholder data by business need to know",
            "summary": (
                "Limit access to cardholder data to only those individuals whose job requires "
                "it. Implement a role-based access control system. Deny all access by default "
                "and grant on an as-needed basis."
            ),
        },
        "Requirement 8": {
            "title": "Identify users and authenticate access to system components",
            "summary": (
                "Assign a unique ID to each person with computer access. Use multi-factor "
                "authentication for remote access. Render all passwords unreadable during "
                "storage and transmission. Enforce strong password policies."
            ),
        },
        "Requirement 10": {
            "title": "Log and monitor all access to system components and cardholder data",
            "summary": (
                "Track and monitor all access to network resources and cardholder data. "
                "Implement automated audit trails, record audit trail entries for all system "
                "components, synchronize clocks, and secure audit trails."
            ),
        },
        "Requirement 12": {
            "title": "Support information security with organizational policies and programs",
            "summary": (
                "Maintain a security policy that addresses information security for all "
                "personnel. Implement a risk assessment process, usage policies for critical "
                "technologies, security awareness program, and incident response plan."
            ),
        },
    },

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    #  ISO 27001  —  Information Security Management System
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    "ISO 27001": {
        "A.5 - Information Security Policies": {
            "title": "Information Security Policies",
            "summary": (
                "Management direction for information security in accordance with business "
                "requirements and relevant laws/regulations. Policies should be defined, "
                "approved, published, communicated, and reviewed at planned intervals."
            ),
        },
        "A.6 - Organization of Information Security": {
            "title": "Organization of Information Security",
            "summary": (
                "Establish a management framework to initiate and control the implementation "
                "of information security. Includes: roles/responsibilities, segregation of "
                "duties, contact with authorities, and project management security."
            ),
        },
        "A.8 - Asset Management": {
            "title": "Asset Management",
            "summary": (
                "Identify organizational assets and define appropriate protection "
                "responsibilities. Includes: asset inventory, ownership, acceptable use, "
                "classification, labeling, and handling of assets and media."
            ),
        },
        "A.9 - Access Control": {
            "title": "Access Control",
            "summary": (
                "Limit access to information and information processing facilities. "
                "Includes: access control policy, user registration/de-registration, "
                "privilege management, password management, and review of user access rights."
            ),
        },
        "A.12 - Operations Security": {
            "title": "Operations Security",
            "summary": (
                "Ensure correct and secure operations of information processing facilities. "
                "Includes: documented operating procedures, change management, capacity "
                "management, separation of environments, malware protection, backup, "
                "logging/monitoring, and technical vulnerability management."
            ),
        },
        "A.16 - Information Security Incident Management": {
            "title": "Information Security Incident Management",
            "summary": (
                "Ensure a consistent and effective approach to managing information security "
                "incidents. Includes: responsibilities/procedures, reporting events and "
                "weaknesses, assessment/decision, response, and lessons learned."
            ),
        },
        "A.18 - Compliance": {
            "title": "Compliance with legal and contractual requirements",
            "summary": (
                "Avoid breaches of legal, statutory, regulatory, or contractual obligations. "
                "Includes: identification of applicable legislation, intellectual property "
                "rights, protection of records, privacy/PII protection, regulation of "
                "cryptographic controls, and independent security reviews."
            ),
        },
    },
}


def get_frameworks() -> list[str]:
    """Return list of all supported compliance frameworks."""
    return list(REGULATIONS.keys())


def get_sections(framework: str) -> list[str]:
    """Return list of sections/articles for a given framework."""
    fw = REGULATIONS.get(framework) or REGULATIONS.get(framework.upper(), {})
    return list(fw.keys())


def lookup(framework: str, section: str) -> dict | None:
    """
    Look up a specific regulation section.

    Parameters
    ----------
    framework : str
        The compliance framework (e.g. "GDPR", "SOC 2").
    section : str
        The article or section identifier (e.g. "Article 17", "CC6").

    Returns
    -------
    dict or None
        Dictionary with 'title' and 'summary', or None if not found.
    """
    # Try exact match first
    fw = REGULATIONS.get(framework, {})
    if not fw:
        # Try case-insensitive
        for key in REGULATIONS:
            if key.lower() == framework.lower():
                fw = REGULATIONS[key]
                break

    if section in fw:
        return fw[section]

    # Try partial match (e.g. "Article 17" matches "Article 17")
    section_lower = section.lower()
    for key, value in fw.items():
        if section_lower in key.lower() or key.lower() in section_lower:
            return value

    return None


def search_knowledge_base(query: str, n_results: int = 5) -> list[dict]:
    """
    Search the entire knowledge base for relevant regulations using
    semantic vector similarity (ChromaDB + SentenceTransformers).

    Falls back to keyword matching if the vector store is unavailable.

    Parameters
    ----------
    query : str
        Free-text query to match against regulation content.
    n_results : int
        Maximum number of results to return.

    Returns
    -------
    list[dict]
        List of matching regulations with framework, section, title, and summary.
    """
    # ── Primary: Semantic search via persistent ChromaDB vector store ──
    try:
        from vector_store import get_vector_store

        store = get_vector_store()
        return store.semantic_search(query, n_results=n_results)
    except Exception:
        pass  # Graceful degradation → fall back to keyword search

    # ── Fallback: Legacy keyword substring matching ──
    results = []
    query_lower = query.lower()

    for framework, sections in REGULATIONS.items():
        for section_id, info in sections.items():
            searchable = f"{section_id} {info['title']} {info['summary']}".lower()
            if any(word in searchable for word in query_lower.split()):
                results.append({
                    "framework": framework,
                    "section": section_id,
                    "title": info["title"],
                    "summary": info["summary"],
                })
    return results
