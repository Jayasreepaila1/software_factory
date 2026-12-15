# Run 20261215T152636Z-c78c9b88

- Status: **PASSED**
- Engine: VS Code Copilot Agent
- Baseline: `b11573f97354b5c943c6b0ea89e33b919a0b7ccc`
- Elapsed: 1368.095 seconds (wall time, including pauses)
- Checks: 44 tests executed; exit 0
- Saved-text token proxy: 24468 (characters / 4)
- Actual provider tokens and dollar cost: not exposed; no billing claim

## Result

Delivered released UTF-8 document registration, canonical version-independent QR URLs, latest requested-language resolution, explicit English fallback/not-found behavior, and a loopback-only HTTP text service. Verification passed all 44 tests, including 11 new document regressions and all 33 baseline tests.

## Acceptance evidence

- AC1: `tests.test_documents.DocumentTests.test_cli_register_resolve_and_reuse_exact_url_after_new_release`, `tests.test_documents.DocumentTests.test_invalid_versions_and_invalid_text_do_not_mutate_registry`, `tests.test_documents.DocumentTests.test_missing_non_file_and_outside_storage_paths_are_rejected`, `tests.test_documents.DocumentTests.test_duplicate_versions_are_scoped_to_product_type_and_language`
- AC2: `tests.test_documents.DocumentTests.test_cli_register_resolve_and_reuse_exact_url_after_new_release`, `tests.test_documents.DocumentTests.test_requested_language_highest_version_is_scoped_to_sku_and_type`, `tests.test_documents.DocumentTests.test_http_stable_url_serves_new_releases_and_explicit_fallback`
- AC3: `tests.test_documents.DocumentTests.test_english_fallback_is_explicit_and_never_uses_another_language`, `tests.test_documents.DocumentTests.test_http_stable_url_serves_new_releases_and_explicit_fallback`, `tests.test_documents.DocumentTests.test_http_not_found_invalid_url_and_corrupt_storage_are_errors`
- AC4: `tests.test_documents.DocumentTests.test_cli_register_resolve_and_reuse_exact_url_after_new_release`, `tests.test_documents.DocumentTests.test_http_stable_url_serves_new_releases_and_explicit_fallback`, `tests.test_documents.DocumentTests.test_http_not_found_invalid_url_and_corrupt_storage_are_errors`
- AC5: `tests.test_documents.DocumentTests.test_escaped_identifiers_and_invalid_keys_urls_and_ports`, `tests.test_documents.DocumentTests.test_missing_selected_release_and_corrupt_registry_fail_explicitly`, `tests.test_documents.DocumentTests.test_failed_registry_replacement_keeps_previous_release`, `tests.test_products.ProductTests.test_valid_csv_replaces_catalog_and_lists_via_cli`, `tests.test_quotes.QuoteTests.test_submit_inspect_and_list_persist_across_cli_processes`, `tests.test_quotes.QuoteTests.test_idempotent_retries_across_processes_compare_normalized_payload`, `tests.test_products.ProductTests.test_health_remains_local_only`

## Changes

- modified: `README.md`
- modified: `platform_app/__main__.py`
- added: `platform_app/documents.py`
- modified: `platform_app/quotes.py`
- modified: `platform_app/storage.py`
- added: `tests/test_documents.py`

## Open items / prerequisites

- No blocking items reported. See plan assumptions and local stand-ins.

## Usage limitation

Excludes unretained context, thinking, tool traffic, caching and retries; not a billing estimate
