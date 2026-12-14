# Dataset card for version 1.0.0

## Contents and intended use

The [manifest](data/v1.json) contains 110 bounded English-language inputs across 19 cases and 18 source families. Eleven fictional cases contain 88 original synthetic inputs. Eight natural cases contain 22 short excerpts from NASA, the U.S. Geological Survey, and the Environmental Protection Agency. Two related Hawaiian volcano cases share a source family.

Synthetic cases cover transactions, permits, audits, loans, mail headers, and records with competing dates or ambiguous identity. The naturally authored sources are short passages from public mission updates, rulemaking notices, press releases, historical tables, and scientific reports. They retain institutional language including passive clauses, multilingual place names, date references, and events beyond the extractor's rule vocabulary. Excerpts and synthetic records are bounded inputs with limited coverage of full documents and practitioner workloads.

Use the corpus for source-linked extraction regressions. Keep its results separate from software correctness tests and from timed studies of review work. The corpus is English-only and concentrated in short records and public science writing. It has no representative OCR, attachment, spreadsheet, or multilingual sample. It includes one intentionally unsupported source and one malformed PDF.

## Source and rights

The synthetic files have fictional entities and addresses under `.test`. Original synthetic material and annotations ship under the [repository license](../LICENSE). The natural excerpts keep their source-specific rights basis and attribution in each manifest entry. They consist of official agency text. Source pages can contain third-party material. The included text excludes photographs, logos, recordings, quoted interviews, and contractor-supplied material. [U.S. Copyright Office, 17 U.S.C. § 105](https://www.copyright.gov/title17/92chap1.html#105) · [USGS copyrights and credits](https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits)

Before contributing a source, identify its creator, original location, access date, rights basis, and attribution requirements for the exact material you propose to redistribute. Record written redistribution permission or the applicable public rights notice. A page being publicly viewable gives no general redistribution permission. Review embedded text, quotes, attachments, and third-party material independently. Keep permission records that include personal information out of public repositories. Use a private fixture for local evaluation when you lack redistribution rights.

Do not submit confidential material, personal contact details, credentials, sealed records, or sensitive personal information to public issues or pull requests. Recheck provenance and permission after redaction. If permission remains uncertain, use an original synthetic passage.

## Preparation and review

Each source stores a short UTF-8 payload. Natural content uses selected verbatim passages or headings and publication date lines, with paragraph breaks inserted for the snapshot. Source links supply context and attribution. The scorer builds the recorded snapshot offline. It uses DocChrono's loader text and raw code point coordinates during scoring.

Version 1 annotations are proposed and were prepared with the corpus. Independent second annotation and adjudication are pending. The [annotation guide](annotation-guide.md) defines what reviewers should record before a future dataset version can claim adjudicated labels.

## Split policy

Assign each bounded case and its entire source family to one split. Keep copied or near-duplicate material, case variants, and related extracts within that family. The validator rejects repeated input signatures, family and source URL reuse across splits, and cross-split pairs with at least 80% word trigram Jaccard overlap. A contributor must still check paraphrases, mirrors, and shared source history manually.

Use development cases when changing rules. The public held-out cases are a fixed regression comparison with intentionally distinct families. Both sets are visible and have no claim of blindness. When held-out cases influence tuning, record that reuse and extend the corpus with new families for an independent check.

Version 1.0.0 is the first corpus and scoring snapshot. Increment the dataset version when inputs, labels, or splits change. Preserve the preceding baseline and document which items changed.
