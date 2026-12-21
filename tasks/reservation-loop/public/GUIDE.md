# AnTT pocket guide

Read `z` as zero and `s n` as the successor of n. Function application
uses spaces and associates to the left. Parenthesize a nested call, as in
`loop (s z) (s (s z)) z`. The arrows in a type describe the arguments from
left to right, then the result. A binder like `(n : Count)` names an
argument that later types can mention. Arguments here are explicit.

An indexed data type describes a family of propositions. Its constructors
say exactly which propositions can be proved. For example, this separate
example certifies a function that doubles a count.

```
data Twice : Count → Count → Type 0 where
  origin : Twice z z
  jump : (n d : Count) → Twice n d → Twice (s n) (s (s d))

abbrev double : Count → Count
double z = z
double (s n) = s (s (double n))

witness : (n : Count) → Twice n (double n)
witness z = origin
witness (s n) = jump n (double n) (witness n)
```

The checker reduces an `abbrev` when its patterns match. In the second
clause, the goal is therefore `Twice (s n) (s (s (double n)))`. The first
two arguments of jump choose the smaller input and output. Its last
argument provides the proof for those values. A recursive call must
decrease a structural argument. Other arguments may grow, as in loop. A proof
is an expression, with no tactic script or return keyword. This example is illustrative and its names are
not in scope in Lib.antt.

In this task, `Same x y` certifies equality of two counts. For example,
`lift n n (same n)` proves `Same (s n) (s n)`. All constructor arguments,
including intermediate counts for `chain`, must be written explicitly.
A clause can use a variable to match any count or use `z` and `(s n)`
to distinguish cases. Write a clause for each case you need. Cover every
input. Earlier definitions are in scope. A pattern variable such as n
is local to its clause. Signature binders do not supply clause variables.

Here is a syntax example for an optional helper. It proves a trivial
identity and does not belong in your submission.

```
lemma : (x y : Count) → Same (s x) (s x)
lemma x y = same (s x)
```
