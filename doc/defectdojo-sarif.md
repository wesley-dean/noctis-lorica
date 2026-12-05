# Original individual SARIF selection

[ADR-116](adr/ADR-116-establish-bounded-individual-sarif-selection.md) defines select_individual_sarif and SelectedSarif.
Supply the independently selected published generation, exact canonical
manifest bytes and expected SHA-256, current independently observed
DefectDojo version, exact native analyzer ID and independently established
publication/authority and quiescence guards. The caller establishes
scanner implementation, original provenance, destination scope and
protected coordination. A generation-shaped path is not publication.

| Candidate | Observed report shape |
| --- | --- |
| REPOSITORY_SEMGREP | 1.182.1, complete empty |
| REPOSITORY_TRIVY | 0.76.1, complete empty or corroborated CVE warnings |

These are candidate shapes for DefectDojo 3.5.400 and the observed
MegaLinter v10.2.0 report identity. Other versions, positive Semgrep,
Trivy SBOM and other analyzer semantics remain unqualified. Complete
streams within a partial scan can be eligible independently. Missing
or failed streams must never become synthetic empty reports.

The selector independently verifies the complete inventory twice,
recorroborates native coverage and reads the exact original
sarif/<native analyzer ID>.sarif file with bounded no-follow reads.
Its size and SHA-256 must agree with the manifest. Validate report
attribution, count and bounded candidate semantics. The result carries
original immutable bytes, source revision and exact generation/artifact
identity, not an upload authorization or a path to reopen. No raw
report data belongs in diagnostics. No API requests or report
transformations occur. The eventual delivery wrapper independently
establishes current eligibility, freshness and remote completion.
