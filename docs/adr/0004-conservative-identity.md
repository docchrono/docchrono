# Require a scoped identifier for automatic identity

Names and initials collide. At 688cc15 the numeric merge threshold let a shared name or acronym combine records across documents. Raising that threshold leaves the meaning dependent on configuration.

New builds record `conservative-v2`. Names, acronyms and unscoped business IDs can open a review item. Only identical, scoped non-person identifiers or identical address observations qualify for automatic grouping. An address identifies the mailbox observation. A candidate's issuer and strong attributes have to match, including missing attributes, so an incomplete record cannot bridge incompatible clusters. The numeric threshold can further restrict this policy. A reviewer can keep mentions separate across subsequent merges.

For example, invoice 428 issued by Elm and invoice 428 issued by Pine stay distinct. Saved 1.0 clusters retain their historical meaning. A rebuild can change graph paths and make a name lookup ambiguous. Use an entity ID after checking evidence.

Open question: which issuers can a future adapter identify reliably?
