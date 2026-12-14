# Represent email address headers as observations

## Context

The standard extractor in DocChrono 0.1.0 paired From and recipient fields to produce `SENT`, `RECEIVED`, and `EMAIL_SENT`. The fields establish what addresses the available message records. A draft, a forwarded copy, and an original message can all contain these fields.

## Decision

The standard extractor records a separate relationship claim for each mailbox in a parsed outer header field. The message participant is the document ID. The address participant points to an exact mailbox mention within the field.

| Field | Predicate |
| --- | --- |
| From | `HEADER_FROM` |
| To | `ADDRESSED_TO` |
| Cc | `COPIED_TO` |
| Bcc | `BLIND_COPIED_TO` |

These claims describe message structure. The body, quoted headers, attachments, transport envelope, and delivery assertions have separate evidentiary meanings. Only an available Bcc field supplies Bcc evidence. A display name supplies no evidence of a natural person's authorship or receipt.

## Consequences

A header observation can exist when every other address field is absent. The extractor creates no transport event or address-to-address edge from these fields. A Date field remains document time. The extractor does not label the message as a verified draft or sent message.

Existing snapshots keep their predicates, evidence, and extractor version. Read version 1 `SENT`, `RECEIVED`, and `EMAIL_SENT` as historical inferences from address headers. Consult their evidence before relying on them as delivery claims. Re-extraction with version 2 produces the new observations.