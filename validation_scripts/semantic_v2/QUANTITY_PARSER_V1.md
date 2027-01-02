# V2-03 Quantity Expression Parser Contract

Status: additive implementation stage; not production-integrated  
Module: validation_scripts/semantic_v2/quantity_parser.py  
Public entrypoint: parse_quantity_expression(source_text, source_span=..., accounting_context=False)

## Purpose and authority boundary

V2-03 parses one already-located quantity-bearing source slice into the existing immutable Fact IR. It preserves source provenance and expression structure. It does not identify an entity or metric, assign a reporting period, create a Fact, authorize a quote, approve a claim, or publish a card.

The parser returns exactly one top-level expression or one explicit transition. Numeric subexpressions are operands of that top-level structure; they must not be promoted to independent facts merely because they have their own spans.

A parse status of PARTIAL, AMBIGUOUS, or UNPARSED is not evidence-ready. A failed compound parse returns an UNPARSED node with no partially parsed child values. Tokens and the original source span remain available for diagnosis.

## Output and provenance contract

QuantityParseResult contains status (PARSED, PARTIAL, AMBIGUOUS, or UNPARSED), one typed Expression tree, the exact supplied source span, lexical tokens with exact source spans, unresolved reasons, and an optional before/after Transition.

Every token and nested expression/quantity span uses absolute Unicode-code-point offsets in the original decoded document, with the same source ID, version ID, SHA-256, block ID, and upstream quote/cell identifiers as the supplied span.

The parser requires the source slice length to match the span length. It never normalizes or rewrites the source text.

## Numeric representation

