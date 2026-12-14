# Read historical snapshots and write schema 2.0

A reviewed 1.0 case contains the final records. The original acceptance state cannot always be recovered. Guessing it would change history. Extending 1.0 in place would also break readers that reject extra fields.

Verify the envelope, canonical payload hash and schema before migration. Import the materialized 1.0 state as a frozen checkpoint. Preserve historical decisions and predicates. New decisions replay after that checkpoint. A user who needs to undo a pre-checkpoint change needs the original unreviewed case. Write a fresh 2.0 file for subsequent review. Reject unsupported versions and invalid evidence. Both formats retain the existing read budgets and sanitization warnings.

For example, opening a 1.0 message with a historical RECEIVED claim never runs the new extractor on that message. Rebuild into a separate case to compare policies. A hash detects a change in bytes and supplies no proof of origin.

Open question: how long should the project retain each reader once more schema versions exist?
