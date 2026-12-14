# Replay review decisions from a frozen build

At 688cc15 an unmerge could restore a stale acceptance flag. Restoring whole records also risks overwriting unrelated corrections. Reversing individual fields requires a separate inverse for every new action.

Use one ordered log. Retain the build records once on disk. Project the active decisions onto a fresh view and keep the base available in memory. A repeated decision ID has one effect. Claims and mentions are the atomic subjects, including when selected through a queue item. Merge candidates identify pairs of mentions. Merge and keep-separate decisions close the corresponding items. A reversal reopens them. Broken dependencies require revalidation.

The queue reports unresolved, resolved, superseded, invalidated or needs-revalidation outcomes with a decision reference where one exists. A claim can be a candidate, automatically included, human reviewed, rejected or superseded. A reviewer judges how well a claim represents the evidence. Source authenticity remains a separate question.

Example: merge two people, reject one approval, then undo the merge. The approval stays rejected. Old reviews remain visible as historical decisions. Future work may add authenticated reviewer identities.
