# AnTT pocket guide

Read `z` as zero and `s n` as the successor of n. Function application
uses spaces and associates to the left. Parenthesize a nested call, as in
`plus (s z) (s (s z))`. The arrows in a type describe the arguments from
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
argument provides the proof for those values. Recursive calls must be on
structurally smaller inputs. A proof is an expression, with no tactic
script or return keyword. This example is illustrative and its names are
not in scope in Lib.antt.
