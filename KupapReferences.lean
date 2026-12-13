import KupapReferences.Basic
import KupapReferences.Generated

open KupapReferences.Generated

/-
`lake build` elaborates every theorem.
These commands record the axioms of one theorem of each kind.
`tools/verify.py` prints the axioms of every theorem.
-/

#print axioms reference_count
#print axioms named_articles_not_in_force
#print axioms parts_elsewhere
#print axioms self_references_missing
#print axioms KupapReferences.same_part_is_not_reported
