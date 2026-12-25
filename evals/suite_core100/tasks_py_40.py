"""Wave 3B: 40 realistic multi-file Python benchmark tasks across 4 codebases."""

from __future__ import annotations

from evals.schema import EvalTask

TASKS_PY_40: list[EvalTask] = [
    # ------------------------------------------------------------------
    # py_billing (10 tasks)
    # ------------------------------------------------------------------
    EvalTask(
        task_id="py-billing-01",
        category="python_multifile",
        difficulty="medium",
        codebase_dir="py_billing",
        bug_mutations={
            "src/tax.py": [
                (
                    'breakdown[jurisdiction] = raw.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)',
                    'breakdown[jurisdiction] = raw.quantize(Decimal("0.01"))',
                ),
            ],
            "src/invoice.py": [
                (
                    "tax_total = total_tax_from_breakdown(breakdown)",
                    "tax_total = quantize_money(taxable_after_discount * sum(tax_rates.values(), Decimal(\"0.00\")))",
                ),
            ],
        },
        test_command="pytest -q tests/test_01.py",
        problem_statement=(
            "On invoices with split jurisdictions (state=0.25%, county=1.5%, city=1.25%) and a "
            "taxable subtotal of $10.00, the invoice tax_total drifts from the sum of the "
            "per-jurisdiction rounded breakdown lines ($0.31) because of banker's rounding and "
            "computing tax on the combined rate. Ensure each jurisdiction rounds half-up to 2 "
            "decimal places and tax_total equals the sum of the rounded breakdown."
        ),
        target_files=["src/tax.py", "src/invoice.py"],
    ),
    EvalTask(
        task_id="py-billing-02",
        category="python_multifile",
        difficulty="hard",
        codebase_dir="py_billing",
        bug_mutations={
            "src/discounts.py": [
                (
                    "if non_stackable_used or total_discount > Decimal(\"0.00\"):",
                    "if non_stackable_used:",
                ),
                (
                    "return quantize_money(min(total_discount, max_allowed))",
                    "return quantize_money(total_discount)",
                ),
            ],
            "src/invoice.py": [
                (
                    "global_cap_ratio=global_cap_ratio,",
                    "global_cap_ratio=Decimal(\"1.00\"),",
                ),
            ],
        },
        test_command="pytest -q tests/test_02.py",
        problem_statement=(
            "Stacked coupon discounts are exceeding the configured global_cap_ratio (e.g., 50%), "
            "and a non-stackable coupon is still being applied after a stackable coupon has already "
            "reduced the invoice. Enforce both the global cap across discount calculation and invoice "
            "building, and skip non-stackable coupons if any discount has already been applied."
        ),
        target_files=["src/discounts.py", "src/invoice.py"],
    ),
    EvalTask(
        task_id="py-billing-03",
        category="python_multifile",
        difficulty="medium",
        codebase_dir="py_billing",
        bug_mutations={
            "src/proration.py": [
                (
                    "return 366 if calendar.isleap(year) else 365",
                    "return 365",
                ),
            ],
        },
        test_command="pytest -q tests/test_03.py",
        problem_statement=(
            "Annual subscription proration in leap years (such as 2024) over-bills customers. "
            "A full-year period from 2024-01-01 to 2024-12-31 must prorate to the exact annual "
            "amount, and Feb 1-29, 2024 must use a 366-day denominator."
        ),
        target_files=["src/proration.py"],
    ),
    EvalTask(
        task_id="py-billing-04",
        category="python_multifile",
        difficulty="easy",
        codebase_dir="py_billing",
        bug_mutations={
            "src/ledger.py": [
                (
                    "if note.note_id in self._applied_notes:\n            raise ValueError(f\"Credit note {note.note_id} already applied\")\n        self._applied_notes.add(note.note_id)",
                    "self._applied_notes.add(note.note_id)",
                ),
            ],
        },
        test_command="pytest -q tests/test_04.py",
        problem_statement=(
            "Submitting the same CreditNote ID twice silently deducts the credit amount a second "
            "time. Reject duplicate credit note applications by raising ValueError."
        ),
        target_files=["src/ledger.py"],
    ),
    EvalTask(
        task_id="py-billing-05",
        category="python_multifile",
        difficulty="medium",
        codebase_dir="py_billing",
        bug_mutations={
            "src/models.py": [
                (
                    'return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)',
                    'return amount.quantize(Decimal("0.01"))',
                ),
            ],
            "src/tax.py": [
                (
                    'return converted.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)',
                    'return converted.quantize(Decimal("0.01"))',
                ),
            ],
        },
        test_command="pytest -q tests/test_05.py",
        problem_statement=(
            "FX conversions and money quantization are using banker's rounding (ROUND_HALF_EVEN), "
            "causing 1.005 to round down to 1.00 instead of 1.01 for both forward and inverse "
            "conversions. Standardize rounding to ROUND_HALF_UP at 2 decimals."
        ),
        target_files=["src/models.py", "src/tax.py"],
    ),
    EvalTask(
        task_id="py-billing-06",
        category="python_multifile",
        difficulty="easy",
        codebase_dir="py_billing",
        bug_mutations={
            "src/ledger.py": [
                (
                    "if already_refunded + refund_amount > paid_total:\n            raise ValueError(\"Refund exceeds paid invoice total\")",
                    "if refund_amount > paid_total:\n            raise ValueError(\"Refund exceeds paid invoice total\")",
                ),
            ],
        },
        test_command="pytest -q tests/test_06.py",
        problem_statement=(
            "Multiple partial refunds on the same invoice are allowed to exceed the total paid "
            "amount because only the individual refund is checked instead of cumulative refunds. "
            "Raise ValueError if the cumulative refunded amount would exceed paid_total."
        ),
        target_files=["src/ledger.py"],
    ),
    EvalTask(
        task_id="py-billing-07",
        category="python_multifile",
        difficulty="medium",
        codebase_dir="py_billing",
        bug_mutations={
            "src/discounts.py": [
                (
                    "capacity = bound - prev_bound",
                    "capacity = bound - prev_bound + 1",
                ),
            ],
        },
        test_command="pytest -q tests/test_07.py",
        problem_statement=(
            "Progressive tiered pricing charges an extra unit in the first tier boundary. For tiers "
            "[(10, 10.00), (50, 8.00), (100, 5.00)], quantity 11 must cost 10*10 + 1*8 = 108.00 "
            "and quantity 55 must cost 445.00."
        ),
        target_files=["src/discounts.py"],
    ),
    EvalTask(
        task_id="py-billing-08",
        category="python_multifile",
        difficulty="medium",
        codebase_dir="py_billing",
        bug_mutations={
            "src/ledger.py": [
                (
                    'scoped_key = f"{tenant_id}:{idempotency_key}"',
                    "scoped_key = idempotency_key",
                ),
            ],
        },
        test_command="pytest -q tests/test_08.py",
        problem_statement=(
            "Two different tenants sending the same idempotency_key (e.g., 'req-1') collide in "
            "BillingLedger.record_payment, causing the second tenant's payment to be silently "
            "deduplicated and return the first tenant's amount. Scope idempotency keys per tenant."
        ),
        target_files=["src/ledger.py"],
    ),
    EvalTask(
        task_id="py-billing-09",
        category="python_multifile",
        difficulty="hard",
        codebase_dir="py_billing",
        bug_mutations={
            "src/tax.py": [
                (
                    "if not item.tax_exempt:\n            total += item.subtotal",
                    "total += item.subtotal",
                ),
            ],
            "src/invoice.py": [
                (
                    "taxable_after_discount = quantize_money(max(Decimal(\"0.00\"), raw_taxable - discount_on_taxable))",
                    "taxable_after_discount = quantize_money(max(Decimal(\"0.00\"), subtotal - discount_total))",
                ),
            ],
        },
        test_command="pytest -q tests/test_09.py",
        problem_statement=(
            "Tax-exempt line items (such as donations) are leaking into taxable_subtotal and "
            "being taxed on generated invoices. Exclude tax_exempt items from both "
            "compute_taxable_subtotal and invoice tax calculation."
        ),
        target_files=["src/tax.py", "src/invoice.py"],
    ),
    EvalTask(
        task_id="py-billing-10",
        category="python_multifile",
        difficulty="medium",
        codebase_dir="py_billing",
        bug_mutations={
            "src/proration.py": [
                (
                    "return (end - start).days + 1",
                    "return (end - start).days",
                ),
            ],
        },
        test_command="pytest -q tests/test_10.py",
        problem_statement=(
            "Mid-cycle subscription upgrades are off by one day when computing both the billing "
            "period length and remaining days. Dates are inclusive: April 1..30 is 30 days and "
            "upgrading on April 16 leaves 15 remaining days."
        ),
        target_files=["src/proration.py"],
    ),
    # ------------------------------------------------------------------
    # py_scheduler (10 tasks)
    # ------------------------------------------------------------------
    EvalTask(
        task_id="py-scheduler-01",
        category="python_multifile",
        difficulty="medium",
        codebase_dir="py_scheduler",
        bug_mutations={
            "src/dag.py": [
                (
                    "if node in unique_deps:\n            raise CycleError(f\"Self-cycle detected on node '{node}'\")",
                    "unique_deps.discard(node)",
                ),
                (
                    "if len(order) != len(nodes):\n        raise CycleError(\"Cycle detected in dependency graph\")",
                    "pass",
                ),
            ],
            "src/runner.py": [
                (
                    "order = topological_sort(dependencies)",
                    "order = list(topological_sort(dependencies))",
                ),
            ],
        },
        test_command="pytest -q tests/test_01.py",
        problem_statement=(
            "topological_sort fails to raise CycleError on self-cycles (a -> a) and silently "
            "returns a partial list on multi-node cycles (a -> b -> a). Ensure both self-cycles "
            "and general cycles raise CycleError."
        ),
        target_files=["src/dag.py", "src/runner.py"],
    ),
    EvalTask(
        task_id="py-scheduler-02",
        category="python_multifile",
        difficulty="hard",
        codebase_dir="py_scheduler",
        bug_mutations={
            "src/dag.py": [
                (
                    "if in_degree[nxt] == 0:",
                    "if in_degree[nxt] == 0 or current in dependencies.get(nxt, []):",
                ),
            ],
            "src/runner.py": [
                (
                    "if node in seen or node in cancelled:\n            continue\n        seen.add(node)",
                    "if node in cancelled:\n            continue",
                ),
            ],
        },
        test_command="pytest -q tests/test_02.py",
        problem_statement=(
            "Diamond DAGs with duplicate dependency entries (e.g., d depends on ['b', 'c', 'b']) "
            "can miscount in-degrees or execute nodes more than once. Deduplicate dependency edges "
            "during topological sorting and guard against re-execution in execute_dag."
        ),
        target_files=["src/dag.py", "src/runner.py"],
    ),
    EvalTask(
        task_id="py-scheduler-03",
        category="python_multifile",
        difficulty="hard",
        codebase_dir="py_scheduler",
        bug_mutations={
            "src/cron.py": [
                (
                    "values.update(range(start, end + 1, step))",
                    "values.update(range(start, end, step))",
                ),
            ],
        },
        test_command="pytest -q tests/test_03.py",
        problem_statement=(
            "Cron range and step expressions drop the upper bound of the range (e.g., '1-5' "
            "omits Friday/5 and '10-20/5' omits 20). Make cron ranges inclusive of the end value."
        ),
        target_files=["src/cron.py"],
    ),
    EvalTask(
        task_id="py-scheduler-04",
        category="python_multifile",
        difficulty="easy",
        codebase_dir="py_scheduler",
        bug_mutations={
            "src/backoff.py": [
                (
                    "with_jitter = raw + max(0.0, jitter)\n    return min(with_jitter, max_delay)",
                    "return min(raw, max_delay) + max(0.0, jitter)",
                ),
            ],
        },
        test_command="pytest -q tests/test_04.py",
        problem_statement=(
            "Exponential backoff adds jitter after clamping to max_delay, allowing the returned "
            "delay to exceed max_delay. Clamp the delay to max_delay after jitter is applied."
        ),
        target_files=["src/backoff.py"],
    ),
    EvalTask(
        task_id="py-scheduler-05",
        category="python_multifile",
        difficulty="medium",
        codebase_dir="py_scheduler",
        bug_mutations={
            "src/ratelimit.py": [
                (
                    "if elapsed <= 0:\n            return\n        self.tokens = min(self.capacity, self.tokens + elapsed * self.rate_per_sec)",
                    "self.tokens = self.tokens + elapsed * self.rate_per_sec",
                ),
            ],
        },
        test_command="pytest -q tests/test_05.py",
        problem_statement=(
            "TokenBucket allows negative elapsed time to subtract tokens and corrupt last_time "
            "when the clock moves backwards, and after long idle periods tokens grow unbounded "
            "past burst capacity. Ignore non-positive elapsed times and cap tokens at capacity."
        ),
        target_files=["src/ratelimit.py"],
    ),
    EvalTask(
        task_id="py-scheduler-06",
        category="python_multifile",
        difficulty="easy",
        codebase_dir="py_scheduler",
        bug_mutations={
            "src/queue.py": [
                (
                    "heapq.heappush(self._heap, (priority, self._seq, item))\n        self._seq += 1",
                    "heapq.heappush(self._heap, (priority, -self._seq, item))\n        self._seq += 1",
                ),
            ],
        },
        test_command="pytest -q tests/test_06.py",
        problem_statement=(
            "Tasks pushed to PriorityTaskQueue with the same priority are popped in LIFO order "
            "instead of FIFO order. Fix the sequence tie-breaker so earlier pushes dequeue first."
        ),
        target_files=["src/queue.py"],
    ),
    EvalTask(
        task_id="py-scheduler-07",
        category="python_multifile",
        difficulty="easy",
        codebase_dir="py_scheduler",
        bug_mutations={
            "src/backoff.py": [
                (
                    "return attempt > max_retries",
                    "return attempt >= max_retries",
                ),
            ],
        },
        test_command="pytest -q tests/test_07.py",
        problem_statement=(
            "Jobs are sent to the dead-letter queue one attempt too early. When max_retries=3, "
            "attempts 1, 2, and 3 must NOT be sent to the DLQ; only attempt 4+ triggers DLQ."
        ),
        target_files=["src/backoff.py"],
    ),
    EvalTask(
        task_id="py-scheduler-08",
        category="python_multifile",
        difficulty="hard",
        codebase_dir="py_scheduler",
        bug_mutations={
            "src/dag.py": [
                (
                    "stack.extend(dependents.get(current, []))",
                    "pass",
                ),
            ],
            "src/runner.py": [
                (
                    "cancelled.update(collect_downstream(dependencies, node))",
                    "pass",
                ),
            ],
        },
        test_command="pytest -q tests/test_08.py",
        problem_statement=(
            "When a DAG node raises an exception, its transitive downstream dependents are still "
            "executed instead of being cancelled. Traverse all transitive dependents and skip "
            "cancelled nodes during execution."
        ),
        target_files=["src/dag.py", "src/runner.py"],
    ),
    EvalTask(
        task_id="py-scheduler-09",
        category="python_multifile",
        difficulty="medium",
        codebase_dir="py_scheduler",
        bug_mutations={
            "src/runner.py": [
                (
                    "try:\n            return fn()\n        finally:\n            self.in_flight -= 1",
                    "result = fn()\n        self.in_flight -= 1\n        return result",
                ),
            ],
        },
        test_command="pytest -q tests/test_09.py",
        problem_statement=(
            "When a callable executed inside AsyncSemaphoreGuard.run raises an exception, the "
            "concurrency slot is leaked and in_flight never returns to 0, blocking subsequent tasks."
        ),
        target_files=["src/runner.py"],
    ),
    EvalTask(
        task_id="py-scheduler-10",
        category="python_multifile",
        difficulty="medium",
        codebase_dir="py_scheduler",
        bug_mutations={
            "src/cron.py": [
                (
                    "ts = dt.astimezone(timezone.utc)\n    return start_utc.astimezone(timezone.utc) <= ts <= end_utc.astimezone(timezone.utc)",
                    "return start_utc.replace(tzinfo=None) <= dt.replace(tzinfo=None) <= end_utc.replace(tzinfo=None)",
                ),
            ],
        },
        test_command="pytest -q tests/test_10.py",
        problem_statement=(
            "is_within_window strips timezone offsets instead of converting to UTC, so 11:00 IST "
            "(05:30 UTC) falsely matches a 10:00-12:00 UTC window while 16:30 IST (11:00 UTC) is "
            "rejected. Normalize all aware datetimes to UTC before comparison."
        ),
        target_files=["src/cron.py"],
    ),
    # ------------------------------------------------------------------
    # py_query_engine (10 tasks)
    # ------------------------------------------------------------------
    EvalTask(
        task_id="py-query-01",
        category="python_multifile",
        difficulty="medium",
        codebase_dir="py_query_engine",
        bug_mutations={
            "src/tokenizer.py": [
                (
                    'if c == "\\\\" and i + 1 < n:\n                    buf.append(expr[i + 1])\n                    i += 2\n                    continue',
                    'if c == "\\\\" and i + 1 < n:\n                    buf.append(c)\n                    i += 1\n                    continue',
                ),
            ],
            "src/parser.py": [
                (
                    "val: Any = val_tok.value",
                    "val: Any = str(val_tok.value)",
                ),
            ],
        },
        test_command="pytest -q tests/test_01.py",
        problem_statement=(
            "Single-quoted string literals containing escaped apostrophes like \"name = 'O\\\\'Brien'\" "
            "terminate early or raise an unterminated string error in tokenize(). Handle backslash "
            "escapes inside string literals."
        ),
        target_files=["src/tokenizer.py", "src/parser.py"],
    ),
    EvalTask(
        task_id="py-query-02",
        category="python_multifile",
        difficulty="hard",
        codebase_dir="py_query_engine",
        bug_mutations={
            "src/parser.py": [
                (
                    "def _parse_or(self) -> Any:\n        node = self._parse_and()\n        while (tok := self._peek()) is not None and tok.kind == \"OR\":\n            self._consume(\"OR\")\n            right = self._parse_and()\n            node = (\"OR\", node, right)\n        return node\n\n    def _parse_and(self) -> Any:\n        node = self._parse_primary()\n        while (tok := self._peek()) is not None and tok.kind == \"AND\":\n            self._consume(\"AND\")\n            right = self._parse_primary()\n            node = (\"AND\", node, right)\n        return node",
                    "def _parse_or(self) -> Any:\n        node = self._parse_primary()\n        while (tok := self._peek()) is not None and tok.kind in (\"OR\", \"AND\"):\n            op = self._consume().kind\n            right = self._parse_primary()\n            node = (op, node, right)\n        return node\n\n    def _parse_and(self) -> Any:\n        return self._parse_primary()",
                ),
            ],
            "src/evaluator.py": [
                (
                    "return eval_ast(node, row) is True",
                    "return bool(eval_ast(node, row))",
                ),
            ],
        },
        test_command="pytest -q tests/test_02.py",
        problem_statement=(
            "Boolean filter expressions evaluate AND and OR strictly left-to-right instead of "
            "giving AND higher precedence than OR. Parsing 'a = 1 OR b = 2 AND c = 3' must yield "
            "an OR root node with the AND subtree on the right."
        ),
        target_files=["src/parser.py", "src/evaluator.py"],
    ),
    EvalTask(
        task_id="py-query-03",
        category="python_multifile",
        difficulty="hard",
        codebase_dir="py_query_engine",
        bug_mutations={
            "src/parser.py": [
                (
                    'if nxt is not None and nxt.kind == "IS":',
                    'if nxt is not None and nxt.kind == "IS_DISABLED":',
                ),
            ],
            "src/evaluator.py": [
                (
                    "if actual is None or expected is None:\n            return None",
                    "if expected is None and op in (\"=\", \"==\"):\n            return actual is None",
                ),
            ],
        },
        test_command="pytest -q tests/test_03.py",
        problem_statement=(
            "NULL comparisons violate SQL three-valued logic: 'score = NULL' returns True instead "
            "of UNKNOWN (None), and 'score IS NULL' fails to parse. Restore IS NULL / IS NOT NULL "
            "parsing and return None when comparing against NULL with equality/ordering operators."
        ),
        target_files=["src/parser.py", "src/evaluator.py"],
    ),
    EvalTask(
        task_id="py-query-04",
        category="python_multifile",
        difficulty="medium",
        codebase_dir="py_query_engine",
        bug_mutations={
            "src/joins.py": [
                (
                    "else:\n            merged = dict(lrow)\n            for col in right_cols:\n                merged[f\"{right_prefix}{col}\"] = None\n            result.append(merged)",
                    "else:\n            continue",
                ),
            ],
        },
        test_command="pytest -q tests/test_04.py",
        problem_statement=(
            "left_outer_join drops left rows that have no matching row on the right side, behaving "
            "like an inner join. Preserve unmatched left rows with None-filled right columns."
        ),
        target_files=["src/joins.py"],
    ),
    EvalTask(
        task_id="py-query-05",
        category="python_multifile",
        difficulty="easy",
        codebase_dir="py_query_engine",
        bug_mutations={
            "src/aggregator.py": [
                (
                    "if expected_groups is not None:\n        for g in expected_groups:\n            buckets[g] = []",
                    "pass",
                ),
            ],
        },
        test_command="pytest -q tests/test_05.py",
        problem_statement=(
            "When expected_groups is passed to aggregate_groups, groups with zero matching rows "
            "are omitted from the output instead of appearing with count=0 and avg=None."
        ),
        target_files=["src/aggregator.py"],
    ),
    EvalTask(
        task_id="py-query-06",
        category="python_multifile",
        difficulty="medium",
        codebase_dir="py_query_engine",
        bug_mutations={
            "src/aggregator.py": [
                (
                    "non_null_vals = [\n            r[value_field] for r in group_rows if value_field in r and r[value_field] is not None\n        ]",
                    "non_null_vals = [\n            (r.get(value_field) or 0) for r in group_rows\n        ]",
                ),
            ],
        },
        test_command="pytest -q tests/test_06.py",
        problem_statement=(
            "AVG treats NULL values as 0 instead of excluding them from the average, skewing "
            "group averages downward. Keep numeric 0 values while ignoring None entries."
        ),
        target_files=["src/aggregator.py"],
    ),
    EvalTask(
        task_id="py-query-07",
        category="python_multifile",
        difficulty="medium",
        codebase_dir="py_query_engine",
        bug_mutations={
            "src/aggregator.py": [
                (
                    "filtered = [r for r in rows if where_fn(r)] if where_fn is not None else list(rows)",
                    "filtered = list(rows)",
                ),
            ],
        },
        test_command="pytest -q tests/test_07.py",
        problem_statement=(
            "aggregate_groups is ignoring where_fn before grouping, causing inactive/filtered rows "
            "to contaminate group counts and averages prior to evaluating having_fn."
        ),
        target_files=["src/aggregator.py"],
    ),
    EvalTask(
        task_id="py-query-08",
        category="python_multifile",
        difficulty="medium",
        codebase_dir="py_query_engine",
        bug_mutations={
            "src/paginator.py": [
                (
                    "ordered = [r for r in ordered if (r[sort_field], r[tie_field]) > after_cursor]",
                    "ordered = [r for r in ordered if r[sort_field] > after_cursor[0]]",
                ),
            ],
        },
        test_command="pytest -q tests/test_08.py",
        problem_statement=(
            "keyset_paginate skips rows that share the same sort_field value as the cursor when "
            "moving to the next page. Compare the full composite (sort_field, tie_field) tuple."
        ),
        target_files=["src/paginator.py"],
    ),
    EvalTask(
        task_id="py-query-09",
        category="python_multifile",
        difficulty="easy",
        codebase_dir="py_query_engine",
        bug_mutations={
            "src/evaluator.py": [
                (
                    "if not isinstance(current, dict) or part not in current:\n            return None",
                    "if part not in current:\n            return None",
                ),
            ],
        },
        test_command="pytest -q tests/test_09.py",
        problem_statement=(
            "get_nested crashes with TypeError when an intermediate key exists with value None "
            "(e.g., row={'user': None}, path='user.profile.email'). Return None safely."
        ),
        target_files=["src/evaluator.py"],
    ),
    EvalTask(
        task_id="py-query-10",
        category="python_multifile",
        difficulty="medium",
        codebase_dir="py_query_engine",
        bug_mutations={
            "src/paginator.py": [
                (
                    "for field, descending in reversed(order_spec):",
                    "for field, descending in order_spec:",
                ),
            ],
        },
        test_command="pytest -q tests/test_10.py",
        problem_statement=(
            "multi_sort applies sort keys in forward order instead of reverse order, so the last "
            "key overrides the primary key. Preserve primary-key dominance and stability."
        ),
        target_files=["src/paginator.py"],
    ),
    # ------------------------------------------------------------------
    # py_auth_api (10 tasks)
    # ------------------------------------------------------------------
    EvalTask(
        task_id="py-auth-01",
        category="python_multifile",
        difficulty="easy",
        codebase_dir="py_auth_api",
        bug_mutations={
            "src/tokens.py": [
                (
                    "return hmac.compare_digest(expected_sig, sig_b64)",
                    "return expected_sig == sig_b64",
                ),
            ],
        },
        test_command="pytest -q tests/test_01.py",
        problem_statement=(
            "verify_signature compares HMAC signatures with standard equality (==), which is "
            "vulnerable to timing side-channel attacks. Use hmac.compare_digest."
        ),
        target_files=["src/tokens.py"],
    ),
    EvalTask(
        task_id="py-auth-02",
        category="python_multifile",
        difficulty="easy",
        codebase_dir="py_auth_api",
        bug_mutations={
            "src/tokens.py": [
                (
                    "if exp is not None and exp <= now:",
                    "if exp is not None and exp < now:",
                ),
            ],
        },
        test_command="pytest -q tests/test_02.py",
        problem_statement=(
            "Tokens whose exp timestamp equals the current time (exp == now) are still accepted "
            "by decode_and_verify. Reject tokens when exp <= now."
        ),
        target_files=["src/tokens.py"],
    ),
    EvalTask(
        task_id="py-auth-03",
        category="python_multifile",
        difficulty="hard",
        codebase_dir="py_auth_api",
        bug_mutations={
            "src/sessions.py": [
                (
                    "if presented_jti in rec.used_refresh_jtis:\n            rec.revoked = True\n            return False",
                    "if presented_jti in rec.used_refresh_jtis:\n            return False",
                ),
            ],
            "src/app.py": [
                (
                    "if not store.rotate_refresh(sid, jti, new_jti, now):\n        raise ValueError(\"Refresh token rejected or reused\")",
                    "store.rotate_refresh(sid, jti, new_jti, now)",
                ),
            ],
        },
        test_command="pytest -q tests/test_03.py",
        problem_statement=(
            "Reusing an already-rotated refresh token fails to revoke the compromised session and "
            "refresh_access_token ignores the rejection from store.rotate_refresh, still issuing "
            "new tokens. Revoke the entire session on reuse and raise ValueError in app.py."
        ),
        target_files=["src/sessions.py", "src/app.py"],
    ),
    EvalTask(
        task_id="py-auth-04",
        category="python_multifile",
        difficulty="medium",
        codebase_dir="py_auth_api",
        bug_mutations={
            "src/rbac.py": [
                (
                    "if effect == \"deny\":\n            return False\n        if effect == \"allow\":\n            allowed = True",
                    "if effect == \"allow\":\n            return True\n        if effect == \"deny\":\n            allowed = False",
                ),
            ],
        },
        test_command="pytest -q tests/test_04.py",
        problem_statement=(
            "RBAC policy evaluation returns True on the first matching allow rule even when a "
            "more specific deny rule exists (e.g., allow 'billing:*' then deny 'billing:delete'). "
            "Explicit deny must always override allow."
        ),
        target_files=["src/rbac.py"],
    ),
    EvalTask(
        task_id="py-auth-05",
        category="python_multifile",
        difficulty="medium",
        codebase_dir="py_auth_api",
        bug_mutations={
            "src/rbac.py": [
                (
                    "if role in expanded:\n            continue\n        expanded.add(role)\n        for parent in role_hierarchy.get(role, []):\n            if parent not in expanded:\n                stack.append(parent)",
                    "expanded.add(role)\n        for parent in role_hierarchy.get(role, []):\n            stack.append(parent)",
                ),
            ],
        },
        test_command="pytest -q tests/test_05.py",
        problem_statement=(
            "expand_roles loops infinitely when role_hierarchy contains a cycle (e.g., lead -> eng "
            "-> lead). Track visited roles to terminate safely on cyclic graphs."
        ),
        target_files=["src/rbac.py"],
    ),
    EvalTask(
        task_id="py-auth-06",
        category="python_multifile",
        difficulty="easy",
        codebase_dir="py_auth_api",
        bug_mutations={
            "src/sessions.py": [
                (
                    "if rec.revoked or (now - rec.last_active) >= self.idle_ttl",
                    "if rec.revoked or (now - rec.last_active) > self.idle_ttl",
                ),
            ],
        },
        test_command="pytest -q tests/test_06.py",
        problem_statement=(
            "Sessions stay active at the exact idle_ttl boundary (now - last_active == idle_ttl). "
            "Evict sessions once idle duration is >= idle_ttl."
        ),
        target_files=["src/sessions.py"],
    ),
    EvalTask(
        task_id="py-auth-07",
        category="python_multifile",
        difficulty="easy",
        codebase_dir="py_auth_api",
        bug_mutations={
            "src/ratelimit_mw.py": [
                (
                    "target = name.lower()\n    for key, value in headers.items():\n        if key.lower() == target:\n            return value",
                    "for key, value in headers.items():\n        if key == name:\n            return value",
                ),
            ],
        },
        test_command="pytest -q tests/test_07.py",
        problem_statement=(
            "get_header performs case-sensitive matching, causing lookups for 'authorization' to "
            "miss 'Authorization'. Match HTTP header names case-insensitively."
        ),
        target_files=["src/ratelimit_mw.py"],
    ),
    EvalTask(
        task_id="py-auth-08",
        category="python_multifile",
        difficulty="medium",
        codebase_dir="py_auth_api",
        bug_mutations={
            "src/ratelimit_mw.py": [
                (
                    "network = ipaddress.ip_network(cidr, strict=False)\n        if addr in network:",
                    "if str(addr) == cidr.split(\"/\")[0]:",
                ),
            ],
        },
        test_command="pytest -q tests/test_08.py",
        problem_statement=(
            "IP allowlist checks only match the network address prefix literally instead of "
            "evaluating CIDR containment. Use ipaddress.ip_network membership checks."
        ),
        target_files=["src/ratelimit_mw.py"],
    ),
    EvalTask(
        task_id="py-auth-09",
        category="python_multifile",
        difficulty="medium",
        codebase_dir="py_auth_api",
        bug_mutations={
            "src/serializer.py": [
                (
                    "if isinstance(obj, list):\n        return [redact_payload(item) for item in obj]",
                    "if isinstance(obj, list):\n        return list(obj)",
                ),
            ],
        },
        test_command="pytest -q tests/test_09.py",
        problem_statement=(
            "redact_payload fails to redact sensitive keys (like password or token) inside lists "
            "of dictionaries. Recurse through nested lists as well as dicts."
        ),
        target_files=["src/serializer.py"],
    ),
    EvalTask(
        task_id="py-auth-10",
        category="python_multifile",
        difficulty="medium",
        codebase_dir="py_auth_api",
        bug_mutations={
            "src/ratelimit_mw.py": [
                (
                    "if key.lower() == target:",
                    "if key == name:",
                ),
            ],
            "src/app.py": [
                (
                    'return [rec for rec in records if rec.get("tenant_id") == tenant]',
                    "return list(records)",
                ),
            ],
        },
        test_command="pytest -q tests/test_10.py",
        problem_statement=(
            "fetch_tenant_records leaks records belonging to other tenants instead of scoping "
            "results to the token's tenant claim, and lowercase 'authorization' headers fail to "
            "match 'Authorization'. Enforce tenant isolation and case-insensitive header lookup."
        ),
        target_files=["src/ratelimit_mw.py", "src/app.py"],
    ),
]