- All quantities use exact decimal strings. Floating-point values and exponent-form serialization are not used.
- Korean small and large number units are parsed deterministically: 십, 백, 천, 만, 억, 조, 경.
- Explicit currency markers determine currency. An unqualified 억/만 magnitude remains a scaled scalar and does not silently become KRW.
- Bare `# V2-03 Quantity Expression Parser Contract

Status: additive implementation stage; not production-integrated  
Module: validation_scripts/semantic_v2/quantity_parser.py  
Public entrypoint: parse_quantity_expression(source_text, source_span=..., accounting_context=False)

## Purpose and authority boundary

V2-03 parses one already-located quantity-bearing source slice into the existing immutable Fact IR. It preserves source provenance and expression structure. It does not identify an entity or metric, assign a reporting period, create a Fact, authorize a quote, approve a claim, or publish a card.

The parser returns exactly one top-level expression or one explicit transition. Numeric subexpressions are operands of that top-level structure; they must not be promoted to independent facts merely because they have their own spans.

A parse status of PARTIAL, AMBIGUOUS, or UNPARSED is not evidence-ready. A failed compound parse returns an UNPARSED node with no partially parsed child values. Tokens and the original source span remain available for diagnosis.

## Output and provenance contract

QuantityParseResult contains status (PARSED, PARTIAL, AMBIGUOUS, or UNPARSED), one typed Expression tree, the exact supplied source span, lexical tokens with exact source spans, unresolved reasons, and an optional before/after Transition.

Every token and nested expression/quantity span uses absolute Unicode-code-point offsets in the original decoded document, with the same source ID, version ID, SHA-256, block ID, and upstream quote/cell identifiers as the supplied span.

The parser requires the source slice length to match the span length. It never normalizes or rewrites the source text.

## Numeric representation

- All quantities use exact decimal strings. Floating-point values and exponent-form serialization are not used.
- Korean small and large number units are parsed deterministically: 십, 백, 천, 만, 억, 조, 경.
 and `¥` are ambiguous without an explicit currency identity and are not assigned USD, JPY, or CNY by guesswork.
- Currency amounts are normalized to the base currency unit (e.g. 원) while lexical scale remains in Quantity.scale.
- Physical units are normalized to supported base units: W, Wh, g, m, m2, and seconds.
- Calendar months and years remain calendar units; they are not converted into a fixed number of seconds.
- Percent is represented as a ratio (10% -> 0.1). Percentage points remain a distinct dimension (10%p -> 10).
- PERCENT_OF requires a PARSED ratio operand. Percentage-point operands (for example, `3억원의 15%p`) are ambiguous and cannot be promoted to a completed percent-of expression.
- Compact day units such as `3일` are distinguished from Korean numeral compounds; time-of-day and calendar-period forms such as `3시`, `3월`, and `2024년` are held as ambiguous period-like input.

## Expression forms

The parser recognizes a bounded set of structures:

- SCALAR, ADD, SUBTRACT, MULTIPLY, DIVIDE, and RANGE.
- UNCERTAINTY for relative percent, absolute quantity, and percentage-point uncertainty.
- APPROXIMATION and COMPARISON for approximation and lower/upper bounds.
- RECURRENCE for 매시간/매일/매주/매월/매년 and explicit time-basis suffixes.
- PARTITIVE for a whole and its stated part.
- ADJUSTMENT for explicit unary signs, accounting/grouping parentheses, gross/net labels, tax inclusion/exclusion, and deduction context.
- Transition for arrow and from-to constructions.

Operator symbols and their spans are retained. Arithmetic is represented as a tree; this stage does not evaluate totals, tax, exchange rates, or implied deltas.

## Fail-closed rules

The parser returns AMBIGUOUS or UNPARSED when the complete numeric lexeme cannot be consumed; a thousands separator or decimal form is malformed; Korean scale order is invalid; dimensions or currencies are incompatible; a range requires ambiguous compound-scale inheritance (for example, an additive small-scale phrase cannot be reused as one multiplier); a transition, partitive, deduction, or uncertainty has incompatible endpoints; parentheses could mean either an accounting negative or a positive grouped amount; a date-like string is presented as a quantity; or an unrecognized suffix/parenthetical qualifier would otherwise be silently dropped. Unspaced ASCII hyphens between numeric expressions are held as range-versus-subtraction ambiguity; spaced subtraction and explicit Unicode minus remain distinct.

No parser error may be repaired by guessing a unit, currency, metric, entity, or tax amount.

## Golden and adversarial coverage

The independent golden file is validation_scripts/semantic_v2/fixtures/quantity_expression_goldens.json. It is hand-authored expected output, not generated from parser results.

The regression suite covers Korean compound amounts, zero values, decimals, explicit and unqualified currencies, physical-unit conversion, ratios and percentage points, ranges and unit inheritance, uncertainty, arrows, recurrence, repeated quantities, arithmetic precedence, parenthetical grouping, accounting signs, tax/gross/net context, deductions, partitives, incompatible dimensions, partial/unparsed outcomes, and absolute source offsets.

## Explicit limitations

- This is a bounded quantity-phrase parser, not a general Korean sentence parser or full mathematical grammar.
- No foreign-exchange conversion, inflation adjustment, tax computation, inferred denominator, or implied metric/entity resolution is performed.
- Mixed-unit compound quantities, unsupported scientific notation, free-form formulas, and ambiguous scale inheritance remain unresolved.
- Multiplication and division preserve operands but do not calculate a resulting dimension or numeric result.
- The parser is not connected to the active 0.6 validator, Full/Local decision path, card enrichment, or publication pipeline.


## Adversarial hardening in this increment

- Unary-negative range endpoints retain their sign and wrapper when a shared unit/scale is inherited; unsupported wrapped endpoints fail closed rather than being rebuilt as positive scalars.
- Scale inheritance is separate from the parsed scalar value. Consecutive additive Korean scale terms are not multiplied together to create an inherited range factor.
- PARTIAL state and unresolved reasons propagate through multiplication, recurrence, grouping, tax, and gross/net wrappers; a wrapper cannot promote an incomplete operand to PARSED.
- Tax annotations must match a complete supported grammar. A stated tax amount must be monetary and match the base currency; a percentage rate is not treated as a tax amount. The tax label span points to the actual label token.
- Grouped arithmetic operands are not consumed as trailing tax annotations. Parenthesized accounting negatives remain context-dependent.
- Focused quantity test module currently contains 32 test methods plus the independent hand-authored golden fixture. CI results are tracked separately; authored tests are not themselves evidence of a passing run.
